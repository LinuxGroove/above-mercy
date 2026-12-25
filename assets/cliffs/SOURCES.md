# Photo-scanned cliffs and boulders

All models from [Poly Haven](https://polyhaven.com) under CC0 (public domain). Prepared by `tools/bake/cliffs_prepare.py` + `cliffs_finish.py`.
Metres, Z up, +Y is the way the visible face looks. Boulders: origin at the middle of the base. Cliffs: origin at the middle of the back (x/z bbox centre, y = back plane); the base sits at z = -size_z/2.
Npz arrays: p0,uv0,n0,f0 (biggest) then p1.., p2..; p float32 m, uv float32 v-up, n float32 unit per corner, f int32 triangles. Maps: `_col.jpg` sRGB albedo 2048, `_nor.jpg` tangent-space OpenGL (+Y) 2048, `_arm.jpg` 1024 (R AO, G roughness, B 128 = no height). One normal map serves all three versions (same UVs).

| id | link | author | license | real size x×y×z (m) | triangles (orig → v0 / v1 / v2) | normal map |
|---|---|---|---|---|---|---|
| namaqualand_cliff_02 | https://polyhaven.com/a/namaqualand_cliff_02 | Dario Barresi, Rico Cilliers | CC0 | 20.19 × 6.90 × 7.18 | 194,080 → 39,999 / 10,000 / 2,500 | baked from original + its map |
| namaqualand_cliff_01 | https://polyhaven.com/a/namaqualand_cliff_01 | Jenelle van Heerden, Rico Cilliers | CC0 | 8.50 × 4.38 × 4.96 | 94,369 → 40,000 / 10,000 / 2,500 | baked from original + its map |
| rock_face_01 | https://polyhaven.com/a/rock_face_01 | Dario Barresi | CC0 | 4.99 × 3.91 × 3.56 | 20,174 → 20,174 / 9,999 / 2,500 | original map (mesh not denser than target) |
| mountainside | https://polyhaven.com/a/mountainside | Dario Barresi, Rico Cilliers | CC0 | 10.33 × 5.48 × 10.52 | 153,472 → 40,000 / 9,999 / 2,499 | baked from original + its map |
| rock_face_02 | https://polyhaven.com/a/rock_face_02 | Dario Barresi, Rico Cilliers | CC0 | 2.95 × 1.92 × 2.47 | 29,566 → 29,564 / 10,000 / 2,500 | original map (mesh not denser than target) |
| boulder_01 | https://polyhaven.com/a/boulder_01 | Rico Cilliers | CC0 | 1.27 × 1.83 × 1.00 | 66,122 → 12,000 / 3,000 / 700 | baked from original + its map |
| namaqualand_boulder_02 | https://polyhaven.com/a/namaqualand_boulder_02 | Greg Zaal, Rico Cilliers | CC0 | 2.53 × 1.23 × 0.88 | 97,964 → 11,999 / 2,999 / 700 | baked from original + its map |
| namaqualand_boulder_03 | https://polyhaven.com/a/namaqualand_boulder_03 | Jenelle van Heerden, Dario Barresi | CC0 | 2.41 × 3.07 × 1.47 | 64,826 → 12,000 / 3,000 / 700 | baked from original + its map |
| namaqualand_boulder_04 | https://polyhaven.com/a/namaqualand_boulder_04 | Jenelle van Heerden | CC0 | 2.52 × 2.50 × 1.90 | 59,066 → 12,000 / 3,000 / 700 | baked from original + its map |
| namaqualand_boulder_06 | https://polyhaven.com/a/namaqualand_boulder_06 | Greg Zaal, Jenelle van Heerden | CC0 | 0.67 × 1.21 × 0.65 | 109,114 → 12,000 / 3,000 / 700 | baked from original + its map |

Notes: `rock_face_02` and `mountainside` carry some moss/lichen in the albedo; `rock_face_01` has a blue-green mineral band.
