#!/usr/bin/env python3
"""Checks scripts/release-files.sh: the names of a release's files, and the check the release
workflow runs on them before it makes the draft release.

  test_release_files.py

Needs bash and sha256sum, and file names that tell upper from lower case (Linux). Nothing is built: the files are made up.
"""
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
LAYER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(LAYER, "scripts", "release-files.sh")
problems = []


def check(ok, text):
    if not ok:
        print("   PROBLEM:", text, flush=True)
        problems.append(text)
    return ok


def run(*args, version="7.8.9", cwd=None):
    with tempfile.TemporaryDirectory() as t:
        version_file = os.path.join(t, "VERSION")
        with open(version_file, "w", encoding="utf-8") as f:
            f.write(version + "\n")
        env = dict(os.environ, ARCLA_VERSION_FILE=version_file)
        return subprocess.run(["bash", SCRIPT, *args], env=env, cwd=cwd, capture_output=True, text=True, check=False)


def write(path, text="x"):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


NAMES = [
    "Arcla-7.8.9-windows-setup.exe",
    "Arcla-7.8.9-windows.zip",
    "Arcla-7.8.9-mac.dmg",
    "arcla-7.8.9-win64.complete.mar",
    "arcla-7.8.9-mac.complete.mar",
    "update-win64.xml",
    "update-mac.xml",
    "SHA256SUMS.txt",
]


def release(folder):
    """A complete made-up release in folder, the way the workflow's publish job makes one."""
    for name in NAMES[:-1]:
        write(os.path.join(folder, name), "contents of " + name)
    sums = subprocess.run(["bash", "-c", "sha256sum -- * > SHA256SUMS.txt"], cwd=folder, capture_output=True, text=True, check=False)
    assert sums.returncode == 0, sums.stderr


