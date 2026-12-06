#!/usr/bin/env python3
"""Ad-hoc code signing for the macOS app, and a check of the result. Runs on Linux (docs/updates.md).

  macsign.py sign APP --firefox SRC [--rcodesign PATH]
  macsign.py verify APP [--adhoc-hardened]
  macsign.py info APP

sign    signs Arcla.app in place with rcodesign (get-rcodesign.sh): every program, library,
        framework and helper app inside, then the app itself, each with the hardened runtime and
        the entitlements Firefox gives it (table below). There is no certificate: the signature
        is "ad-hoc", which says the app is whole, not who made it. Then it runs verify.
verify  checks a signed app without Apple's tools, with Python's standard library only:
        - every Mach-O file has a signature of its own (not the bare one the linker adds), and
          the hash of each of its pages, of its entitlements and of its requirements matches,
          with nothing before or after the signature left out;
        - the app and every app or framework inside it is sealed: its program is bound to its
          Info.plist and to _CodeSignature/CodeResources, and CodeResources lists every file
          with its hash, every nested program with its code hash, and nothing that is missing.
        With --adhoc-hardened it also requires what sign produces: ad-hoc, hardened runtime, and
        the entitlements of the table.
info    prints each Mach-O file's signature.

This checks what macOS checks when it validates a signature. It cannot say that macOS will open the
app: only a Mac can.
"""
import argparse
import fnmatch
import hashlib
import os
import plistlib
import struct
import subprocess
import sys
import tempfile

# What gets which entitlements, after Firefox's own table for a build without a certificate
# (taskcluster/config.yml, mac-signing, "default"). The entitlement files are Firefox's, in
# security/mac/hardenedruntime/developer/. First match wins; None is "no entitlements". Paths are
# relative to the app; a nested app or framework is named as a whole.
SIGNING = [
    ("Contents/MacOS/plugin-container.app", "plugin-container.xml"),
    ("Contents/MacOS/media-plugin-helper.app", "media-plugin-helper.xml"),
    ("Contents/MacOS/gpu-helper.app", "utility.xml"),
    ("Contents/MacOS/crashreporter.app", "utility.xml"),
    ("Contents/MacOS/crashhelper", "utility.xml"),
    ("Contents/MacOS/pingsender", "utility.xml"),
    ("Contents/MacOS/nmhproxy", "utility.xml"),
    ("Contents/Frameworks/ChannelPrefs.framework", "utility.xml"),
    # Firefox's updater: the app that installs an update, its framework, and the copy macOS would
    # run with administrator rights (which needs a Developer ID, so it is never used by Arcla).
    ("Contents/MacOS/updater.app/Contents/Frameworks/UpdateSettings.framework", "utility.xml"),
    ("Contents/MacOS/updater.app", "utility.xml"),
    ("Contents/Library/LaunchServices/org.mozilla.updater", "utility.xml"),
    # Firefox's helper for installing from a mounted .dmg, built with the updater.
    ("Contents/Library/LaunchServices/org.mozilla.dmgInstallHelper", "utility.xml"),
    ("Contents/MacOS/XUL", None),
    ("Contents/MacOS/*.dylib", None),
    ("Contents/Resources/gmp-clearkey/*/*.dylib", None),
]
MAIN_ENTITLEMENTS = "browser.xml"
# Firefox's files for unsigned builds also let a debugger attach and let DYLD_ variables load
# code into the app. Those are for developing Firefox; its released builds have neither, and
# Arcla's do not either.
DROPPED_ENTITLEMENTS = (
    "com.apple.security.get-task-allow",
    "com.apple.security.cs.allow-dyld-environment-variables",
)

