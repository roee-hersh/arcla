#!/usr/bin/env python3
"""winsign.py: the Windows code signing steps that happen around the signing itself.

Arcla's Windows files are signed by SignPath (docs/code-signing-policy.md, docs/updates.md, "Windows
code signing"), not here. This script prepares what is sent, checks what comes back, and builds the
installer again from the signed files. It needs Python's standard library only; `repack` and
`to-sign` also need the `7z` command.

  winsign.py list PATH...
      Every Windows program and library in each PATH (a .zip, a folder or one file): its product
      name and version, and who signed it.
  winsign.py to-sign ZIP INSTALLER OUT
      Fill OUT with what goes to SignPath first: the .zip, and setup.exe from inside the installer.
  winsign.py config ZIP
      Print the SignPath artifact configuration for the app: it names every file in ZIP whose
      product name is Arcla. The copy in firefox/signpath/app.xml is what SignPath has to be given.
  winsign.py config-check XML ZIP
      Fails unless XML names exactly the files `config` would name for ZIP.
  winsign.py files XML
      The files XML names, one per line (for the rehearsal, which signs the same ones).
  winsign.py check --signer NAME [--version V] [--unsigned BEFORE] [--timestamp] PATH
      PATH is a .zip or one file, as it came back signed. Fails unless every file whose product name
      is Arcla has one signature, made by NAME, over the file as it is now; with --unsigned, unless
      each of them is BEFORE's file plus a signature and every other file is unchanged; with
      --version, unless their product version is V; with --timestamp, unless each signature has a
      timestamp (without one a signature stops counting when the certificate runs out).
      It does not check that the certificate is one Windows trusts: Windows does that, in the
      release workflow's "test on Windows" job.
  winsign.py repack INSTALLER ZIP SETUP OUT [--version V]
      Build the installer again: INSTALLER's own self-extracting part, with SETUP as its setup.exe
      and the files of ZIP as its app. The self-extracting part is Firefox's and says "Firefox" by
      "Mozilla" in its file details; they are set to Arcla, with product version V.
"""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

PRODUCT = "Arcla"
SPC_INDIRECT_DATA = bytes.fromhex("2b060104018237020104")  # 1.3.6.1.4.1.311.2.1.4
SIGNED_DATA = bytes.fromhex("2a864886f70d010702")  # 1.2.840.113549.1.7.2
COMMON_NAME = bytes.fromhex("550403")
DIGESTS = {
    bytes.fromhex("2b0e03021a"): "sha1",
    bytes.fromhex("608648016503040201"): "sha256",
    bytes.fromhex("608648016503040202"): "sha384",
    bytes.fromhex("608648016503040203"): "sha512",
}
# A timestamp is an attribute of the signature that is not itself signed: Microsoft's RFC 3161
# one, or the older countersignature.
TIMESTAMPS = (bytes.fromhex("2b0601040182370303 01".replace(" ", "")), bytes.fromhex("2a864886f70d010906"))
SEVENZIP = b"7z\xbc\xaf\x27\x1c"
TAG_START, TAG_END = b";!@Install@!UTF-8!", b";!@InstallEnd@!"


class Problem(Exception):
    pass


# ----- DER, as much as a signature needs -----

def der(data, at):
    """(tag, start of the value, end of the value) of the element at `at`."""
    tag = data[at]
    length = data[at + 1]
    at += 2
    if length & 0x80:
        count = length & 0x7F
        if not 1 <= count <= 4:
            raise Problem("a signature with a length this cannot read")
        length = int.from_bytes(data[at:at + count], "big")
        at += count
    if at + length > len(data):
        raise Problem("a signature that ends before it should")
    return tag, at, at + length


def der_children(data, start, end):
    out = []
    while start < end:
        tag, a, b = der(data, start)
        out.append((tag, a, b, start))
        start = b
    return out


def common_name(data, start, end):
    """The CN of an X.509 name."""
    for _, a, b, _ in der_children(data, start, end):  # each RDN, a SET
        for _, sa, sb, _ in der_children(data, a, b):  # each attribute, a SEQUENCE
            parts = der_children(data, sa, sb)
            if len(parts) == 2 and data[parts[0][1]:parts[0][2]] == COMMON_NAME:
                tag, va, vb, _ = parts[1]
                raw = data[va:vb]
                return raw.decode("utf-16-be" if tag == 0x1E else "utf-8", "replace")
    return ""


