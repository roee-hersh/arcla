#!/usr/bin/env python3
"""Checks scripts/winsign.py: the steps around Windows code signing (docs/updates.md, "Windows
code signing"), on made-up programs.

  test_winsign.py

Nothing is built and nothing real is signed. The programs are the smallest files Windows would
call programs, with version details; the "signatures" are put together here, shaped like real
ones, because winsign.py reads what a signature says and never checks its arithmetic (Windows
does that, in the release workflow). Each way a signed set of files can be wrong is tried and has
to be refused.

The last two parts need more than Python: building an installer again needs the 7z command, and
the rehearsal (scripts/winsign-rehearsal.sh, real signatures from a throwaway certificate) needs
osslsigncode, openssl, unzip and bash too. Where one is missing the part is left out and the last
line says so; in CI (the CI variable is set) that is a failure.
"""
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
LAYER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(LAYER, "scripts"))
import winsign  # noqa: E402

SCRIPT = os.path.join(LAYER, "scripts", "winsign.py")
REHEARSAL = os.path.join(LAYER, "scripts", "winsign-rehearsal.sh")
SIGNER = "Test Signer"
problems = []
left_out = []


def check(ok, text):
    if not ok:
        print("   PROBLEM:", text, flush=True)
        problems.append(text)
    return ok


def step(text):
    print(text, flush=True)


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, check=False)


# ----- made-up programs -----

def details(product="Arcla", version="161.0", company="Arcla", description="Arcla"):
    return {"CompanyName": company, "FileDescription": description, "FileVersion": version,
            "ProductName": product, "ProductVersion": version, "OriginalFilename": "made-up.exe"}


def version_blob(strings):
    text = lambda key, value: {"key": key, "kind": 1, "value": b"", "text": value, "children": []}
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, 0, 0, 0, 0, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    tree = {"key": "VS_VERSION_INFO", "kind": 0, "value": fixed, "text": None, "children": [
        {"key": "StringFileInfo", "kind": 1, "value": b"", "text": None, "children": [
            {"key": "040904B0", "kind": 1, "value": b"", "text": None,
             "children": [text(k, v) for k, v in strings.items()]}]},
        {"key": "VarFileInfo", "kind": 1, "value": b"", "text": None, "children": [
            {"key": "Translation", "kind": 0, "value": struct.pack("<HH", 0x409, 1200), "text": None, "children": []}]},
    ]}
    return winsign.build_version(tree)


def program(strings=None, body=b"", overlay=b""):
    """A 64-bit Windows program with nothing in it but version details (and `body`)."""
    rva = 0x1000
    resources = b""
    if strings is not None:
        version = version_blob(strings)
        directory = lambda ident, to, sub: struct.pack("<IIHHHH", 0, 0, 0, 0, 0, 1) + \
            struct.pack("<II", ident, to | (0x80000000 if sub else 0))
        resources = directory(16, 24, True) + directory(1, 48, True) + directory(1033, 72, False) + \
            struct.pack("<IIII", rva + 88, len(version), 0, 0) + version
    section = resources + body
    raw = section + b"\0" * (-len(section) % 0x200)
    optional = bytearray(240)
    struct.pack_into("<H", optional, 0, 0x20B)
    struct.pack_into("<Q", optional, 24, 0x140000000)
    struct.pack_into("<II", optional, 32, 0x1000, 0x200)
    struct.pack_into("<II", optional, 56, 0x3000, 0x200)
    struct.pack_into("<H", optional, 68, 3)
    struct.pack_into("<I", optional, 108, 16)
    if resources:
        struct.pack_into("<II", optional, 112 + 2 * 8, rva, len(resources))
    header = b"MZ" + b"\0" * 58 + struct.pack("<I", 0x40) + b"PE\0\0" + \
        struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, len(optional), 0x22) + bytes(optional) + \
        b".rsrc\0\0\0" + struct.pack("<IIII", max(len(section), 1), rva, len(raw), 0x200) + b"\0" * 12 + \
        struct.pack("<I", 0x40000040)
    return header + b"\0" * (0x200 - len(header)) + raw + overlay


