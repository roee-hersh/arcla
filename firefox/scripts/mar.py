#!/usr/bin/env python3
"""Make, sign and check MAR files, the update files Firefox's updater installs.

Standard library and the openssl command only. The format is Mozilla's
(https://wiki.mozilla.org/Software_Update:MAR): header, signature block, product
information (channel and version), the files, then an index. The signature is
RSA PKCS#1 v1.5 over SHA-384 (algorithm 2) of the whole file without the
signature bytes themselves, which is what the updater checks against the
certificates built into it.

  mar.py -V VERSION -H CHANNEL [-C DIR] -c OUT.mar FILE...   (what make_full_update.sh runs)
      signs with the private key in $ARCLA_MAR_KEY; refuses to run without one
  mar.py verify --cert CERT.der FILE.mar   check the signature, print channel and version
  mar.py list FILE.mar                     print channel, version and the files
  mar.py same A.mar B.mar                  fail unless both hold the same channel, version and
                                           files, byte for byte (their signatures may differ)
"""
import argparse
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

MAGIC = b"MAR1"
SIG_ALGORITHM = 2  # RSA-PKCS1-SHA384
SIG_SIZE = 512  # RSA-4096
PRODUCT_INFO_ID = 1


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, capture_output=True, check=True).stdout


def signed_digest(head, sig_meta, rest):
    """SHA-384 of what the signature covers: everything but the signature bytes."""
    h = hashlib.sha384()
    h.update(head)
    h.update(sig_meta)
    h.update(rest)
    return h.digest()


def create(out, channel, version, base, names, key):
    for s in (channel, version):
        if not s or "\0" in s or not s.isascii():
            sys.exit("mar.py: channel and version must be plain text")
    entries = []
    data = bytearray()
    info = channel.encode() + b"\0" + version.encode() + b"\0"
    extras = struct.pack(">I", 1) + struct.pack(">II", 8 + len(info), PRODUCT_INFO_ID) + info
    data_start = 8 + 12 + (8 + SIG_SIZE) + len(extras)
    for name in names:
        if name.startswith("/") or ".." in name.split("/") or "\0" in name:
            sys.exit(f"mar.py: bad file name {name!r}")
        path = os.path.join(base, name)
        with open(path, "rb") as f:
            content = f.read()
        entries.append((data_start + len(data), len(content), os.stat(path).st_mode & 0o777, name))
        data += content
    index = b"".join(struct.pack(">III", o, s, m) + n.encode() + b"\0" for o, s, m, n in entries)
    index = struct.pack(">I", len(index)) + index
    index_offset = data_start + len(data)
    filesize = index_offset + len(index)
    if filesize >= 2**32:
        sys.exit("mar.py: too big for a MAR file")

    head = MAGIC + struct.pack(">I", index_offset)
    sig_meta = struct.pack(">QI", filesize, 1) + struct.pack(">II", SIG_ALGORITHM, SIG_SIZE)
    rest = extras + bytes(data) + index
    digest = signed_digest(head, sig_meta, rest)
    signature = openssl("pkeyutl", "-sign", "-inkey", key, "-pkeyopt", "digest:sha384", data=digest)
    if len(signature) != SIG_SIZE:
        sys.exit(f"mar.py: the key made a {len(signature)}-byte signature; it must be RSA-4096")
    with open(out, "wb") as f:
        f.write(head + sig_meta + signature + rest)


def parse(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:4] != MAGIC:
        raise ValueError("not a MAR file")
    (index_offset,) = struct.unpack_from(">I", raw, 4)
    filesize, count = struct.unpack_from(">QI", raw, 8)
    if filesize != len(raw):
        raise ValueError("the size in the file is wrong")
    pos = 20
    sigs = []
    for _ in range(count):
        alg, size = struct.unpack_from(">II", raw, pos)
        sigs.append((alg, size, raw[pos + 8 : pos + 8 + size]))
        pos += 8 + size
    sig_end = pos
    (n_extras,) = struct.unpack_from(">I", raw, pos)
    pos += 4
    channel = version = None
    for _ in range(n_extras):
        size, block = struct.unpack_from(">II", raw, pos)
        if block == PRODUCT_INFO_ID:
            channel, version = raw[pos + 8 : pos + size].split(b"\0")[:2]
            channel, version = channel.decode(), version.decode()
        pos += size
    (index_size,) = struct.unpack_from(">I", raw, index_offset)
    files = []
    p = index_offset + 4
    while p < index_offset + 4 + index_size:
        o, s, m = struct.unpack_from(">III", raw, p)
        end = raw.index(b"\0", p + 12)
        files.append((raw[p + 12 : end].decode(), s, m))
        p = end + 1
    return raw, sigs, sig_end, channel, version, files