def read_signature(blob):
    """What a PKCS #7 Authenticode signature says: the digest it was made over, its algorithm, the
    signer's name, and whether it has a timestamp. Nothing here checks the signature's arithmetic."""
    _, a, b = der(blob, 0)
    outer = der_children(blob, a, b)
    if len(outer) < 2 or blob[outer[0][1]:outer[0][2]] != SIGNED_DATA:
        raise Problem("not a PKCS #7 signed-data signature")
    _, a, b = der(blob, outer[1][1])  # SignedData
    parts = der_children(blob, a, b)
    content = der_children(blob, parts[2][1], parts[2][2])  # contentInfo
    if blob[content[0][1]:content[0][2]] != SPC_INDIRECT_DATA:
        raise Problem("the signature is not an Authenticode one")
    _, a, b = der(blob, content[1][1])  # SpcIndirectDataContent
    indirect = der_children(blob, a, b)
    digest_info = der_children(blob, indirect[1][1], indirect[1][2])
    algorithm = der_children(blob, digest_info[0][1], digest_info[0][2])
    name = DIGESTS.get(blob[algorithm[0][1]:algorithm[0][2]])
    if not name:
        raise Problem("the signature uses a digest this does not know")
    digest = blob[digest_info[1][1]:digest_info[1][2]]
    certificates = [p for p in parts[3:] if p[0] == 0xA0]
    signer_infos = [p for p in parts[3:] if p[0] == 0x31]
    if not certificates or not signer_infos:
        raise Problem("the signature has no certificate or no signer")
    signers = der_children(blob, signer_infos[-1][1], signer_infos[-1][2])
    if len(signers) != 1:
        raise Problem(f"the signature has {len(signers)} signers, expected one")
    info = der_children(blob, signers[0][1], signers[0][2])
    issuer_serial = der_children(blob, info[1][1], info[1][2])
    want = (blob[issuer_serial[0][3]:issuer_serial[0][2]], blob[issuer_serial[1][1]:issuer_serial[1][2]])
    signer = None
    for _, ca, cb, _ in der_children(blob, certificates[0][1], certificates[0][2]):
        tbs = der_children(blob, *der(blob, der_children(blob, ca, cb)[0][3])[1:])
        if tbs[0][0] == 0xA0:  # the version, when it is there
            tbs = tbs[1:]
        serial, issuer, subject = tbs[0], tbs[2], tbs[4]
        if (blob[issuer[3]:issuer[2]], blob[serial[1]:serial[2]]) == want:
            signer = common_name(blob, subject[1], subject[2])
    if signer is None:
        raise Problem("the signer's certificate is not in the signature")
    unsigned_attributes = [p for p in info if p[0] == 0xA1]
    stamped = any(t in blob[p[1]:p[2]] for p in unsigned_attributes for t in TIMESTAMPS)
    return {"digest": digest, "algorithm": name, "signer": signer, "timestamp": stamped}


# ----- PE files -----

def is_pe(data):
    if len(data) < 0x40 or data[:2] != b"MZ":
        return False
    at = struct.unpack_from("<I", data, 0x3C)[0]
    return data[at:at + 4] == b"PE\0\0"