CS_ADHOC = 0x2
CS_RUNTIME = 0x10000
CS_LINKER_SIGNED = 0x20000
MAGIC_SUPERBLOB = 0xFADE0CC0
MAGIC_CODEDIRECTORY = 0xFADE0C02
SLOT_INFO, SLOT_REQUIREMENTS, SLOT_RESOURCES, SLOT_ENTITLEMENTS, SLOT_DER_ENTITLEMENTS = 1, 2, 3, 5, 7
SLOT_CMS = 0x10000  # a certificate's signature; an ad-hoc one has this part empty
# hashType: (hashlib name, length kept). The higher type is the one macOS goes by.
HASHES = {1: ("sha1", 20), 2: ("sha256", 32), 3: ("sha256", 20), 4: ("sha384", 48)}
BUNDLE_SUFFIXES = (".app", ".framework", ".bundle", ".xpc", ".appex", ".plugin")


class Problem(Exception):
    pass


def rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def macho_slices(data):
    """[(offset, size)] of each Mach-O in the file: one, or one per architecture; [] for other files."""
    magic = data[:4]
    if magic in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe"):
        return [(0, len(data))]
    if magic in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf") and len(data) >= 8:
        count = struct.unpack(">I", data[4:8])[0]
        if not 0 < count <= 16:  # a Java class file starts with the same four bytes
            return []
        out = []
        for i in range(count):
            if magic[3] == 0xBE:
                offset, size = struct.unpack(">II", data[8 + 20 * i + 8:8 + 20 * i + 16])
            else:
                offset, size = struct.unpack(">QQ", data[8 + 32 * i + 8:8 + 32 * i + 24])
            if offset + size > len(data) or data[offset:offset + 4] not in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe"):
                raise Problem("broken fat Mach-O header")
            out.append((offset, size))
        return out
    return []


def is_macho(path):
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
    except OSError:
        return False
    try:
        if head[:4] in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
            return len(head) >= 8 and 0 < struct.unpack(">I", head[4:8])[0] <= 16
        return bool(macho_slices(head))
    except Problem:
        return True


class CodeDirectory:
    def __init__(self, blob):
        self.blob = blob
        (self.version, self.flags, self.hash_offset, ident_offset, self.special_slots, self.code_slots,
         self.code_limit, self.hash_size, self.hash_type, _platform, page_shift, _spare) = struct.unpack(
            ">IIIIIIIBBBBI", blob[8:44])
        if self.version >= 0x20300:
            limit64 = struct.unpack(">Q", blob[56:64])[0]
            if limit64:
                self.code_limit = limit64
        self.page_size = 1 << page_shift if page_shift else 0
        if self.hash_type not in HASHES or HASHES[self.hash_type][1] != self.hash_size:
            raise Problem("unknown hash type %d" % self.hash_type)
        self.identifier = blob[ident_offset:blob.index(b"\0", ident_offset)].decode("utf-8", "replace")

    def digest(self, data):
        name, length = HASHES[self.hash_type]
        return hashlib.new(name, data).digest()[:length]

    def slot(self, index):
        """The stored hash of code page `index`, or of special slot `-index`; None when there is none."""
        if index < 0 and -index > self.special_slots:
            return None
        start = self.hash_offset + index * self.hash_size
        value = self.blob[start:start + self.hash_size]
        return None if index < 0 and not any(value) else value

    def cdhash(self):
        return self.digest(self.blob)[:20]


