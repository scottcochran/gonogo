#!/usr/bin/env bash
#
# map-assets.sh: copy the map's fonts and icons into public/map/, from the
# Protomaps assets repository at a pinned commit (ADR 0036).
#
# The app asks no third party for anything: the Content-Security-Policy
# allows only this origin, and the map must work with no connection. So the
# glyphs and sprites the light and dark styles use are kept here and built
# into the app. Only the Latin glyph ranges are kept, which cover the names
# of places in the coverage area; a name with other letters draws them as
# gaps, and its text beside the map is whole.
#
# The fonts are Noto Sans, under the SIL Open Font License (fonts/OFL.txt).
# The icons are derived from tangrams/icons, under the MIT licence. Run this
# only to move the pin; the files it writes are committed.
#
# Usage: web/scripts/map-assets.sh

set -euo pipefail

COMMIT=028c18f713baecad011301ff7a69acc39bcc2ae7
BASE="https://raw.githubusercontent.com/protomaps/basemaps-assets/$COMMIT"
OUT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/public/map"
FONTS=("Noto Sans Regular" "Noto Sans Medium" "Noto Sans Italic")
# Basic Latin and Latin-1, Latin Extended A and B, IPA and spacing marks,
# combining marks, Latin Extended Additional, and punctuation.
RANGES=(0-255 256-511 512-767 768-1023 7680-7935 8192-8447)
SPRITES=(light light@2x dark dark@2x)

rm -rf "$OUT"
mkdir -p "$OUT/sprites"
for font in "${FONTS[@]}"; do
  mkdir -p "$OUT/fonts/$font"
  for range in "${RANGES[@]}"; do
    curl -fsSL --retry 3 -o "$OUT/fonts/$font/$range.pbf" "$BASE/fonts/${font// /%20}/$range.pbf"
  done
done
curl -fsSL --retry 3 -o "$OUT/fonts/OFL.txt" "$BASE/fonts/OFL.txt"
for sprite in "${SPRITES[@]}"; do
  curl -fsSL --retry 3 -o "$OUT/sprites/$sprite.json" "$BASE/sprites/v4/$sprite.json"
  curl -fsSL --retry 3 -o "$OUT/sprites/$sprite.png" "$BASE/sprites/v4/$sprite.png"
done
cat >"$OUT/README.md" <<NOTE
# Map fonts and icons

Copied by \`web/scripts/map-assets.sh\` from [protomaps/basemaps-assets](https://github.com/protomaps/basemaps-assets) at commit \`$COMMIT\`. Do not edit; run the script to move the pin.

| Folder | Holds | Licence |
| --- | --- | --- |
| \`fonts/\` | Noto Sans Regular, Medium and Italic, as MapLibre glyph ranges: the Latin ranges only | SIL Open Font License 1.1 ([OFL.txt](fonts/OFL.txt)) |
| \`sprites/\` | The light and dark icon sheets of the Protomaps styles, at one and two pixels per point | MIT, derived from [tangrams/icons](https://github.com/tangrams/icons) |
NOTE
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 shasum -a 256 >SHA256SUMS)
echo "wrote $(find "$OUT" -type f | wc -l | tr -d ' ') files, $(du -sh "$OUT" | cut -f1)"