class PE:
    def __init__(self, data):
        if not is_pe(data):
            raise Problem("not a Windows program or library")
        self.data = data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        sections, optional_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
        optional = pe + 24
        magic = struct.unpack_from("<H", data, optional)[0]
        if magic not in (0x10B, 0x20B):
            raise Problem("a program of a kind this does not know")
        self.checksum_at = optional + 64
        directories = optional + (112 if magic == 0x20B else 96)
        self.resources_at = directories + 2 * 8
        self.certificates_at = directories + 4 * 8
        table = optional + optional_size
        self.sections = [struct.unpack_from("<IIII", data, table + 40 * i + 8) for i in range(sections)]

    def offset(self, rva):
        for size, address, raw_size, raw in self.sections:
            if address <= rva < address + max(size, raw_size):
                return rva - address + raw
        raise Problem("an address outside the file's sections")

    # -- the signature --

    def certificate_table(self):
        return struct.unpack_from("<II", self.data, self.certificates_at)

    def signatures(self):
        at, size = self.certificate_table()
        if not size:
            return []
        if at + size != len(self.data):
            raise Problem("data after the signature")
        out, end = [], at + size
        while at + 8 <= end:
            length, _, kind = struct.unpack_from("<IHH", self.data, at)
            if length < 8 or at + length > end:
                raise Problem("a signature table this cannot read")
            if kind == 2:  # PKCS #7
                out.append(self.data[at + 8:at + length])
            at += (length + 7) & ~7
        return out

    def digest(self, algorithm="sha256"):
        """The Authenticode digest: the file without its checksum, without the entry that says
        where the signature is, and without the signature. An unsigned file is padded to eight
        bytes first, as signing it would."""
        at, size = self.certificate_table()
        end = at if size else len(self.data)
        h = hashlib.new(algorithm)
        h.update(self.data[:self.checksum_at])
        h.update(self.data[self.checksum_at + 4:self.certificates_at])
        h.update(self.data[self.certificates_at + 8:end])
        if not size and len(self.data) % 8:
            h.update(b"\0" * (8 - len(self.data) % 8))
        return h.digest()

    # -- the version details (Properties > Details in Windows) --

    def version_entry(self):
        """Where the version resource's data entry is, and the data's offset and size."""
        rva, size = struct.unpack_from("<II", self.data, self.resources_at)
        if not size:
            return None
        base = self.offset(rva)

        def entries(at):
            named, ids = struct.unpack_from("<HH", self.data, at + 12)
            return [struct.unpack_from("<II", self.data, at + 16 + 8 * i) for i in range(named + ids)]

        for kind, to in entries(base):
            if kind != 16 or not to & 0x80000000:  # RT_VERSION
                continue
            for _, to in entries(base + (to & 0x7FFFFFFF)):
                if not to & 0x80000000:
                    continue
                for _, to in entries(base + (to & 0x7FFFFFFF)):
                    if to & 0x80000000:
                        continue
                    data_rva, data_size = struct.unpack_from("<II", self.data, base + to)
                    return base + to, self.offset(data_rva), data_size
        return None

    def version_strings(self):
        entry = self.version_entry()
        if not entry:
            return {}
        _, at, size = entry
        out = {}

        def walk(node):
            for child in node["children"]:
                if child["text"] is not None and not child["children"] and child["key"] not in ("Translation",):
                    out.setdefault(child["key"], child["text"])
                walk(child)

        walk(parse_version(self.data[at:at + size], 0)[0])
        return out


def parse_version(blob, at):
    """One node of a VS_VERSIONINFO tree, and where the next one starts."""
    length, value_length, kind = struct.unpack_from("<HHH", blob, at)
    if length < 6 or at + length > len(blob):
        raise Problem("version details this cannot read")
    end = at + length
    pos = at + 6
    key_end = pos
    while blob[key_end:key_end + 2] != b"\0\0":
        key_end += 2
        if key_end >= end:
            raise Problem("version details this cannot read")
    key =blob[pos:key_end].decode("utf-16-le")
    pos = (key_end + 2 + 3) & ~3
    node = {"key": key, "kind": kind, "value": b"", "text": None, "children": []}
    if value_length and pos < end:
        if kind == 1:  # text: to its end, whatever the length field says (compilers disagree)
            text_end = pos
            while text_end < end and blob[text_end:text_end + 2] != b"\0\0":
                text_end += 2
            node["text"] = blob[pos:text_end].decode("utf-16-le")
            pos = (min(text_end + 2, end) + 3) & ~3
        else:
            node["value"] = blob[pos:pos + value_length]
            pos = (pos + value_length + 3) & ~3
    elif kind == 1 and key not in ("StringFileInfo", "VarFileInfo") and len(key) != 8:
        node["text"] = ""
    while pos + 6 <= end:
        child, pos = parse_version(blob, pos)
        node["children"].append(child)
        pos = (pos + 3) & ~3
    return node, end


