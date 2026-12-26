#!/bin/sh
# Works the canyon's light out again from the shapes in $1 (rock.pkl,
# scene.pkl and env.exr) and writes everything the game reads, then builds
# Mercy and lights that.
set -e
cd "$(dirname "$0")"
out=../../assets/bake/
python light.py "$1" "$out" "${2:-40}"
python write_rock.py "$1" "$out"
python cliffs_place.py "$1" ../../assets/cliffs
python cliffs_light.py "$1" "$out" "${2:-40}" ../../assets/cliffs
python cliffs_far.py "$out"
python concrete.py "$out"
python maps.py "$1" "$out"
python foam.py "$out"
python town.py "$1/town.pkl"
python trees.py "$1/trees.pkl" "$out"
python cars_more.py "$1"
python cars_made.py "$1"
python cars.py "$1" "$out"
python town_light.py "$1" "$out" "${2:-40}"
python riverbed.py "$out"
python rooms.py "$1" "$out"
python solid.py "$1" "$out" ../../assets/cliffs
# the people: $3 is the assets folder of the npm package ara3d-data, $4 a
# folder of CMU's motions as BVH files; without them, the ones in $out are kept
if [ -n "$4" ]; then python people.py "$3" "$4" "$out"; fi
# the rush out of town: what's in the street's way, the cars, then everyone
python street.py "$out" "$1"
python mayhem_cars.py "$1" "$out" "$1/mayhem_cars.npz"
python mayhem.py "$1" "$out" "$1/mayhem_cars.npz"
# the flood's front takes a long time, so only by hand (each says how):
# front_sim.py, then front_look.py
# the falling water's pictures come from Blender's own fluid simulation, which
# pip's bpy hasn't got: water_sim.py, then water_look.py (each says how)