# ----- made-up signatures: DER by hand -----

def tlv(tag, body):
    n = len(body)
    length = bytes([n]) if n < 0x80 else bytes([0x80 | len(n.to_bytes((n.bit_length() + 7) // 8, "big"))]) + \
        n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag]) + length + body


seq = lambda *parts: tlv(0x30, b"".join(parts))
set_of = lambda *parts: tlv(0x31, b"".join(parts))
oid = lambda hex_: tlv(0x06, bytes.fromhex(hex_))
integer = lambda n: tlv(0x02, n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big"))
octets = lambda b: tlv(0x04, b)
context = lambda n, body: tlv(0xA0 | n, body)
name = lambda cn: seq(set_of(seq(oid("550406"), tlv(0x13, b"XX"))), set_of(seq(oid("550403"), tlv(0x0C, cn.encode()))))
SHA256, SHA1 = "608648016503040201", "2b0e03021a"


def certificate(subject, issuer, serial):
    tbs = seq(context(0, integer(2)), integer(serial), seq(oid("2a864886f70d01010b")), name(issuer),
              seq(), name(subject), seq())
    return seq(tbs, seq(oid("2a864886f70d01010b")), tlv(0x03, b"\0" + b"\x01" * 16))


def signature(digest, signer=SIGNER, timestamp=True, algorithm=SHA256):
    indirect = seq(seq(oid("2b06010401823702010f"), seq()), seq(seq(oid(algorithm), tlv(0x05, b"")), octets(digest)))
    unsigned = [context(1, seq(oid("2b060104018237030301"), set_of(seq())))] if timestamp else []
    info = seq(integer(1), seq(name("Test CA"), integer(77)), seq(oid(algorithm)),
               context(0, seq(oid("2a864886f70d010903"), set_of(oid("2b060104018237020104")))),
               seq(oid("2a864886f70d010101")), octets(b"\x02" * 32), *unsigned)
    signed = seq(integer(1), set_of(seq(oid(algorithm))), seq(oid("2b060104018237020104"), context(0, indirect)),
                 context(0, certificate("Test CA", "Test Root", 5) + certificate(signer, "Test CA", 77)),
                 set_of(info))
    return seq(oid("2a864886f70d010702"), context(0, signed))


def attach(data, *blobs):
    """`data` with these signatures in its signature table, the way signing puts them there."""
    padded = data + b"\0" * (-len(data) % 8)
    table = b""
    for blob in blobs:
        entry = struct.pack("<IHH", 8 + len(blob), 0x200, 2) + blob
        table += entry + b"\0" * (-len(entry) % 8)
    out = bytearray(padded + table)
    struct.pack_into("<II", out, winsign.PE(data).certificates_at, len(padded), len(table))
    return bytes(out)


def sign(data, **how):
    algorithm = "sha1" if how.get("algorithm") == SHA1 else "sha256"
    return attach(data, signature(winsign.PE(data).digest(algorithm), **how))


def unsigned(data):
    """A signed file without its signature: the table cut off, and the entry that points at it
    cleared. (The few zero bytes signing padded the file with stay.)"""
    pe = winsign.PE(data)
    out = bytearray(data[:pe.certificate_table()[0]])
    struct.pack_into("<II", out, pe.certificates_at, 0, 0)
    return bytes(out)


def unpack(tool, installer, to):
    """What a signed installer holds. 7z sees a signed program as a program with a certificate,
    not as the archive in it, so the signature is taken off first; it then warns (exit 1) about
    the padding after the archive, which is fine."""
    with open(installer, "rb") as f:
        data = f.read()
    with open(to + ".exe", "wb") as f:
        f.write(unsigned(data))
    r = subprocess.run([tool, "x", "-y", "-o" + to, to + ".exe"], capture_output=True, text=True, check=False)
    return winsign.read_files(to) if r.returncode in (0, 1) and os.path.isdir(to) else {}


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name_, data in files.items():
            z.writestr(name_, data)


def app():
    """A made-up Arcla for Windows: two of Arcla's own files, another project's library that is
    signed by its makers, another's that is not, and a file that is no program."""
    other = program(details(product="Other Library", company="Someone"), body=b"other")
    return {
        "arcla/arcla.exe": program(details(), body=b"the browser" * 9),
        "arcla/gmp/0.1/codec.dll": program(details(company="Mozilla Foundation"), body=b"a codec"),
        "arcla/other.dll": other,
        "arcla/theirs.dll": sign(program(details(product="Windows App SDK", company="Microsoft Corporation")),
                                 signer="Microsoft Corporation"),
        "arcla/application.ini": b"[App]\nVersion=161.0\n",
    }


ARCLA = ["arcla/arcla.exe", "arcla/gmp/0.1/codec.dll"]


def signed_app(files, **how):
    return {n: sign(d, **how) if n in ARCLA else d for n, d in files.items()}


def main():
    work = tempfile.mkdtemp()
    try:
        tests(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if left_out:
        print("Left out: " + "; ".join(left_out), flush=True)
        if os.environ.get("CI"):
            problems.append("parts were left out in CI: " + "; ".join(left_out))
    if problems:
        print(f"\nFAILED: {len(problems)} problem(s)")
        for p in problems:
            print(" -", p)
        return 1
    print("\nPassed" + (" (without: " + "; ".join(left_out) + ")" if left_out else ""))
    return 0


def tests(work):
    path = lambda *parts: os.path.join(work, *parts)

    step("1. A program's version details are read, and changed in place, or moved to the end of its resources when longer")
    exe = program(details(product="Firefox", company="Mozilla", description="Firefox", version="18.05"), overlay=b"tail")
    about = winsign.describe(exe)
    check(about["product"] == "Firefox" and about["version"] == "18.05" and about["company"] == "Mozilla",
          f"read {about['product']!r} {about['version']!r} {about['company']!r}")
    changed = winsign.set_version_strings(exe, {"ProductName": "Arcla", "CompanyName": "Arcla",
                                                "FileDescription": "Arcla Setup", "ProductVersion": "161.0"})
    about = winsign.describe(changed)
    strings = about["pe"].version_strings()
    check(strings.get("ProductName") == "Arcla" and strings.get("FileDescription") == "Arcla Setup" and
          strings.get("ProductVersion") == "161.0" and strings.get("FileVersion") == "18.05" and
          strings.get("OriginalFilename") == "made-up.exe", f"after the change: {strings}")
    check(len(changed) == len(exe) and changed.endswith(b"tail"), "the file's size and what follows it stay")
    for changes, why in (({"ProductName": "A much longer name than there is room for, by far"}, "need"),
                         ({"NoSuchDetail": "x"}, "no such version details")):
        try:
            winsign.set_version_strings(exe, changes)
            check(False, f"{changes} was accepted")
        except winsign.Problem as e:
            check(why in str(e), f"{changes}: {e}")
    # Longer than there is room for: at the end of the resources, which grow, when nothing follows them.
    alone = program(details(product="Firefox", company="Mozilla", description="Firefox", version="18.05"), body=b"sfx")
    grown = winsign.set_version_strings(alone, {"ProductName": "Arcla", "CompanyName": "Arcla",
                                                "FileDescription": "Arcla Setup", "ProductVersion": "161.10.10",
                                                "FileVersion": "161.10.10"})
    pe = winsign.PE(grown)
    strings = pe.version_strings()
    _, at, size = pe.version_entry()
    rva, rsize = struct.unpack_from("<II", grown, pe.resources_at)
    vsize, va, raw_size, raw = pe.sections[0]
    check(strings.get("ProductVersion") == "161.10.10" and strings.get("FileVersion") == "161.10.10" and
          strings.get("OriginalFilename") == "made-up.exe" and strings.get("ProductName") == "Arcla",
          f"after a longer change: {strings}")
    check(len(grown) > len(alone) and len(grown) == raw + raw_size and at + size <= raw + vsize and
          rva + rsize == va + vsize and grown[raw:len(alone)].count(b"sfx") == 1 and
          struct.unpack_from("<I", grown, 0x40 + 24 + 56)[0] >= va + vsize,
          "the resource section, its size and the image's size grow to hold them; nothing else moves")
    check(winsign.describe(b"[App]\n") is None and winsign.describe(program(None))["product"] == "",
          "a text file is no program; a program without version details has no product name")

    step("2. The digest a signature is made over leaves out the signature and the checksum")
    plain = program(details(), body=b"abc")
    signed = sign(plain)
    check(winsign.PE(signed).digest() == winsign.PE(plain).digest(), "signing changes the digest")
    with_checksum = bytearray(plain)
    struct.pack_into("<I", with_checksum, winsign.PE(plain).checksum_at, 0x12345678)
    check(winsign.PE(bytes(with_checksum)).digest() == winsign.PE(plain).digest(), "the checksum changes the digest")
    other = bytearray(plain)
    other[0x230] ^= 1
    check(winsign.PE(bytes(other)).digest() != winsign.PE(plain).digest(), "another file has the same digest")
    odd = program(details(), overlay=b"12345")  # a length that signing pads
    check(winsign.PE(sign(odd)).digest() == winsign.PE(odd).digest(), "padding a file to sign it changes the digest")
    said = winsign.read_signature(winsign.PE(signed).signatures()[0])
    check(said["signer"] == SIGNER and said["timestamp"] and said["algorithm"] == "sha256" and
          said["digest"] == winsign.PE(plain).digest(), f"the signature says {said}")

    step("3. A signed .zip is accepted when it is what was sent plus signatures on Arcla's files")
    before = app()
    write_zip(path("sent.zip"), before)
    write_zip(path("good.zip"), signed_app(before))
    r = run("check", "--signer", SIGNER, "--version", "161.0", "--timestamp", "--unsigned", path("sent.zip"), path("good.zip"))
    check(r.returncode == 0 and "2 Arcla files signed by Test Signer" in r.stdout, f"a good .zip: {r.stdout}{r.stderr}")
    r = run("check", "--signer", SIGNER, path("good.zip"))
    check(r.returncode == 0, f"a good .zip, without what was sent: {r.stderr}")
    r = run("list", path("good.zip"))
    check("arcla/arcla.exe: Arcla 161.0, signed by Test Signer" in r.stdout and
          "arcla/other.dll: Other Library 161.0, not signed" in r.stdout and
          "arcla/theirs.dll: Windows App SDK 161.0, signed by Microsoft Corporation" in r.stdout and
          "application.ini" not in r.stdout, f"list: {r.stdout}{r.stderr}")

    step("4. Each way it can be wrong is refused")

    def refused(what, files, expect, *more, sent="sent.zip"):
        write_zip(path("bad.zip"), files)
        args = ["check", "--signer", SIGNER, "--version", "161.0", "--timestamp"]
        if sent:
            args += ["--unsigned", path(sent)]
        r = run(*args, *more, path("bad.zip"))
        check(r.returncode == 1 and expect in r.stderr, f"{what}: exit {r.returncode}, said: {r.stderr.strip()}")

    good = signed_app(before)
    refused("an Arcla file left unsigned", {**good, "arcla/arcla.exe": before["arcla/arcla.exe"]},
            "arcla/arcla.exe: not signed")
    refused("the .zip as it was sent", before, "arcla/gmp/0.1/codec.dll: not signed")
    refused("signed by someone else", signed_app(before, signer="Somebody Else"),
            "arcla/arcla.exe: signed by 'Somebody Else', not 'Test Signer'")
    refused("a signer whose name only starts the same", signed_app(before, signer=SIGNER + " Ltd"), "not 'Test Signer'")
    tampered = bytearray(good["arcla/arcla.exe"])
    tampered[0x260] ^= 1
    refused("a signed file changed afterwards", {**good, "arcla/arcla.exe": bytes(tampered)},
            "arcla/arcla.exe: the signature is over other content than the file's")
    refused("a signature without a timestamp", signed_app(before, timestamp=False),
            "arcla/arcla.exe: the signature has no timestamp")
    refused("a SHA-1 signature", signed_app(before, algorithm=SHA1), "signed over a SHA-1 digest")
    refused("another product version", good, "product version '161.0', not '162.0'", "--version", "162.0")
    swapped = program(details(), body=b"something else entirely")
    refused("a signed file that is not the one sent", {**good, "arcla/arcla.exe": sign(swapped)},
            "arcla/arcla.exe: is not the file that was sent plus a signature")
    refused("another project's file changed", {**good, "arcla/other.dll": good["arcla/other.dll"] + b"x"},
            "arcla/other.dll: is not an Arcla file and came back changed")
    refused("another project's file signed as Arcla's", {**good, "arcla/other.dll": sign(before["arcla/other.dll"])},
            "arcla/other.dll: is not an Arcla file and came back changed")
    refused("a file that is no program changed", {**good, "arcla/application.ini": b"[App]\nVersion=1\n"},
            "arcla/application.ini: is not an Arcla file and came back changed")
    refused("a file added", {**good, "arcla/extra.dll": sign(program(details()))},
            "arcla/extra.dll: not in what was sent for signing")
    refused("a file missing", {n: d for n, d in good.items() if n != "arcla/other.dll"},
            "arcla/other.dll: sent for signing and not in what came back")
    plain = before["arcla/arcla.exe"]
    twice = attach(plain, signature(winsign.PE(plain).digest()), signature(winsign.PE(plain).digest()))
    refused("two signatures", {**good, "arcla/arcla.exe": twice}, "arcla/arcla.exe: 2 signatures")
    trailing = good["arcla/arcla.exe"] + b"more"
    refused("data after the signature", {**good, "arcla/arcla.exe": trailing}, "arcla/arcla.exe: data after the signature")
    write_zip(path("presigned.zip"), {**before, "arcla/arcla.exe": sign(before["arcla/arcla.exe"], signer="Earlier")})
    refused("a file that was signed before it was sent", good, "arcla/arcla.exe: was signed already when it was sent",
            sent="presigned.zip")
    refused("nothing of Arcla's in it", {"arcla/other.dll": before["arcla/other.dll"]},
            "no file whose product name is Arcla", sent=None)
    garbage = bytearray(good["arcla/arcla.exe"])
    table = winsign.PE(bytes(garbage)).certificate_table()[0]
    garbage[table + 8:table + 12] = b"\x30\x84\xff\xff"
    refused("a signature that cannot be read", {**good, "arcla/arcla.exe": bytes(garbage)}, "arcla/arcla.exe: ")
    with zipfile.ZipFile(path("twice.zip"), "w") as z:
        z.writestr("arcla/application.ini", b"[App]\nVersion=666\n")
        for name_, data in good.items():
            z.writestr(name_, data)
    r = run("check", "--signer", SIGNER, "--unsigned", path("sent.zip"), path("twice.zip"))
    check(r.returncode == 1 and "more than one entry named arcla/application.ini" in r.stderr,
          f"a .zip with two entries of one name: exit {r.returncode}, said: {r.stderr.strip()}")
    # A file whose version details cannot be read may be Arcla's: that is a problem, not "another project's".
    for what, damage in (("too long for the file", lambda at: (at, b"\xff\xff")),
                         ("a name without an end", lambda at: (at + 6, b"V\0" * 400))):
        size = len(good["arcla/other.dll"])
        broken = bytearray(good["arcla/other.dll"])
        at, patch = damage(winsign.PE(bytes(broken)).version_entry()[1])
        broken[at:at + len(patch)] = patch
        broken = bytes(broken[:size])
        refused(f"version details that cannot be read ({what})", {**good, "arcla/other.dll": broken},
                "arcla/other.dll: version details this cannot read")
        write_zip(path("unreadable.zip"), {**before, "arcla/other.dll": broken})
        r = run("config", path("unreadable.zip"))
        check(r.returncode == 1 and "arcla/other.dll: version details this cannot read" in r.stderr,
              f"config on a build with such a file ({what}): exit {r.returncode}, said: {r.stderr.strip()}")

    step("5. One file is checked the same way (setup.exe, the installer)")
    setup = program(details(description="Arcla Installer"), body=b"setup")
    for name_, data in (("setup.exe", setup), ("setup-signed.exe", sign(setup)), ("setup-other.exe", sign(swapped))):
        with open(path(name_), "wb") as f:
            f.write(data)
    r = run("check", "--signer", SIGNER, "--timestamp", "--unsigned", path("setup.exe"), path("setup-signed.exe"))
    check(r.returncode == 0 and "1 Arcla file signed" in r.stdout, f"a signed setup.exe: {r.stdout}{r.stderr}")
    r = run("check", "--signer", SIGNER, "--unsigned", path("setup.exe"), path("setup-other.exe"))
    check(r.returncode == 1 and "is not the file that was sent plus a signature" in r.stderr, f"another setup.exe: {r.stderr}")
    r = run("check", "--signer", SIGNER, path("setup.exe"))
    check(r.returncode == 1 and "not signed" in r.stderr, f"an unsigned setup.exe: {r.stderr}")

    step("6. The SignPath configuration names Arcla's files, and the check says when it no longer does")
    r = run("config", path("sent.zip"))
    with open(path("app.xml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(r.stdout)
    check(r.returncode == 0 and '<include path="arcla.exe" />' in r.stdout and
          '<include path="gmp/0.1/codec.dll" />' in r.stdout and "other.dll" not in r.stdout and
          "theirs.dll" not in r.stdout and 'product-name="Arcla" product-version="${productVersion}"' in r.stdout and
          '<pe-file path="setup.exe"' in r.stdout, f"config: {r.stdout}{r.stderr}")
    r = run("files", path("app.xml"))
    check(r.stdout.split() == ["arcla.exe", "gmp/0.1/codec.dll"], f"files: {r.stdout}{r.stderr}")
    r = run("config-check", path("app.xml"), path("sent.zip"))
    check(r.returncode == 0, f"config-check on the same build: {r.stderr}")
    write_zip(path("newer.zip"), {**before, "arcla/new.dll": program(details())})
    r = run("config-check", path("app.xml"), path("newer.zip"))
    check(r.returncode == 1 and "new.dll is in the build and not in" in r.stderr, f"a build with a new file: {r.stderr}")
    write_zip(path("older.zip"), {n: d for n, d in before.items() if "codec" not in n})
    r = run("config-check", path("app.xml"), path("older.zip"))
    check(r.returncode == 1 and "gmp/0.1/codec.dll is in" in r.stderr and "not an Arcla file of the build" in r.stderr,
          f"a build without a listed file: {r.stderr}")
    r = run("config-check", os.path.join(LAYER, "signpath", "app.xml"), path("sent.zip"))
    check(r.returncode == 1 and "xul.dll" in r.stderr, "the real configuration names xul.dll, which this made-up build lacks")

    step("7. The installer is built again from signed files")
    tool = next((t for t in ("7z", "7zz", "7za") if shutil.which(t)), None)
    if not tool:
        left_out.append("building the installer again (no 7z command)")
        return
    stub = program(details(product="Firefox", company="Mozilla", description="Firefox", version="18.05"), body=b"sfx")
    tag = b';!@Install@!UTF-8!\nTitle="Mozilla Firefox"\nRunProgram="setup.exe"\n;!@InstallEnd@!'

    def installer(to, files):
        stage = tempfile.mkdtemp(dir=work)
        for name_, data in files.items():
            full = os.path.join(stage, *name_.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
        archive = os.path.join(stage, "..", os.path.basename(to) + ".7z")
        subprocess.run([tool, "a", "-r", "-t7z", archive], cwd=stage, check=True, stdout=subprocess.DEVNULL)
        with open(archive, "rb") as a, open(to, "wb") as f:
            f.write(stub + tag + a.read())

    core = {"core/" + n[len("arcla/"):]: d for n, d in before.items()}
    installer(path("Arcla-setup.exe"), {"setup.exe": setup, **core})
    r = run("to-sign", path("sent.zip"), path("Arcla-setup.exe"), path("to-sign"))
    check(r.returncode == 0 and sorted(os.listdir(path("to-sign"))) == ["sent.zip", "setup.exe"] and
          open(path("to-sign", "setup.exe"), "rb").read() == setup, f"to-sign: {r.stdout}{r.stderr}")
    r = run("repack", path("Arcla-setup.exe"), path("good.zip"), path("setup-signed.exe"), path("repacked.exe"), "--version", "161.0.1")
    if check(r.returncode == 0, f"repack: {r.stdout}{r.stderr}"):
        with open(path("repacked.exe"), "rb") as f:
            new_stub, new_tag, _ = winsign.split_installer(f.read())
        strings = winsign.PE(new_stub).version_strings()
        check(strings.get("ProductName") == "Arcla" and strings.get("CompanyName") == "Arcla" and
              strings.get("ProductVersion") == "161.0.1" and strings.get("FileDescription") == "Arcla Setup",
              f"the new installer's details: {strings}")
        check(b'Title="Arcla"' in new_tag and b"Firefox" not in new_tag and b'RunProgram="setup.exe"' in new_tag,
              f"the new installer's settings: {new_tag}")
        subprocess.run([tool, "x", "-y", "-o" + path("unpacked"), path("repacked.exe")], check=True, stdout=subprocess.DEVNULL)
        got = winsign.read_files(path("unpacked"))
        want = {"setup.exe": sign(setup), **{"core/" + n[len("arcla/"):]: d for n, d in good.items()}}
        check(got == want, f"the new installer holds {sorted(got)}; expected the signed files")
        with open(path("repacked.exe"), "rb") as f:
            whole = f.read()
        with open(path("repacked-signed.exe"), "wb") as f:
            f.write(sign(whole))
        check(unsigned(sign(whole)) == whole + b"\0" * (-len(whole) % 8), "taking a signature off gives the file back")
        check(unpack(tool, path("repacked-signed.exe"), path("unpacked-signed")) == want,
              "the new installer, signed, still holds the signed files")
    installer(path("other-setup.exe"), {"setup.exe": setup, **core, "core/left-over.dll": b"x"})
    r = run("repack", path("other-setup.exe"), path("good.zip"), path("setup-signed.exe"), path("no.exe"))
    check(r.returncode == 1 and "do not hold the same files" in r.stderr and not os.path.exists(path("no.exe")),
          f"an installer with another set of files: {r.stderr}")
    with open(path("not-installer.exe"), "wb") as f:
        f.write(stub)
    r = run("repack", path("not-installer.exe"), path("good.zip"), path("setup-signed.exe"), path("no.exe"))
    check(r.returncode == 1 and "not a Firefox-style installer" in r.stderr, f"a file that is no installer: {r.stderr}")

    step("8. The rehearsal: real signatures from a throwaway certificate, through every step")
    missing = [t for t in ("osslsigncode", "openssl", "unzip", "bash") if not shutil.which(t)]
    if missing:
        left_out.append("the rehearsal (no " + ", ".join(missing) + ")")
        return
    env = dict(os.environ, ARCLA_PRODUCT_VERSION="161.0", ARCLA_SIGNPATH_CONFIG=path("app.xml"))
    r = subprocess.run(["bash", REHEARSAL, path("to-sign"), path("Arcla-setup.exe"), path("rehearsed")],
                       env=env, capture_output=True, text=True, check=False)
    if not check(r.returncode == 0, f"the rehearsal: {r.stdout}{r.stderr}"):
        return
    name_ = r.stdout.strip().splitlines()[-1]
    # A build with a file the configuration does not name: refused, or a warning and the build's own list.
    os.makedirs(path("to-sign-newer"))
    shutil.copy(path("newer.zip"), path("to-sign-newer", "newer.zip"))
    shutil.copy(path("to-sign", "setup.exe"), path("to-sign-newer", "setup.exe"))
    installer(path("newer-setup.exe"), {"setup.exe": setup, **core, "core/new.dll": program(details())})
    drift = ["bash", REHEARSAL, path("to-sign-newer"), path("newer-setup.exe")]
    r = subprocess.run(drift + [path("no-rehearsal")], env=env, capture_output=True, text=True, check=False)
    check(r.returncode == 1 and "new.dll is in the build and not in" in r.stderr and not os.listdir(path("no-rehearsal")),
          f"a rehearsal on a build with a new file: exit {r.returncode}: {r.stdout}{r.stderr}")
    r = subprocess.run(drift + [path("rehearsed-newer")], env=dict(env, ARCLA_SIGNPATH_DRIFT="warn"),
                       capture_output=True, text=True, check=False)
    check(r.returncode == 0 and "::warning" in r.stdout, f"the same, told to warn: exit {r.returncode}: {r.stdout}{r.stderr}")
    r = run("check", "--signer", name_, "--unsigned", path("newer.zip"), path("rehearsed-newer", "newer.zip"))
    check(r.returncode == 0 and "3 Arcla files signed" in r.stdout, f"it signed the new file too: {r.stdout}{r.stderr}")
    check(sorted(os.listdir(path("rehearsed"))) == ["Arcla-setup.exe", "sent.zip"], f"it left {os.listdir(path('rehearsed'))}")
    r = run("check", "--signer", name_, "--version", "161.0", "--unsigned", path("sent.zip"), path("rehearsed", "sent.zip"))
    check(r.returncode == 0 and "2 Arcla files signed" in r.stdout, f"the rehearsed .zip: {r.stdout}{r.stderr}")
    r = run("check", "--signer", name_, "--version", "161.0", path("rehearsed", "Arcla-setup.exe"))
    check(r.returncode == 0, f"the rehearsed installer: {r.stdout}{r.stderr}")
    r = run("check", "--signer", name_, "--timestamp", path("rehearsed", "sent.zip"))
    check(r.returncode == 1 and "no timestamp" in r.stderr, "a rehearsal's signatures have no timestamp, and the check says so")
    inside = unpack(tool, path("rehearsed", "Arcla-setup.exe"), path("rehearsed-unpacked"))
    zipped = winsign.read_files(path("rehearsed", "sent.zip"))
    check({n: d for n, d in inside.items() if n != "setup.exe"} == {"core/" + n[len("arcla/"):]: d for n, d in zipped.items()},
          f"the rehearsed installer holds {sorted(inside)}, not the files of the rehearsed .zip")
    check(hashlib.sha256(inside.get("core/other.dll", b"")).digest() == hashlib.sha256(before["arcla/other.dll"]).digest(),
          "another project's file went through unchanged")
    check(winsign.PE(inside.get("setup.exe", setup)).signatures() != [], "setup.exe in the rehearsed installer is signed")


if __name__ == "__main__":
    sys.exit(main())