def build_version(node):
    key = node["key"].encode("utf-16-le") + b"\0\0"
    body = b"\0" * 6 + key
    body += b"\0" * (-len(body) % 4)
    if node["text"] is not None:
        value = node["text"].encode("utf-16-le") + b"\0\0"
        value_length = len(value) // 2
        body += value
    else:
        value_length = len(node["value"])
        body += node["value"]
    for child in node["children"]:
        body += b"\0" * (-len(body) % 4)
        body += build_version(child)
    return struct.pack("<HHH", len(body), value_length, node["kind"]) + body[6:]


def set_version_strings(data, changes):
    """`data` with the version details in `changes` (name: text) replaced. The new details have to
    fit where the old ones are, or go at the end of the resource section when that is the end of the
    file: nothing else in the file moves."""
    pe = PE(data)
    entry = pe.version_entry()
    if not entry:
        raise Problem("no version details to change")
    entry_at, at, size = entry
    tree = parse_version(data[at:at + size], 0)[0]
    left = dict(changes)

    def walk(node):
        for child in node["children"]:
            if child["text"] is not None and child["key"] in left:
                child["text"] = left.pop(child["key"])
            walk(child)

    walk(tree)
    if left:
        raise Problem(f"no such version details: {', '.join(sorted(left))}")
    new = build_version(tree)
    out = bytearray(data)
    if len(new) <= size:
        out[at:at + size] = new + b"\0" * (size - len(new))
        struct.pack_into("<I", out, entry_at + 4, len(new))
        return bytes(out)
    # Longer than the old details (a Firefox version such as 161.0.1 where the stub's own was 18.05): put
    # them at the end of the resource section, grown for them. Only where that section is the file's last
    # and nothing follows it, so that nothing else in the file moves.
    rsrc_rva, rsrc_size = struct.unpack_from("<II", data, pe.resources_at)
    last = max(range(len(pe.sections)), key=lambda i: pe.sections[i][3])
    vsize, va, raw_size, raw = pe.sections[last]
    if not (va <= rsrc_rva < va + max(vsize, raw_size)) or raw + raw_size != len(data):
        raise Problem(f"the new version details need {len(new)} bytes and there are {size}, "
                      "and the resources are not at the end of the file")
    pe_at = struct.unpack_from("<I", data, 0x3C)[0]
    optional = pe_at + 24
    section_align, file_align = struct.unpack_from("<II", data, optional + 32)
    header = optional + struct.unpack_from("<H", data, pe_at + 20)[0] + 40 * last
    used = (max(vsize, rsrc_rva - va + rsrc_size) + 3) & ~3  # the new details start on 4 bytes
    new_vsize = used + len(new)
    new_raw_size = -(-new_vsize // file_align) * file_align
    out[at:at + size] = b"\0" * size
    out += b"\0" * (raw + new_raw_size - len(out))
    out[raw + used:raw + used + len(new)] = new
    struct.pack_into("<II", out, entry_at, va + used, len(new))
    struct.pack_into("<II", out, header + 8, new_vsize, va)
    struct.pack_into("<I", out, header + 16, new_raw_size)
    struct.pack_into("<I", out, pe.resources_at + 4, va + new_vsize - rsrc_rva)
    image = max(s[1] + max(s[0], s[2]) for s in pe.sections[:last] + pe.sections[last + 1:]) if len(pe.sections) > 1 else 0
    image = max(image, va + new_vsize)
    struct.pack_into("<I", out, optional + 56, -(-image // section_align) * section_align)
    return bytes(out)


# ----- what a file is -----

def describe(data):
    """None for anything but a program or library; else its product, version and signatures.
    A file or a signature that cannot be read is a Problem, never a guess."""
    if not is_pe(data):
        return None
    try:
        pe = PE(data)
        strings = pe.version_strings()
        signatures = [read_signature(blob) for blob in pe.signatures()]
    except (IndexError, struct.error, UnicodeDecodeError) as e:
        raise Problem(f"cannot be read ({e})") from None
    return {
        "pe": pe,
        "product": strings.get("ProductName", ""),
        "version": strings.get("ProductVersion", ""),
        "company": strings.get("CompanyName", ""),
        "signatures": signatures,
    }


def read_files(path):
    """{name: bytes} for a .zip, a folder or one file."""
    if os.path.isdir(path):
        out = {}
        for folder, _, names in os.walk(path):
            for name in names:
                full = os.path.join(folder, name)
                with open(full, "rb") as f:
                    out[os.path.relpath(full, path).replace(os.sep, "/")] = f.read()
        return out
    if zipfile.is_zipfile(path) and not is_pe(open(path, "rb").read(0x1000) + b"\0" * 0x40):
        with zipfile.ZipFile(path) as z:
            # Two entries with one name: tools disagree about which one is the file.
            twice = sorted({n for n in z.namelist() if z.namelist().count(n) > 1})
            if twice:
                raise Problem(f"{path}: more than one entry named {', '.join(twice)}")
            return {name: z.read(name) for name in z.namelist() if not name.endswith("/")}
    with open(path, "rb") as f:
        return {os.path.basename(path): f.read()}


def arcla_files(files):
    """The names in `files` of the programs and libraries whose product name is Arcla."""
    out = []
    for name in sorted(files):
        try:
            about = describe(files[name])
        except Problem as e:
            raise Problem(f"{name}: {e}") from None
        if about and about["product"] == PRODUCT:
            out.append(name)
    return out


# ----- commands -----

def cmd_list(args):
    for path in args.paths:
        for name, data in sorted(read_files(path).items()):
            try:
                about = describe(data)
            except Problem as e:
                print(f"{name}: {e}")
                continue
            if not about:
                continue
            signed = ", ".join(f"signed by {s['signer']}" + ("" if s["timestamp"] else " (no timestamp)")
                               for s in about["signatures"]) or "not signed"
            print(f"{name}: {about['product'] or '(no product name)'} {about['version']}, {signed}")


def sevenzip():
    for name in ("7z", "7zz", "7za"):
        if shutil.which(name):
            return name
    raise Problem("this needs the 7z command (p7zip or 7-Zip)")


def cmd_to_sign(args):
    os.makedirs(args.out, exist_ok=True)
    shutil.copy(args.zip, os.path.join(args.out, os.path.basename(args.zip)))
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sevenzip(), "e", "-y", f"-o{work}", args.installer, "setup.exe"],
                       check=True, stdout=subprocess.DEVNULL)
        setup = os.path.join(work, "setup.exe")
        if not os.path.isfile(setup):
            raise Problem("no setup.exe in the installer")
        shutil.copy(setup, os.path.join(args.out, "setup.exe"))
    for name in sorted(os.listdir(args.out)):
        print(f"to sign: {name}")


def app_names(zip_path):
    """The Arcla files of the app .zip, without the folder they are all in."""
    files = read_files(zip_path)
    names = arcla_files(files)
    if not names or not all(n.startswith("arcla/") for n in names) or "arcla/arcla.exe" not in names:
        raise Problem("the .zip is not an Arcla for Windows: no arcla/arcla.exe whose product name is Arcla")
    return [n[len("arcla/"):] for n in names]


def config_text(names):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<!-- SignPath artifact configuration \"app\": the first signing request of a release.",
        "     Made by `python3 firefox/scripts/winsign.py config ZIP`; the release workflow fails when it",
        "     no longer names exactly the files of the build whose product name is Arcla. What is sent is",
        "     the build job's \"windows-to-sign\" artifact: the app's .zip and the installer's setup.exe.",
        "     productVersion is the Firefox version the build is made from (firefox/upstream.conf). -->",
        '<artifact-configuration xmlns="http://signpath.io/artifact-configuration/v1">',
        "  <parameters>",
        '    <parameter name="productVersion" required="true" />',
        "  </parameters>",
        "  <zip-file>",
        '    <zip-file path="Arcla-*-windows.zip">',
        '      <directory path="arcla">',
        f'        <pe-file-set product-name="{PRODUCT}" product-version="${{productVersion}}">',
    ]
    lines += [f'          <include path="{name}" />' for name in names]
    lines += [
        "          <for-each>",
        "            <authenticode-sign />",
        "          </for-each>",
        "        </pe-file-set>",
        "      </directory>",
        "    </zip-file>",
        f'    <pe-file path="setup.exe" product-name="{PRODUCT}" product-version="${{productVersion}}">',
        "      <authenticode-sign />",
        "    </pe-file>",
        "  </zip-file>",
        "</artifact-configuration>",
    ]
    return "\n".join(lines) + "\n"


