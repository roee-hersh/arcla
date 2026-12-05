#!/usr/bin/env python3
"""Checks of scripts/mar.py, which makes and signs update files (docs/updates.md).

  test_mar.py

Makes two throwaway RSA-4096 keys with openssl, signs a MAR file with the first, and checks that:
the file lists its channel, version and files; the first key's certificate accepts it; the second's
does not; changing one byte anywhere after the signature makes the first refuse it too; and mar.py
refuses to make a file without a key or with a file name that leaves the folder. Firefox's updater
itself accepting such a file is checked on a real build (docs/updates.md, "Tested").
"""
import os
import subprocess
import sys
import tempfile

MAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "mar.py")
problems = []


def check(ok, text):
    print(("ok      " if ok else "PROBLEM ") + text, flush=True)
    if not ok:
        problems.append(text)


def run(*args, env=None):
    return subprocess.run([sys.executable, MAR, *args], capture_output=True, text=True, env=env)


with tempfile.TemporaryDirectory() as tmp:
    for which in ("a", "b"):
        key = os.path.join(tmp, which + ".pem")
        subprocess.run(["openssl", "genpkey", "-quiet", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:4096",
                        "-out", key], check=True)
        subprocess.run(["openssl", "req", "-new", "-x509", "-key", key, "-subj", "/CN=test " + which, "-days", "1",
                        "-outform", "DER", "-out", os.path.join(tmp, which + ".der")], check=True)
    d = os.path.join(tmp, "app")
    os.makedirs(os.path.join(d, "sub"))
    with open(os.path.join(d, "a.txt"), "w") as f:
        f.write("hello\n")
    with open(os.path.join(d, "sub", "b.bin"), "wb") as f:
        f.write(os.urandom(5000))
    env = dict(os.environ, ARCLA_MAR_KEY=os.path.join(tmp, "a.pem"))
    r = run("-V", "161.0", "-H", "arcla-release", "-C", d, "-c", "out.mar", "a.txt", "sub/b.bin", env=env)
    check(r.returncode == 0, f"makes a signed file {r.stderr.strip()}")
    mar = os.path.join(d, "out.mar")

    r = run("list", mar)
    check("channel arcla-release, version 161.0, 1 signature(s)" in r.stdout and "sub/b.bin" in r.stdout
          and "a.txt" in r.stdout, f"lists channel, version and files: {r.stdout.strip()!r}")
    check(run("verify", "--cert", os.path.join(tmp, "a.der"), mar).returncode == 0, "its own key's certificate accepts it")
    check(run("verify", "--cert", os.path.join(tmp, "b.der"), mar).returncode != 0, "another key's certificate refuses it")

    raw = open(mar, "rb").read()
    sig_end = 20 + 8 + 512
    for at in (4, 9, sig_end + 3, len(raw) // 2, len(raw) - 2):
        changed = bytearray(raw)
        changed[at] ^= 0x01
        bad = os.path.join(tmp, "bad.mar")
        with open(bad, "wb") as f:
            f.write(changed)
        r = run("verify", "--cert", os.path.join(tmp, "a.der"), bad)
        check(r.returncode != 0, f"one changed byte at {at} is refused")

    # "same": the same files signed with another key are the same update; anything else is not.
    env_b = dict(os.environ, ARCLA_MAR_KEY=os.path.join(tmp, "b.pem"))
    r = run("-V", "161.0", "-H", "arcla-release", "-C", d, "-c", "other-key.mar", "a.txt", "sub/b.bin", env=env_b)
    other_key = os.path.join(d, "other-key.mar")
    check(r.returncode == 0 and run("same", mar, other_key).returncode == 0,
          f"the same files signed with another key are the same {r.stderr.strip()}")
    check(open(mar, "rb").read() != open(other_key, "rb").read(), "the two keys made the same signature")
    for what, args in (("a file left out", ["a.txt"]), ("another version", None), ("another order", ["sub/b.bin", "a.txt"])):
        if args is None:
            r = run("-V", "162.0", "-H", "arcla-release", "-C", d, "-c", "differs.mar", "a.txt", "sub/b.bin", env=env)
        else:
            r = run("-V", "161.0", "-H", "arcla-release", "-C", d, "-c", "differs.mar", *args, env=env)
        check(r.returncode == 0 and run("same", mar, os.path.join(d, "differs.mar")).returncode != 0,
              f"same: {what} is not the same update")
    with open(os.path.join(tmp, "flipped.mar"), "wb") as f:
        flipped = bytearray(raw)
        flipped[len(raw) // 2] ^= 0x01
        f.write(flipped)
    check(run("same", mar, os.path.join(tmp, "flipped.mar")).returncode != 0, "same: one changed byte is not the same update")

    no_key = {k: v for k, v in os.environ.items() if k != "ARCLA_MAR_KEY"}
    r = run("-V", "161.0", "-H", "arcla-release", "-C", d, "-c", "x.mar", "a.txt", env=no_key)
    check(r.returncode != 0 and not os.path.exists(os.path.join(d, "x.mar")), "refuses to make a file without a key")
    r = run("-V", "161.0", "-H", "arcla-release", "-C", d, "-c", "y.mar", "../app/a.txt", env=env)
    check(r.returncode != 0, "refuses a file name that leaves the folder")

if problems:
    print(f"\n{len(problems)} PROBLEM(S)")
    sys.exit(1)
print("\ntest_mar: all checks passed")