class Signature:
    """The embedded signature of one Mach-O (one architecture of the file)."""

    def __init__(self, data, offset, size):
        self.data, self.offset, self.size = data, offset, size
        self.blobs = {}
        self.directories = []
        self.directory = None
        blob = self._find()
        if blob is None:
            return
        magic, length, count = struct.unpack(">III", blob[:12])
        if magic != MAGIC_SUPERBLOB or length > len(blob):
            raise Problem("signature is not a superblob")
        for i in range(count):
            kind, start = struct.unpack(">II", blob[12 + 8 * i:20 + 8 * i])
            blob_magic, blob_length = struct.unpack(">II", blob[start:start + 8])
            if start + blob_length > length:
                raise Problem("signature blob runs past the signature")
            self.blobs[kind] = blob[start:start + blob_length]
            if blob_magic == MAGIC_CODEDIRECTORY:
                self.directories.append(CodeDirectory(self.blobs[kind]))
        if not self.directories:
            raise Problem("signature has no code directory")
        # macOS goes by the strongest one.
        self.directory = max(self.directories, key=lambda d: d.hash_type)

    def _find(self):
        data, base = self.data, self.offset
        is64 = data[base:base + 4] == b"\xcf\xfa\xed\xfe"
        ncmds = struct.unpack("<I", data[base + 16:base + 20])[0]
        at = base + (32 if is64 else 28)
        for _ in range(ncmds):
            cmd, cmdsize = struct.unpack("<II", data[at:at + 8])
            if cmd == 0x1D:  # LC_CODE_SIGNATURE
                start, length = struct.unpack("<II", data[at + 8:at + 16])
                if start + length > self.size:
                    raise Problem("signature runs past the end of the file")
                self.signature_offset, self.signature_end = start, start + length
                return data[base + start:base + start + length]
            if cmdsize < 8:
                raise Problem("broken load command")
            at += cmdsize
        return None

    @property
    def signed(self):
        return bool(self.directories)

    def entitlements(self):
        blob = self.blobs.get(SLOT_ENTITLEMENTS)
        return read_plist(blob[8:], "its entitlements") if blob else {}

    def problems(self):
        """What is wrong inside this Mach-O: page hashes, and the blobs its code directory names."""
        out = []
        if self.signature_end != self.size:
            # The signature is the last thing in a Mach-O; nothing vouches for what follows it.
            out.append("%d bytes after the signature are not covered by it" % (self.size - self.signature_end))
        for d in self.directories:
            if d.code_limit > self.signature_offset:
                out.append("the signature covers itself")
                continue
            if d.code_limit < self.signature_offset:
                out.append("%d bytes before the signature are not covered by it" % (self.signature_offset - d.code_limit))
            page = d.page_size or d.code_limit
            pages = (d.code_limit + page - 1) // page if page else 0
            if pages != d.code_slots:
                out.append("%d code hashes for %d pages" % (d.code_slots, pages))
                continue
            for i in range(pages):
                chunk = self.data[self.offset + i * page:self.offset + min((i + 1) * page, d.code_limit)]
                if d.digest(chunk) != d.slot(i):
                    out.append("page %d does not match its hash: the file changed after signing" % i)
                    break
            for slot in (SLOT_REQUIREMENTS, SLOT_ENTITLEMENTS, SLOT_DER_ENTITLEMENTS):
                stored, blob = d.slot(-slot), self.blobs.get(slot)
                if blob is not None and (stored is None or d.digest(blob) != stored):
                    out.append("signature part %d does not match its hash" % slot)
                elif blob is None and stored is not None:
                    out.append("signature part %d is named but missing" % slot)
        return out


def read_plist(data, what):
    try:
        value = plistlib.loads(data)
    except Exception:  # plistlib raises several kinds
        value = None
    if not isinstance(value, dict):
        raise Problem("%s cannot be read as a property list" % what)
    return value


def signatures(path):
    with open(path, "rb") as f:
        data = f.read()
    return [Signature(data, offset, size) for offset, size in macho_slices(data)]


def walk_files(root):
    """Every file and link under root, as paths; links to folders are not followed."""
    for folder, dirs, files in os.walk(root):
        for name in list(dirs):
            if os.path.islink(os.path.join(folder, name)):
                dirs.remove(name)
                files.append(name)
        for name in files:
            yield os.path.join(folder, name)


class Bundle:
    """An app or framework: where its Info.plist, program and seal are."""

    def __init__(self, path):
        self.path = path
        if os.path.isfile(os.path.join(path, "Contents", "Info.plist")):  # an app
            self.root = os.path.join(path, "Contents")
            self.info = os.path.join(self.root, "Info.plist")
            program_dir = os.path.join(self.root, "MacOS")
        else:  # a framework without versions, as Firefox's are: its program, and Resources/Info.plist
            if os.path.lexists(os.path.join(path, "Versions")):
                # Its seal and links were never compared with what Apple's codesign writes.
                raise Problem("%s is a framework with versions, which this check does not know" % path)
            self.root = path
            self.info = os.path.join(self.root, "Resources", "Info.plist")
            program_dir = self.root
        if not os.path.isfile(self.info):
            raise Problem("%s has no Info.plist" % path)
        with open(self.info, "rb") as f:
            name = read_plist(f.read(), self.info).get("CFBundleExecutable")
        if not name:
            raise Problem("%s names no program (CFBundleExecutable)" % self.info)
        self.program = os.path.join(program_dir, name)
        self.resources = os.path.join(self.root, "_CodeSignature", "CodeResources")