def config_names(xml_path):
    import xml.etree.ElementTree as ET
    ns = "{http://signpath.io/artifact-configuration/v1}"
    root = ET.parse(xml_path).getroot()
    names = [e.get("path") for e in root.iter(f"{ns}include")]
    if not names or any(not n for n in names):
        raise Problem(f"{xml_path} names no files")
    return names


def cmd_config(args):
    sys.stdout.write(config_text(app_names(args.zip)))


def cmd_config_check(args):
    listed, built = config_names(args.xml), app_names(args.zip)
    problems = [f"{n} is in the build and not in {args.xml}" for n in built if n not in listed]
    problems += [f"{n} is in {args.xml} and is not an Arcla file of the build" for n in listed if n not in built]
    if problems:
        raise Problem("\n".join(problems) + f"\nMake it again: python3 firefox/scripts/winsign.py config ZIP > {args.xml}"
                      "\nand give SignPath the new text (docs/signpath-application.md).")
    print(f"{args.xml} names the {len(built)} Arcla files of the build")


def cmd_files(args):
    for name in config_names(args.xml):
        print(name)


def check(path, signer, version=None, unsigned=None, timestamp=False):
    """The problems with the signed files in `path`, and how many signed files there are."""
    files = read_files(path)
    before = read_files(unsigned) if unsigned else None
    problems = []
    if before is not None and len(files) == 1 and len(before) == 1:
        before = {next(iter(files)): next(iter(before.values()))}  # one file each: the names may differ
    if before is not None:
        problems += [f"{n}: not in what was sent for signing" for n in sorted(set(files) - set(before))]
        problems += [f"{n}: sent for signing and not in what came back" for n in sorted(set(before) - set(files))]
    count = 0
    for name in sorted(files):
        data = files[name]
        try:
            about = describe(data)
        except Problem as e:
            problems.append(f"{name}: {e}")
            continue
        old = before.get(name) if before is not None else None
        if not about or about["product"] != PRODUCT:
            if old is not None and old != data:
                problems.append(f"{name}: is not an Arcla file and came back changed")
            continue
        count += 1
        signatures = about["signatures"]
        if len(signatures) != 1:
            problems.append(f"{name}: {'not signed' if not signatures else f'{len(signatures)} signatures'}")
            continue
        s = signatures[0]
        if s["signer"] != signer:
            problems.append(f"{name}: signed by {s['signer']!r}, not {signer!r}")
        if s["algorithm"] == "sha1":
            problems.append(f"{name}: signed over a SHA-1 digest")
        if about["pe"].digest(s["algorithm"]) != s["digest"]:
            problems.append(f"{name}: the signature is over other content than the file's")
        if timestamp and not s["timestamp"]:
            problems.append(f"{name}: the signature has no timestamp")
        if version is not None and about["version"] != version:
            problems.append(f"{name}: product version {about['version']!r}, not {version!r}")
        if old is not None:
            try:
                was = PE(old)
                if was.signatures():
                    problems.append(f"{name}: was signed already when it was sent")
                elif was.digest(s["algorithm"]) != s["digest"]:
                    problems.append(f"{name}: is not the file that was sent plus a signature")
            except (Problem, IndexError, struct.error) as e:
                problems.append(f"{name}: what was sent: {e}")
    if not count:
        problems.append(f"{path}: no file whose product name is {PRODUCT}")
    return problems, count


