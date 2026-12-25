#!/bin/sh
# Works the canyon's light out again from the shapes in $1 (rock.pkl,
# scene.pkl and env.exr) and writes everything the game reads.
set -e
cd "$(dirname "$0")"
out=../../assets/bake/
python light.py "$1" "$out" "${2:-40}"
python write.py "$1" "$out"
python maps.py "$1" "$out"