def nested_bundles(app):
    out = []
    for folder, dirs, _files in os.walk(app):
        for name in dirs:
            if name.endswith(BUNDLE_SUFFIXES) and not os.path.islink(os.path.join(folder, name)):
                out.append(os.path.join(folder, name))
    return out


def omitted(path):
    """Files Apple's rules leave out of the seal (the rules2 list codesign writes into CodeResources)."""
    name = path.rsplit("/", 1)[-1]
    # CodeResources next to Info.plist is an old link to _CodeSignature/CodeResources.
    return (name == ".DS_Store" or path in ("Info.plist", "PkgInfo", "CodeResources") or
            (path.startswith("Resources/") and path.endswith(".lproj/locversion.plist")))


def verify_bundle(bundle, app, problems):
    """Check one bundle's seal. Returns the folders its seal names as nested code, to be checked too."""
    nested = []

    def bad(text):
        problems.append("%s: %s" % (rel(bundle.path, os.path.dirname(app)), text))

    if not os.path.isfile(bundle.program):
        bad("its program %s is missing" % rel(bundle.program, bundle.path))
        return nested
    if not os.path.isfile(bundle.resources):
        bad("not sealed: no _CodeSignature/CodeResources")
        return nested
    with open(bundle.resources, "rb") as f:
        resources_data = f.read()
    with open(bundle.info, "rb") as f:
        info_data = f.read()
    try:
        signed = [s for s in signatures(bundle.program) if s.signed]
    except (Problem, struct.error, ValueError) as e:
        bad("its program: %s" % e)
        return nested
    if not signed:
        bad("its program is not signed")
        return nested
    for s in signed:
        for d in s.directories:
            if d.slot(-SLOT_INFO) != d.digest(info_data):
                bad("its program is not bound to this Info.plist")
            if d.slot(-SLOT_RESOURCES) != d.digest(resources_data):
                bad("its program is not bound to this CodeResources")
    try:
        sealed = plistlib.loads(resources_data).get("files2")
    except Exception:  # plistlib raises several kinds
        sealed = None
    if not isinstance(sealed, dict):
        bad("CodeResources has no file list")
        return nested

    seen = set()
    for path in walk_files(bundle.root):
        name = rel(path, bundle.root)
        if name.startswith("_CodeSignature/") or path == bundle.program:
            continue
        # A nested app or framework is one entry, under its own folder's name.
        entry_name = name
        parts = name.split("/")
        for i in range(1, len(parts)):
            if "/".join(parts[:i]) in sealed:
                entry_name = "/".join(parts[:i])
                break
        entry = sealed.get(entry_name)
        if entry is None:
            if not omitted(name):
                bad("%s is not in the seal" % name)
            continue
        if entry_name in seen:
            continue
        seen.add(entry_name)
        target = os.path.join(bundle.root, *entry_name.split("/"))
        if not isinstance(entry, dict):
            bad("%s has an old-style entry without a SHA-256" % entry_name)
        elif "symlink" in entry:
            if not os.path.islink(target) or os.readlink(target) != entry["symlink"]:
                bad("%s is not the link the seal names" % entry_name)
        elif "cdhash" in entry:
            try:
                if os.path.isdir(target):
                    nested.append(target)
                program = Bundle(target).program if os.path.isdir(target) else target
                found = [s.directory.cdhash() for s in signatures(program) if s.signed]
            except (Problem, OSError, struct.error, ValueError) as e:
                bad("%s: %s" % (entry_name, e))
                continue
            if entry["cdhash"] not in found:
                bad("%s was signed again or changed after the seal was made" % entry_name)
        elif "hash2" in entry:
            if os.path.islink(target) or not os.path.isfile(target):
                bad("%s is not the file the seal names" % entry_name)
                continue
            with open(target, "rb") as f:
                if hashlib.sha256(f.read()).digest() != entry["hash2"]:
                    bad("%s changed after the seal was made" % entry_name)
        else:
            bad("%s has an entry without a SHA-256" % entry_name)
    for name, entry in sealed.items():
        if name not in seen and not (isinstance(entry, dict) and entry.get("optional")):
            bad("%s is in the seal but not in the app" % name)
    return nested


