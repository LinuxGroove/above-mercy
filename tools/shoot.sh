#!/bin/sh
# Draws one picture with no window: tools/shoot.sh out.png [options...]
# On a machine with no graphics card, set VK_ICD_FILENAMES to lavapipe's.
out=$1
shift
ABOVE_MERCY_SHADERS=src/shaders RUST_LOG=${RUST_LOG:-warn,above_mercy=info} exec "${BIN:-target/debug/above-mercy}" "--shot=$out" "$@"
