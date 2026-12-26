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
python solid.py "$1" "$out" ../../assets/cliffs
# the falling water's pictures come from Blender's own fluid simulation, which
# pip's bpy hasn't got: water_sim.py, then water_look.py (each says how)
