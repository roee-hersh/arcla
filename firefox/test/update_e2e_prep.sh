#!/usr/bin/env bash
# Files for update_e2e.py, made from a Windows build signed with throwaway keys (docs/updates.md,
# "Trying an update locally"). Runs where the build is (Linux or WSL).
#
#   update_e2e_prep.sh KEY-DIR OUT-DIR [PORT]
#
# KEY-DIR holds the keys `make-mar-key.sh KEY-DIR CERT-DIR` made, and the build was made with
# ARCLA_UPDATE_CERTS=CERT-DIR. OUT-DIR gets:
#   pristine.zip   the build, as installed before the update
#   feeds/CASE/    update-win64.xml and a .mar, served by update_e2e.py at http://127.0.0.1:PORT/CASE/
#     good         the build with a higher BuildID and an extra file, signed with the primary key
#     secondary    the same, signed with the secondary key
#     badkey       the same, signed with a key the build does not know
#     channel      signed right, for Firefox's channel instead of Arcla's
#     downgrade    signed right, for an older Firefox
. "$(dirname "$0")/../scripts/env.sh"
KEYS="${1:?key folder}"
OUT="${2:?output folder}"
PORT="${3:-8765}"
zip="$(ls "$ARCLA_WORK"/obj-windows-cross/dist/arcla-*.win64.zip)"
for k in primary secondary; do [ -f "$KEYS/mar-$k.pem" ] || { echo "no $KEYS/mar-$k.pem" >&2; exit 1; }; done

rm -rf "$OUT"; mkdir -p "$OUT/feeds"
cp "$zip" "$OUT/pristine.zip"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT

# The "new" build: one BuildID later, with a file the old one does not have.
unzip -q "$zip" -d "$t/new"
old_id="$(sed -n 's/^BuildID=//p' "$t/new/arcla/application.ini" | tr -d '\r' | head -1)"
new_id=$((old_id + 1))
sed -i "s/^BuildID=$old_id/BuildID=$new_id/" "$t/new/arcla/application.ini" "$t/new/arcla/platform.ini"
echo "made by update_e2e_prep.sh, build $new_id" > "$t/new/arcla/arcla-update-test.txt"
(cd "$t/new" && zip -qr "$t/new.zip" arcla)
printf 'old=%s\nnew=%s\n' "$old_id" "$new_id" > "$OUT/ids.txt"

# A copy of the layer one Arcla version on, so the feed offers a new version.
IFS=. read -r major minor patch <<< "$(tr -d '[:space:]' < "$LAYER/VERSION")"
next="$major.$minor.$((patch + 1))"
cp -a "$LAYER" "$t/layer"; echo "$next" > "$t/layer/VERSION"
signed() { # case key
  ARCLA_UPDATE_BASE="http://127.0.0.1:$PORT/$1" ARCLA_MAR_KEY="$2" \
    bash "$t/layer/scripts/make-update.sh" win64 "$t/new.zip" "arcla-$next" "$OUT/feeds/$1" >/dev/null
}
signed good "$KEYS/mar-primary.pem"
signed secondary "$KEYS/mar-secondary.pem"
openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out "$t/stranger.pem"
signed badkey "$t/stranger.pem"

# Right key, wrong channel or version: Firefox's packaging script directly, with the good feed's text.
raw() { # case channel firefox-version
  mkdir -p "$OUT/feeds/$1"; rm -rf "$t/app"; unzip -q "$t/new.zip" -d "$t/app"
  (cd "$t" && MAR="python3 $LAYER/scripts/mar.py" ARCLA_MAR_KEY="$KEYS/mar-primary.pem" MOZ_PRODUCT_VERSION="$3" \
    MAR_CHANNEL_ID="$2" bash "$SRC/tools/update-packaging/make_full_update.sh" -q "$OUT/feeds/$1/u.mar" "$t/app/arcla" arcla >/dev/null)
  size="$(stat -c %s "$OUT/feeds/$1/u.mar")"; hash="$(sha512sum "$OUT/feeds/$1/u.mar" | cut -d' ' -f1)"
  sed -e "s|URL=\"[^\"]*\"|URL=\"http://127.0.0.1:$PORT/$1/u.mar\"|" -e "s|hashValue=\"[^\"]*\"|hashValue=\"$hash\"|" \
    -e "s|size=\"[^\"]*\"|size=\"$size\"|" "$OUT/feeds/good/update-win64.xml" > "$OUT/feeds/$1/update-win64.xml"
}
raw channel firefox-mozilla-release "$FIREFOX_VERSION"
raw downgrade arcla-release "$((${FIREFOX_VERSION%%.*} - 1)).0"

for d in "$OUT"/feeds/*/; do
  printf '%-10s %s\n' "$(basename "$d")" "$(python3 "$LAYER/scripts/mar.py" list "$d"/*.mar | head -1)"
done
echo "BuildID $old_id -> $new_id, Arcla $next; now run update_e2e.py on Windows"