def cmd_check(args):
    problems, count = check(args.path, args.signer, args.version, args.unsigned, args.timestamp)
    if problems:
        raise Problem("\n".join(problems))
    extra = (", each the sent file plus a signature, the other files unchanged" if args.unsigned else "") + \
            (", each with a timestamp" if args.timestamp else "")
    print(f"{os.path.basename(args.path)}: {count} Arcla file{'s' if count != 1 else ''} signed by {args.signer}{extra}")


def split_installer(data):
    """(the self-extracting program, its settings text, the 7z archive) of a Firefox-style installer."""
    start, end = data.find(TAG_START), data.find(TAG_END)
    if start < 0 or end < start:
        raise Problem("not a Firefox-style installer: no settings between the program and the archive")
    end += len(TAG_END)
    if data[end:end + len(SEVENZIP)] != SEVENZIP:
        raise Problem("not a Firefox-style installer: no 7z archive after the settings")
    return data[:start], data[start:end], data[end:]


def cmd_repack(args):
    with open(args.installer, "rb") as f:
        stub, tag, _ = split_installer(f.read())
    signed_app = read_files(args.zip)
    if not all(name.startswith("arcla/") for name in signed_app) or "arcla/arcla.exe" not in signed_app:
        raise Problem("the .zip is not an Arcla for Windows")
    tool = sevenzip()
    with tempfile.TemporaryDirectory() as work:
        old = os.path.join(work, "old")
        subprocess.run([tool, "x", "-y", f"-o{old}", args.installer], check=True, stdout=subprocess.DEVNULL)
        had = read_files(old)
        want = {"setup.exe"} | {"core/" + name[len("arcla/"):] for name in signed_app}
        if set(had) != want:
            diff = sorted(set(had) ^ want)
            raise Problem("the installer and the .zip do not hold the same files: " + ", ".join(diff[:10]))
        stage = os.path.join(work, "stage")
        os.makedirs(stage)
        shutil.copy(args.setup, os.path.join(stage, "setup.exe"))
        for name, data in signed_app.items():
            to = os.path.join(stage, "core", *name[len("arcla/"):].split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "wb") as f:
                f.write(data)
        archive = os.path.join(work, "app.7z")
        # As Firefox's packaging makes it (python/mozbuild/mozbuild/action/exe_7z_archive.py).
        subprocess.run([tool, "a", "-r", "-t7z", archive, "-mx", "-m0=BCJ2", "-m1=LZMA:d25", "-m2=LZMA:d19",
                        "-m3=LZMA:d19", "-mb0:1", "-mb0s1:2", "-mb0s2:3"], cwd=stage, check=True,
                       stdout=subprocess.DEVNULL)
        with open(archive, "rb") as f:
            payload = f.read()
    changes = {"ProductName": PRODUCT, "CompanyName": PRODUCT, "FileDescription": f"{PRODUCT} Setup"}
    if args.version:
        changes["ProductVersion"] = args.version
        changes["FileVersion"] = args.version
    stub = set_version_strings(stub, changes)
    text = tag.decode("utf-8")
    lines = [f'Title="{PRODUCT}"' if line.startswith("Title=") else line for line in text.split("\n")]
    tag = "\n".join(lines).encode("utf-8")
    with open(args.out, "wb") as f:
        f.write(stub + tag + payload)
    about = describe(stub)
    print(f"{args.out}: {len(signed_app)} files and setup.exe, {len(stub) + len(tag) + len(payload)} bytes; "
          f"file details: {about['product']} {about['version']}, {about['company']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list"); p.add_argument("paths", nargs="+"); p.set_defaults(run=cmd_list)
    p = sub.add_parser("to-sign"); p.add_argument("zip"); p.add_argument("installer"); p.add_argument("out")
    p.set_defaults(run=cmd_to_sign)
    p = sub.add_parser("config"); p.add_argument("zip"); p.set_defaults(run=cmd_config)
    p = sub.add_parser("config-check"); p.add_argument("xml"); p.add_argument("zip"); p.set_defaults(run=cmd_config_check)
    p = sub.add_parser("files"); p.add_argument("xml"); p.set_defaults(run=cmd_files)
    p = sub.add_parser("check"); p.add_argument("path"); p.add_argument("--signer", required=True)
    p.add_argument("--version"); p.add_argument("--unsigned"); p.add_argument("--timestamp", action="store_true")
    p.set_defaults(run=cmd_check)
    p = sub.add_parser("repack"); p.add_argument("installer"); p.add_argument("zip"); p.add_argument("setup")
    p.add_argument("out"); p.add_argument("--version"); p.set_defaults(run=cmd_repack)
    args = parser.parse_args()
    try:
        args.run(args)
    except Problem as e:
        print(f"winsign: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
