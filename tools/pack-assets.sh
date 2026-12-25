#!/bin/sh
# Copies what the game reads while it plays into a folder: the bakes and only
# the photo scans load.rs names. Every build ships this instead of all of
# assets/, which also keeps scans nothing uses yet.
#
#   tools/pack-assets.sh OUT      # OUT/bake, OUT/scans, OUT/fonts/OFL.txt
set -eu
out=$1
cd "$(dirname "$0")/.."
case $out in /*) ;; *) out=$OLDPWD/$out ;; esac
rm -rf "$out"
mkdir -p "$out/scans" "$out/fonts"
cp -R assets/bake "$out/bake"
cp assets/fonts/OFL.txt "$out/fonts/"
cp assets/scans/SOURCES.md "$out/scans/"
used=$(sed -n 's/^const SCANS: .*= \[\(.*\)\];/\1/p' src/load.rs | tr -d '",')
[ -n "$used" ] || { echo "no scans named in src/load.rs" >&2; exit 1; }
for s in $used; do
	cp "assets/scans/${s}_col.jpg" "assets/scans/${s}_nor.jpg" "assets/scans/${s}_disp.png" "assets/scans/${s}_rough.jpg" "$out/scans/"
done
du -sh "$out"