def wanted_entitlements(app, path):
    """The entitlement file the table gives a Mach-O at this path; None for none."""
    name = rel(path, app)
    main = rel(Bundle(app).program, app)
    if name == main:
        return MAIN_ENTITLEMENTS
    for pattern, entitlements in SIGNING:
        if fnmatch.fnmatchcase(name, pattern) or name.startswith(pattern + "/"):
            return entitlements
    raise Problem("%s is not in macsign.py's table (compare Firefox's taskcluster/config.yml, mac-signing)" % name)


def entitlement_keys(firefox, name):
    path = os.path.join(firefox, "security", "mac", "hardenedruntime", "developer", name)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Problem("no entitlements file %s (%s): is --firefox the Firefox source?" % (path, e.strerror))
    return {k: v for k, v in read_plist(data, path).items() if k not in DROPPED_ENTITLEMENTS}


def verify(app, adhoc_hardened=False, firefox=None):
    """(every problem with the app's signature, as text; how many Mach-O files; how many bundles)."""
    app = os.path.abspath(app)
    problems = []
    count = 0
    for path in walk_files(app):
        if os.path.islink(path) or not is_macho(path):
            continue
        count += 1
        name = rel(path, app)
        try:
            found = signatures(path)
        except (Problem, struct.error, ValueError) as e:
            problems.append("%s: %s" % (name, e))
            continue
        for s in found:
            if not s.signed:
                problems.append("%s: not signed" % name)
                continue
            if s.directory.flags & CS_LINKER_SIGNED:
                problems.append("%s: only has the signature the linker adds" % name)
            problems.extend("%s: %s" % (name, p) for p in s.problems())
            if not adhoc_hardened:
                continue
            if not s.directory.flags & CS_ADHOC or len(s.blobs.get(SLOT_CMS, b"")) > 8:
                problems.append("%s: not an ad-hoc signature" % name)
            if not s.directory.flags & CS_RUNTIME:
                problems.append("%s: no hardened runtime" % name)
            try:
                wanted = wanted_entitlements(app, path)
                have = s.entitlements()
                if firefox:
                    if have != (entitlement_keys(firefox, wanted) if wanted else {}):
                        problems.append("%s: entitlements are not those of %s: %s" % (name, wanted, sorted(have)))
                elif bool(have) != bool(wanted) or any(k in have for k in DROPPED_ENTITLEMENTS):
                    problems.append("%s: unexpected entitlements: %s" % (name, sorted(have)))
            except Problem as e:
                problems.append(str(e))
    if not count:
        problems.append("no Mach-O files in %s" % app)
    # The app, every folder inside it that looks like a bundle, and every folder a seal names as
    # nested code: a seal vouches for such a folder only through that folder's own seal.
    todo = [app] + nested_bundles(app)
    done = set()
    while todo:
        path = os.path.normpath(todo.pop(0))
        if path in done:
            continue
        done.add(path)
        try:
            todo.extend(verify_bundle(Bundle(path), app, problems))
        except (Problem, OSError, struct.error, ValueError) as e:
            problems.append("%s: %s" % (rel(path, os.path.dirname(app)), e))
    return problems, count, len(done)