def verify(path, cert):
    raw, sigs, sig_end, channel, version, _ = parse(path)
    good = [s for s in sigs if s[0] == SIG_ALGORITHM]
    if not good:
        return False, channel, version
    meta = struct.pack(">QI", len(raw), len(sigs)) + b"".join(struct.pack(">II", a, s) for a, s, _ in sigs)
    digest = signed_digest(raw[:8], meta, raw[sig_end:])
    with tempfile.TemporaryDirectory() as tmp:
        pub = os.path.join(tmp, "pub.pem")
        with open(pub, "wb") as f:
            f.write(openssl("x509", "-inform", "DER", "-in", cert, "-pubkey", "-noout"))
        for _, _, signature in good:
            sig, dig = os.path.join(tmp, "sig"), os.path.join(tmp, "dig")
            with open(sig, "wb") as f:
                f.write(signature)
            with open(dig, "wb") as f:
                f.write(digest)
            r = subprocess.run(
                ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", pub, "-pkeyopt", "digest:sha384",
                 "-sigfile", sig, "-in", dig],
                capture_output=True,
            )
            if r.returncode == 0:
                return True, channel, version
    return False, channel, version


def same(a, b):
    """Whether two MAR files differ in nothing but their signatures."""
    pa, pb = parse(a), parse(b)
    raw_a, sigs_a, end_a = pa[:3]
    raw_b, sigs_b, end_b = pb[:3]
    shape = lambda sigs: [(alg, size) for alg, size, _ in sigs]  # noqa: E731
    return raw_a[:8] == raw_b[:8] and shape(sigs_a) == shape(sigs_b) and raw_a[end_a:] == raw_b[end_b:]


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "same":
        p = argparse.ArgumentParser(prog="mar.py same")
        p.add_argument("a")
        p.add_argument("b")
        a = p.parse_args(sys.argv[2:])
        if not same(a.a, a.b):
            sys.exit(f"{a.a} and {a.b} do not hold the same files")
        print(f"{a.a} and {a.b} hold the same files; only their signatures may differ")
        return
    if len(sys.argv) > 1 and sys.argv[1] in ("verify", "list"):
        p = argparse.ArgumentParser(prog="mar.py " + sys.argv[1])
        if sys.argv[1] == "verify":
            p.add_argument("--cert", required=True)
        p.add_argument("mar")
        a = p.parse_args(sys.argv[2:])
        if sys.argv[1] == "verify":
            ok, channel, version = verify(a.mar, a.cert)
            print(f"{'good' if ok else 'BAD'} signature; channel {channel}, version {version}")
            sys.exit(0 if ok else 1)
        _, sigs, _, channel, version, files = parse(a.mar)
        print(f"channel {channel}, version {version}, {len(sigs)} signature(s)")
        for name, size, mode in files:
            print(f"{mode:04o} {size:>10} {name}")
        return

    p = argparse.ArgumentParser(description="Make a signed MAR file")
    p.add_argument("-V", dest="version", required=True)
    p.add_argument("-H", dest="channel", required=True)
    p.add_argument("-C", dest="base", default=".")
    p.add_argument("-c", dest="out", required=True)
    p.add_argument("files", nargs="+")
    a = p.parse_args()
    key = os.environ.get("ARCLA_MAR_KEY")
    if not key or not os.path.isfile(key):
        sys.exit("mar.py: set ARCLA_MAR_KEY to the private key file that signs updates")
    create(os.path.join(a.base, a.out), a.channel, a.version, a.base, a.files, key)


if __name__ == "__main__":
    main()
