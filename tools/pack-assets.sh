#!/bin/sh
# Copies what the game reads while it plays into a folder: the bakes, the
# sounds and only the photo scans load.rs and cliffs.rs name. Every build ships this instead of all of
# assets/, which also keeps scans nothing uses yet.
#
#   tools/pack-assets.sh OUT      # OUT/bake, OUT/sound, OUT/scans, OUT/cliffs, OUT/fonts/OFL.txt
set -eu
out=$1
cd "$(dirname "$0")/.."
case $out in /*) ;; *) out=$OLDPWD/$out ;; esac
rm -rf "$out"
mkdir -p "$out/scans" "$out/cliffs" "$out/fonts"
cp -R assets/bake "$out/bake"
cp -R assets/sound "$out/sound"
cp assets/fonts/OFL.txt "$out/fonts/"
cp assets/scans/SOURCES.md "$out/scans/"
used=$(sed -n 's/^const SCANS: .*= \[\(.*\)\];/\1/p' src/load.rs | tr -d '",')
[ -n "$used" ] || { echo "no scans named in src/load.rs" >&2; exit 1; }
for s in $used; do
	cp "assets/scans/${s}_col.jpg" "assets/scans/${s}_nor.jpg" "assets/scans/${s}_disp.png" "assets/scans/${s}_rough.jpg" "$out/scans/"
done
cp assets/cliffs/SOURCES.md "$out/cliffs/"
used=$(sed -n '/^const ROCKS/,/^];/s/^    ("\(.*\)", .*/\1/p' src/cliffs.rs)
[ -n "$used" ] || { echo "no cliffs named in src/cliffs.rs" >&2; exit 1; }
for s in $used; do
	cp "assets/cliffs/${s}_col.jpg" "assets/cliffs/${s}_nor.jpg" "assets/cliffs/${s}_arm.jpg" "$out/cliffs/"
done
du -sh "$out"
