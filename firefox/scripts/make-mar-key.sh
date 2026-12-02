#!/usr/bin/env bash
# make-mar-key.sh [key-dir] [cert-dir]: make the two RSA-4096 keys that sign Arcla's update files.
#
# The private keys go to key-dir (default ~/.arcla-keys), readable only by you. Never commit them.
# The certificates, which are public and are built into the updater, go to cert-dir (default
# firefox/update/certs, where apply.sh looks). Release updates are signed with the primary key;
# the secondary one is the spare that lets a later build move to a new key if the first is lost
# or leaks. Keep both somewhere safe outside this computer too. docs/updates.md has the rest.
set -euo pipefail
LAYER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
keys="${1:-$HOME/.arcla-keys}"
certs="${2:-$LAYER/update/certs}"

for which in primary secondary; do
  if [ -e "$keys/mar-$which.pem" ] || [ -e "$certs/$which.der" ]; then
    echo "$keys/mar-$which.pem or $certs/$which.der already exists; not replacing a key" >&2
    exit 1
  fi
done

mkdir -p "$certs"
(umask 077 && mkdir -p "$keys")
for which in primary secondary; do
  (umask 077 && openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out "$keys/mar-$which.pem")
  openssl req -new -x509 -key "$keys/mar-$which.pem" -subj "/CN=Arcla update signing ($which)" \
    -days 36500 -sha384 -outform DER -out "$certs/$which.der"
done

echo "Private keys: $keys/mar-primary.pem, $keys/mar-secondary.pem (keep them secret and backed up)"
echo "Certificates: $certs/primary.der, $certs/secondary.der (commit these)"