def sign(app, firefox, rcodesign):
    app = os.path.abspath(app)
    main = Bundle(app).program
    with tempfile.TemporaryDirectory() as tmp:
        def entitlements_file(name):
            path = os.path.join(tmp, name)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    plistlib.dump(entitlement_keys(firefox, name), f)
            # rcodesign runs in that folder and gets the bare name: it reads everything before a
            # colon as a path inside the app, and a folder's full path can have one.
            return name

        # One run signs everything, inside out. A setting with "PATH:" in front is for that
        # nested program, app or framework; without it, for the app's own program.
        if os.path.dirname(rcodesign):
            rcodesign = os.path.abspath(rcodesign)  # it is started in another folder
        cmd = [rcodesign, "sign", "--code-signature-flags", "runtime",
               "--entitlements-xml-file", entitlements_file(MAIN_ENTITLEMENTS)]
        scoped = set()
        for path in walk_files(app):
            if os.path.islink(path) or not is_macho(path) or path == main:
                continue
            name = rel(path, app)
            wanted = wanted_entitlements(app, path)
            # A nested app or framework is named as a whole, a loose file by its own path; a
            # framework inside a nested app by itself (the longest name that holds the file).
            scope = name
            for pattern, _ in SIGNING:
                if name.startswith(pattern + "/") and (scope == name or len(pattern) > len(scope)):
                    scope = pattern
            if scope in scoped:
                continue
            scoped.add(scope)
            if ":" in scope:
                raise Problem("cannot name %s to rcodesign" % scope)
            cmd += ["--code-signature-flags", scope + ":runtime"]
            if wanted:
                cmd += ["--entitlements-xml-file", scope + ":" + entitlements_file(wanted)]
        cmd.append(app)
        print("signing %s (%d nested)" % (app, len(scoped)), flush=True)
        done = subprocess.run(cmd, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if done.returncode:
            print(done.stdout)
            raise Problem("rcodesign failed (%d)" % done.returncode)


def report(app, adhoc_hardened, firefox=None):
    problems, count, bundles = verify(app, adhoc_hardened, firefox)
    for p in problems:
        print("PROBLEM " + p)
    if problems:
        print("%s: the signature does NOT verify (%d problems)" % (app, len(problems)))
        return 1
    print("%s: signature verifies: %d Mach-O files, %d sealed bundles%s" % (
        app, count, bundles,
        ", ad-hoc with the hardened runtime" if adhoc_hardened else ""))
    return 0


def info(app):
    app = os.path.abspath(app)
    for path in sorted(walk_files(app)):
        if os.path.islink(path) or not is_macho(path):
            continue
        for s in signatures(path):
            if not s.signed:
                print("%s: not signed" % rel(path, app))
                continue
            d = s.directory
            kinds = [k for bit, k in ((CS_ADHOC, "ad-hoc"), (CS_RUNTIME, "runtime"), (CS_LINKER_SIGNED, "linker-signed"))
                     if d.flags & bit]
            print("%s: id=%s flags=%#x (%s) cdhash=%s entitlements=%s" % (
                rel(path, app), d.identifier, d.flags, ", ".join(kinds), d.cdhash().hex(),
                ",".join(k.replace("com.apple.security.", "") for k in sorted(s.entitlements())) or "none"))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("sign")
    p.add_argument("app")
    p.add_argument("--firefox", required=True, help="the Firefox source the app was built from")
    p.add_argument("--rcodesign", default="rcodesign")
    p = sub.add_parser("verify")
    p.add_argument("app")
    p.add_argument("--adhoc-hardened", action="store_true")
    p.add_argument("--firefox", help="with --adhoc-hardened: compare entitlements with this Firefox source's files")
    p = sub.add_parser("info")
    p.add_argument("app")
    args = parser.parse_args()
    try:
        if not os.path.isdir(args.app):
            raise Problem("%s is not a folder" % args.app)
        if args.command == "sign":
            sign(args.app, args.firefox, args.rcodesign)
            return report(args.app, True, args.firefox)
        if args.command == "verify":
            return report(args.app, args.adhoc_hardened, args.firefox)
        return info(args.app)
    except Problem as e:
        print("macsign.py: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
