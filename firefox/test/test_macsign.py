#!/usr/bin/env python3
"""Checks of scripts/macsign.py, which signs the macOS app and checks its signature (docs/updates.md).

  test_macsign.py [RCODESIGN]

RCODESIGN is the rcodesign program; without it, scripts/get-rcodesign.sh fetches the pinned one.
Runs on Linux. Makes a small made-up app with the layout of Arcla.app (a program, a library, a helper
app, a framework, resources; the Mach-O files are headers with no code), and checks that:

- before signing, verify refuses it, as it refuses the app Firefox's packaging leaves;
- sign makes it verify, ad-hoc with the hardened runtime, with Firefox's entitlements for each
  part and without the two that are only for developing Firefox;
- verify then refuses the app after each of: a changed resource, an added file, a removed file,
  a changed Info.plist, a changed byte in the program, in a library and in the helper's program,
  bytes added to a library, a changed entitlement, a removed seal, a part signed again on its own,
  a library without the hardened runtime, with only a linker's signature, or with none;
- verify also refuses a framework with versions (a layout it was never compared with Apple's on) and
  a file added to a helper whose folder does not look like a bundle, and names a missing --firefox;
- sign works when the temporary folder's path has a colon, and refuses an app with a program its
  table does not know.

Whether macOS opens a signed app is not something this can check: only a Mac can.
"""
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
MACSIGN = os.path.join(SCRIPTS, "macsign.py")
sys.path.insert(0, SCRIPTS)
sys.dont_write_bytecode = True  # no __pycache__ next to the scripts
import macsign  # noqa: E402

problems = []


def check(ok, text):
    print(("ok      " if ok else "PROBLEM ") + text, flush=True)
    if not ok:
        problems.append(text)


def run(*args):
    return subprocess.run([sys.executable, MACSIGN, *args], capture_output=True, text=True)