def main():
    print("1. The names carry Arcla's version, and never Firefox's", flush=True)
    r = run("names")
    check(r.returncode == 0 and r.stdout.split() == NAMES, f"names: {r.stdout!r} {r.stderr!r}")
    with open(os.path.join(LAYER, "VERSION"), encoding="utf-8") as f:
        real = f.read().strip()
    with open(os.path.join(LAYER, "upstream.conf"), encoding="utf-8") as f:
        firefox = [line.split("=", 1)[1].strip() for line in f if line.startswith("FIREFOX_VERSION=")][0]
    r = subprocess.run(["bash", SCRIPT, "names"], capture_output=True, text=True, check=False)
    check(r.returncode == 0 and f"Arcla-{real}-windows-setup.exe" in r.stdout.split(), f"names for firefox/VERSION: {r.stdout!r}")
    check(firefox not in r.stdout, f"a release file is named after Firefox {firefox}: {r.stdout!r}")
    for bad in ("1.2", "v1.2.3", "1.2.3-beta", ""):
        r = run("names", version=bad)
        check(r.returncode != 0 and "not x.y.z" in r.stderr, f"version {bad!r} was accepted: {r.stdout!r}")

    print("2. collect: Firefox's package names become the release names", flush=True)
    with tempfile.TemporaryDirectory() as t:
        dist, out = os.path.join(t, "dist"), os.path.join(t, "out")
        os.mkdir(dist)
        write(os.path.join(dist, "arcla-161.0.en-US.win64.zip"), "zip")
        write(os.path.join(dist, "arcla-161.0.en-US.win64.installer.exe"), "setup")
        write(os.path.join(dist, "arcla-161.0.en-US.win64.xpt_artifacts.zip"), "not for release")
        write(os.path.join(dist, "arcla-161.0.en-US.mac.dmg"), "dmg")
        r = run("collect", "windows", dist, out)
        check(r.returncode == 0 and sorted(os.listdir(out)) == ["Arcla-7.8.9-windows-setup.exe", "Arcla-7.8.9-windows.zip"],
              f"collect windows: {r.stderr!r} {os.listdir(out) if os.path.isdir(out) else None}")
        with open(os.path.join(out, "Arcla-7.8.9-windows-setup.exe"), encoding="utf-8") as f:
            check(f.read() == "setup", "the installer is not the installer")
        with open(os.path.join(out, "Arcla-7.8.9-windows.zip"), encoding="utf-8") as f:
            check(f.read() == "zip", "the .zip is not the app's .zip")
        out_mac = os.path.join(t, "out-mac")
        r = run("collect", "mac", dist, out_mac)
        check(r.returncode == 0 and os.listdir(out_mac) == ["Arcla-7.8.9-mac.dmg"], f"collect mac: {r.stderr!r}")
        # Two builds in one folder, or none: refuse to guess.
        write(os.path.join(dist, "arcla-162.0.en-US.mac.dmg"), "another")
        r = run("collect", "mac", dist, os.path.join(t, "out2"))
        check(r.returncode != 0 and "found 2" in r.stderr, f"two .dmg files were accepted: {r.stderr!r}")
        os.remove(os.path.join(dist, "arcla-161.0.en-US.win64.installer.exe"))
        r = run("collect", "windows", dist, os.path.join(t, "out3"))
        check(r.returncode != 0 and "found 0" in r.stderr, f"a missing installer was accepted: {r.stderr!r}")
        r = run("collect", "linux", dist, os.path.join(t, "out4"))
        check(r.returncode != 0, "collect linux was accepted")

    print("3. check: exactly this release's files, with their checksums", flush=True)
    with tempfile.TemporaryDirectory() as t:
        release(t)
        r = run("check", t)
        check(r.returncode == 0 and "8 files of Arcla 7.8.9" in r.stdout, f"a good release was refused: {r.stderr!r}")
        with open(os.path.join(t, "SHA256SUMS.txt"), encoding="utf-8") as f:
            sums = f.read()
        check(all(name in sums for name in NAMES[:-1]) and "SHA256SUMS.txt" not in sums, f"SHA256SUMS.txt: {sums!r}")

    def refused(what, change, expect):
        with tempfile.TemporaryDirectory() as t:
            release(t)
            change(t)
            r = run("check", t)
            check(r.returncode != 0 and expect in r.stderr, f"{what} was accepted: {r.stdout!r} {r.stderr!r}")

    refused("a missing .dmg", lambda t: os.remove(os.path.join(t, NAMES[2])), "missing: Arcla-7.8.9-mac.dmg")
    refused("a file under Firefox's name", lambda t: write(os.path.join(t, "arcla-161.0.en-US.mac.dmg")),
            "not a file of release 7.8.9: arcla-161.0.en-US.mac.dmg")
    refused("another version's file", lambda t: os.rename(os.path.join(t, NAMES[1]), os.path.join(t, "Arcla-7.8.8-windows.zip")),
            "missing: Arcla-7.8.9-windows.zip")
    refused("a lower-case name", lambda t: os.rename(os.path.join(t, NAMES[0]), os.path.join(t, NAMES[0].lower())),
            "missing: Arcla-7.8.9-windows-setup.exe")
    refused("a missing Mac update", lambda t: os.remove(os.path.join(t, NAMES[4])), "missing: arcla-7.8.9-mac.complete.mar")
    refused("an empty file", lambda t: write(os.path.join(t, NAMES[5]), ""), "empty: update-win64.xml")
    refused("a file changed after the checksums", lambda t: write(os.path.join(t, NAMES[0]), "changed"),
            "does not have the checksum of Arcla-7.8.9-windows-setup.exe")
    refused("no SHA256SUMS.txt", lambda t: os.remove(os.path.join(t, "SHA256SUMS.txt")), "missing: SHA256SUMS.txt")

    def old_names_in_sums(t):
        path = os.path.join(t, "SHA256SUMS.txt")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        write(path, text.replace("Arcla-7.8.9-mac.dmg", "arcla-161.0.en-US.mac.dmg"))
    refused("SHA256SUMS.txt with an old name", old_names_in_sums, "does not have the checksum of Arcla-7.8.9-mac.dmg")

    def extra_line(t):
        with open(os.path.join(t, "SHA256SUMS.txt"), "a", encoding="utf-8", newline="\n") as f:
            f.write("0" * 64 + "  something-else.zip\n")
    refused("SHA256SUMS.txt with a line too many", extra_line, "has 8 lines, not 7")

    if problems:
        print(f"\n{len(problems)} PROBLEM(S)")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nrelease files: all checks passed")


if __name__ == "__main__":
    main()
