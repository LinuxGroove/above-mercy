# Car models for the next cars (CC BY 4.0, from Sketchfab)

Each is a GLB, tidied with Blender (no scripts; pictures cut to 1024 px at most and JPEG where they have no transparency; no animations) and compressed with `zstd -19` (`zstd -d x.glb.zst`). Nothing was changed in the models themselves except what's listed. All are CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/): credit the author wherever the car is shown.

| file | title | author | page | the author's words about where it came from | what was removed |
|---|---|---|---|---|---|
| cobra_dmitry04 | Shelby Cobra 427 | dmitry04 | https://sketchfab.com/3d-models/452789440b5e46c682cb827eaed538d2 | "I countinue modeling cars. Now I created one of my favorite cars - Cobra, and I want to continue making vintage cars." | nothing |
| mustang69_baldguy | Ford Mustang Mach 1 | BaldGuyMartin | https://sketchfab.com/3d-models/fd8d342bb5ad45a999c5908fa0311b58 | "A school task i had in the autumn 2019. Model created in Blender, textured in Substance Painter." | nothing |
| mustang69_aidan | Ford Mustang Mach 1 (free model) | Aidan6604 | https://sketchfab.com/3d-models/f16c3daf03e84b49b4075d51767226dd | "Ford Mustang Mach 1. Feel free to do whatever you want with the model..." | nothing |
| camaro69_pixeluvw | Camaro 1969 ss for cinematic purpose | pixeluvw | https://sketchfab.com/3d-models/7413caea6ecd4a719a19299c454a2bae | "Modeled in Blender and Textured in Substance painter" | the cobbles (`floor`), the drain (`Egout`) and the bollards (`piquet`) it was posed on |
| vette_c8_hyap | Chevrolet Corvette C8 Stingray | source5525 (Hyap) | https://sketchfab.com/3d-models/1f805cf2bf1544248c2cdebe16e6a913 | "3d model car Chevrolet Corvette C8 Stingray" (tags: baked, uvmap, low-poly, blender, gameready) | nothing; it has no interior |

## What I looked at for signs of a game or a sale

Object, material and picture names, the author's other uploads in the Objaverse metadata, and the descriptions. None says it came from a game or a store.

- **cobra_dmitry04**: object names are in Cyrillic (a Russian-language modeller's tool), the author's other uploads are an Opel Speedster and a Viper in the same manner. Wood wheel, wire wheels, roll bar and pipes are all separate parts.
- **mustang69_baldguy**: 224 named parts (`Back_Blink_Lights_cylinder_high` and so on), a school project; the author has only this one model.
- **mustang69_aidan**: parts are `Cube.012`, `Cylinder.004`, a text object: Blender-built by hand; no pictures at all. The author's other uploads are old cars and aircraft marked "free model". Re-uploads of it by other accounts exist and weren't used.
- **camaro69_pixeluvw**: a single upload by an artist, from 2016; the scene it was in is French (a drain and bollards).
- **vette_c8_hyap**: 53 parts named by what they are (`Front_bump_lattice_low`, `Rear_wondows_body_low` with its typo), four materials (`Body_Group`, `Glass_Group_2k`, `Other_Group_4k`, `Rim_Group`) and ten 1024 pictures: a low-poly model baked from a high one in Blender, as its tags say. Names are the author's own, not a game's. The author has 7 models; I couldn't read their other titles. No interior. Moderate trust.


`vette_c8_hari` was here and was dropped: a part named `turnlight_r` and a stray `Mat_supergt.209` material both read like a game mod.

## Shape reference only (`ref/`)

| file | title | author | page | license | what was done |
|---|---|---|---|---|---|
| ref/vette_c3scan | Race Corvette C3 Scan | Austin Beaulier (Austin.Beaulier) | https://sketchfab.com/3d-models/65581c8da79f4c249b22c91970e03c48 | CC BY 4.0 | A photogrammetry scan of a weathered 1970s race Corvette ("taken at Joshua Tree national park in California", openvolumetric.com). The ground slab it stands on is cut away (everything above local z = -0.045, which also trims the bottoms of the tyres); 146k triangles left in the author's three pieces. The picture is the author's 1024 px one, as it was, saved as JPEG (it was never bigger, so there is no 2048 version). Use it to check shapes and proportions, not as game art. |