def macho(path, filetype, fill):
    """A 64-bit ARM Mach-O with a text segment of `fill` bytes and an empty symbol table."""
    text = 0x4000
    def segment(name, vmaddr, fileoff, filesize, prot, sections=b""):
        return struct.pack("<II16sQQQQIIII", 0x19, 72 + len(sections), name, vmaddr, 0x4000, fileoff, filesize,
                           prot, prot, len(sections) // 80, 0) + sections
    section = struct.pack("<16s16sQQIIIIIIII", b"__text", b"__TEXT", 0x100001000, text - 0x1000, 0x1000, 2, 0, 0,
                          0x80000400, 0, 0, 0)
    commands = (segment(b"__TEXT", 0x100000000, 0, text, 5, section) +
                segment(b"__LINKEDIT", 0x100004000, text, 16, 1) +
                struct.pack("<IIIIII", 0x2, 24, text, 0, text, 16))
    header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x0100000C, 0, filetype, 3, len(commands), 0, 0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write((header + commands).ljust(text, fill) + b"\0" * 16)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def info_plist(path, program, identifier):
    write(path, plistlib.dumps({"CFBundleExecutable": program, "CFBundleIdentifier": identifier,
                                "CFBundleName": program, "CFBundlePackageType": "APPL"}))


def make_app(app):
    c = os.path.join(app, "Contents")
    info_plist(os.path.join(c, "Info.plist"), "arcla", "app.arcla.test")
    write(os.path.join(c, "PkgInfo"), b"APPL????")
    macho(os.path.join(c, "MacOS", "arcla"), 2, b"a")
    macho(os.path.join(c, "MacOS", "XUL"), 6, b"x")
    macho(os.path.join(c, "MacOS", "libnss3.dylib"), 6, b"n")
    macho(os.path.join(c, "MacOS", "pingsender"), 2, b"p")
    helper = os.path.join(c, "MacOS", "plugin-container.app", "Contents")
    info_plist(os.path.join(helper, "Info.plist"), "plugin-container", "app.arcla.test.plugincontainer")
    macho(os.path.join(helper, "MacOS", "plugin-container"), 2, b"c")
    framework = os.path.join(c, "Frameworks", "ChannelPrefs.framework")
    info_plist(os.path.join(framework, "Resources", "Info.plist"), "ChannelPrefs", "app.arcla.test.channelprefs")
    macho(os.path.join(framework, "ChannelPrefs"), 6, b"f")
    write(os.path.join(c, "Resources", "application.ini"), b"[App]\nName=Arcla\n")
    write(os.path.join(c, "Resources", "browser", "omni.ja"), b"not really a jar")
    macho(os.path.join(c, "Resources", "gmp-clearkey", "0.1", "libclearkey.dylib"), 6, b"k")


def make_firefox(src):
    """The entitlement files of a Firefox source tree, with the two keys macsign.py drops."""
    debug = {"com.apple.security.get-task-allow": True, "com.apple.security.cs.allow-dyld-environment-variables": True}
    lv = {"com.apple.security.cs.disable-library-validation": True}
    jit = {"com.apple.security.cs.allow-jit": True}
    for name, keys in (("browser.xml", {**jit, **lv, "com.apple.security.device.camera": True}),
                       ("plugin-container.xml", {**jit, **lv}), ("media-plugin-helper.xml", lv), ("utility.xml", lv)):
        write(os.path.join(src, "security", "mac", "hardenedruntime", "developer", name),
              plistlib.dumps({**keys, **debug}))


def flip(path, at):
    with open(path, "r+b") as f:
        f.seek(at)
        byte = f.read(1)
        f.seek(at)
        f.write(bytes([byte[0] ^ 1]))


def rcodesign_path():
    if len(sys.argv) > 1:
        return sys.argv[1]
    done = subprocess.run(["bash", os.path.join(SCRIPTS, "get-rcodesign.sh")], capture_output=True, text=True)
    if done.returncode:
        sys.exit("no rcodesign: pass its path, or run on Linux\n" + done.stderr)
    return done.stdout.strip()


rcodesign = rcodesign_path()
with tempfile.TemporaryDirectory() as tmp:
    app = os.path.join(tmp, "Arcla.app")
    firefox = os.path.join(tmp, "firefox")
    make_app(app)
    make_firefox(firefox)
    c = os.path.join(app, "Contents")

    r = run("verify", app)
    check(r.returncode == 1 and "not signed" in r.stdout and "not sealed" in r.stdout, "an unsigned app does not verify")

    r = run("sign", app, "--firefox", firefox, "--rcodesign", rcodesign)
    check(r.returncode == 0 and "signature verifies: 7 Mach-O files, 3 sealed bundles, ad-hoc with the hardened runtime"
          in r.stdout, "sign signs the app and it verifies" + ("" if r.returncode == 0 else ": " + r.stdout + r.stderr))
    check(run("verify", app).returncode == 0, "verify accepts it")
    check(run("verify", app, "--adhoc-hardened").returncode == 0, "verify --adhoc-hardened accepts it")
    check(run("verify", app, "--adhoc-hardened", "--firefox", firefox).returncode == 0,
          "its entitlements are those of the Firefox source")
    for name in ("_CodeSignature/CodeResources", "MacOS/plugin-container.app/Contents/_CodeSignature/CodeResources",
                 "Frameworks/ChannelPrefs.framework/_CodeSignature/CodeResources"):
        check(os.path.isfile(os.path.join(c, *name.split("/"))), "sealed: Contents/" + name)

    def entitlements(*parts):
        return set(macsign.signatures(os.path.join(c, *parts))[0].entitlements())

    def flags(*parts):
        return macsign.signatures(os.path.join(c, *parts))[0].directory.flags

    main = entitlements("MacOS", "arcla")
    check("com.apple.security.cs.allow-jit" in main and "com.apple.security.device.camera" in main,
          "the program may use the JIT and the camera")
    check(entitlements("MacOS", "plugin-container.app", "Contents", "MacOS", "plugin-container") ==
          {"com.apple.security.cs.allow-jit", "com.apple.security.cs.disable-library-validation"},
          "the helper app has its own entitlements")
    check(entitlements("MacOS", "pingsender") == {"com.apple.security.cs.disable-library-validation"} ==
          entitlements("Frameworks", "ChannelPrefs.framework", "ChannelPrefs"), "pingsender and the framework have the utility ones")
    check(not entitlements("MacOS", "XUL") and not entitlements("MacOS", "libnss3.dylib") and
          not entitlements("Resources", "gmp-clearkey", "0.1", "libclearkey.dylib"), "libraries have none")
    every = [os.path.relpath(p, c) for p in macsign.walk_files(app) if macsign.is_macho(p)]
    check(len(every) == 7 and all(flags(p) == macsign.CS_ADHOC | macsign.CS_RUNTIME for p in every),
          "all seven are ad-hoc with the hardened runtime")
    check(not any(k in entitlements(p) for p in every for k in macsign.DROPPED_ENTITLEMENTS),
          "no debugger and no DYLD_ variables in any of them")
    r = run("info", app)
    check(r.returncode == 0 and "MacOS/arcla: id=app.arcla.test flags=0x10002 (ad-hoc, runtime)" in r.stdout, "info lists them")

    def broken(text, change, expect, *extra):
        copy = os.path.join(tmp, "copy", "Arcla.app")
        shutil.rmtree(os.path.dirname(copy), ignore_errors=True)
        shutil.copytree(app, copy, symlinks=True)
        change(os.path.join(copy, "Contents"))
        r = run("verify", copy, *extra)
        check(r.returncode == 1 and expect in r.stdout, "refused: " + text + ("" if r.returncode == 1 and expect in r.stdout
                                                                             else " (got: %s)" % r.stdout.strip()[-300:]))

    broken("a changed resource", lambda c: write(os.path.join(c, "Resources", "browser", "omni.ja"), b"another jar"),
           "Resources/browser/omni.ja changed after the seal was made")
    broken("an added file", lambda c: write(os.path.join(c, "Resources", "extra.js"), b"1"), "Resources/extra.js is not in the seal")
    broken("an added file in the helper app", lambda c: write(os.path.join(c, "MacOS", "plugin-container.app", "Contents", "x"), b"1"),
           "plugin-container.app: x is not in the seal")
    broken("a removed file", lambda c: os.remove(os.path.join(c, "Resources", "application.ini")),
           "Resources/application.ini is in the seal but not in the app")
    broken("a changed Info.plist", lambda c: info_plist(os.path.join(c, "Info.plist"), "arcla", "app.arcla.other"),
           "its program is not bound to this Info.plist")
    def append(path, data):
        with open(path, "ab") as f:
            f.write(data)

    broken("a changed seal", lambda c: append(os.path.join(c, "_CodeSignature", "CodeResources"), b"\n"),
           "its program is not bound to this CodeResources")
    broken("a changed byte in the program", lambda c: flip(os.path.join(c, "MacOS", "arcla"), 0x2000),
           "Contents/MacOS/arcla: page 2 does not match its hash")
    broken("a changed byte in a library", lambda c: flip(os.path.join(c, "MacOS", "XUL"), 0x3fff),
           "Contents/MacOS/XUL: page 3 does not match its hash")
    broken("a changed byte in the helper's program",
           lambda c: flip(os.path.join(c, "MacOS", "plugin-container.app", "Contents", "MacOS", "plugin-container"), 0x100),
           "plugin-container: page 0 does not match its hash")

    def in_signature(path, part, at):
        """Change one byte of one part of a Mach-O's signature (5 is its entitlements)."""
        blob = macsign.signatures(path)[0].blobs[part]
        with open(path, "rb") as f:
            flip(path, f.read().index(blob) + at)

    broken("a changed byte in the program's entitlements", lambda c: in_signature(os.path.join(c, "MacOS", "arcla"), 5, 40),
           "Contents/MacOS/arcla: signature part 5 does not match its hash")
    broken("bytes added after a library's signature", lambda c: append(os.path.join(c, "MacOS", "libnss3.dylib"), b"more"),
           "Contents/MacOS/libnss3.dylib: 4 bytes after the signature are not covered by it")
    broken("a removed seal", lambda c: shutil.rmtree(os.path.join(c, "_CodeSignature")), "not sealed")
    broken("a helper app's removed seal",
           lambda c: shutil.rmtree(os.path.join(c, "MacOS", "plugin-container.app", "Contents", "_CodeSignature")),
           "plugin-container.app: not sealed")

    def resign(path):
        subprocess.run([rcodesign, "sign", "--binary-identifier", "another", path], check=True, capture_output=True)

    broken("a helper's program signed again on its own",
           lambda c: resign(os.path.join(c, "MacOS", "plugin-container.app", "Contents", "MacOS", "plugin-container")),
           "MacOS/plugin-container.app was signed again or changed after the seal was made")
    broken("a library signed again on its own", lambda c: resign(os.path.join(c, "MacOS", "libnss3.dylib")),
           "MacOS/libnss3.dylib was signed again or changed after the seal was made")

    def set_flags(path, change):
        """Rewrite the flags of every code directory in a Mach-O's signature."""
        with open(path, "rb") as f:
            data = f.read()
        for d in macsign.signatures(path)[0].directories:
            with open(path, "r+b") as f:
                f.seek(data.index(d.blob) + 12)
                f.write(struct.pack(">I", change(d.flags)))

    broken("a library without the hardened runtime (with --adhoc-hardened)",
           lambda c: set_flags(os.path.join(c, "MacOS", "libnss3.dylib"), lambda flags: flags & ~macsign.CS_RUNTIME),
           "libnss3.dylib: no hardened runtime", "--adhoc-hardened")
    # What Firefox's packaging leaves: a signature marked as the linker's.
    broken("a library with only the linker's signature",
           lambda c: set_flags(os.path.join(c, "MacOS", "libnss3.dylib"), lambda flags: flags | macsign.CS_LINKER_SIGNED),
           "libnss3.dylib: only has the signature the linker adds")
    broken("an unsigned library", lambda c: macho(os.path.join(c, "MacOS", "libnss3.dylib"), 6, b"n"), "libnss3.dylib: not signed")

    broken("a framework with versions, which the check does not know",
           lambda c: os.mkdir(os.path.join(c, "Frameworks", "ChannelPrefs.framework", "Versions")),
           "ChannelPrefs.framework is a framework with versions")

    # A helper in a folder that does not look like a bundle by its name: signed by rcodesign itself,
    # since macsign.py's table does not know it. A file added to it later must still be noticed.
    odd = os.path.join(tmp, "odd", "Arcla.app")
    make_app(odd)
    inner = os.path.join(odd, "Contents", "MacOS", "helper.xyz", "Contents")
    info_plist(os.path.join(inner, "Info.plist"), "helper", "app.arcla.test.helper")
    macho(os.path.join(inner, "MacOS", "helper"), 2, b"h")
    subprocess.run([rcodesign, "sign", odd], check=True, capture_output=True)
    r = run("verify", odd)
    check(r.returncode == 0, "an app with a helper in an oddly named folder verifies" + ("" if r.returncode == 0 else ": " + r.stdout))
    write(os.path.join(inner, "Resources", "added.js"), b"1")
    r = run("verify", odd)
    check(r.returncode == 1 and "added.js is not in the seal" in r.stdout, "refused: a file added inside that helper")

    r = run("verify", app, "--adhoc-hardened", "--firefox", os.path.join(tmp, "no-firefox"))
    check(r.returncode == 1 and "no entitlements file" in r.stdout + r.stderr and "Traceback" not in r.stderr,
          "verify says so when --firefox is not a Firefox source")

    # rcodesign reads "a:b" as "b, for the part of the app at a": a temporary folder with a colon
    # in its path must not confuse it.
    colon = os.path.join(tmp, "with:colon")
    os.mkdir(colon)
    again = os.path.join(tmp, "again", "Arcla.app")
    make_app(again)
    r = subprocess.run([sys.executable, MACSIGN, "sign", again, "--firefox", firefox, "--rcodesign", rcodesign],
                       capture_output=True, text=True, env={**os.environ, "TMPDIR": colon})
    check(r.returncode == 0 and "signature verifies" in r.stdout, "sign works with a colon in the temporary folder's path")

    stranger = os.path.join(tmp, "stranger", "Arcla.app")
    make_app(stranger)
    macho(os.path.join(stranger, "Contents", "MacOS", "newhelper"), 2, b"h")
    r = run("sign", stranger, "--firefox", firefox, "--rcodesign", rcodesign)
    check(r.returncode == 1 and "Contents/MacOS/newhelper is not in macsign.py's table" in r.stderr and
          not os.path.exists(os.path.join(stranger, "Contents", "_CodeSignature")),
          "sign refuses a program its table does not know, before signing anything")
    r = run("verify", os.path.join(tmp, "nothing"))
    check(r.returncode == 1 and "is not a folder" in r.stderr, "verify refuses a path that is not an app")

print()
if problems:
    print("%d problem(s):" % len(problems))
    for p in problems:
        print("  " + p)
    sys.exit(1)
print("test_macsign.py: all checks passed")
