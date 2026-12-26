# Above Mercy

Hold a cracking arch dam together from a jetpack for as long as you can, in Rust on Bevy 0.20. The concept is idea 57 in [game-ideas](https://github.com/LinuxGroove/game-ideas/blob/main/ideas/57-above-mercy.md). Like Potluck it is **not Godot** and doesn't use the shared add-on. The bar is Ken's: motion picture quality, in real time.

## Commands

```sh
cargo run --release                                    # fly it (pad, or mouse and keyboard)
cargo test                                             # the dam's rules, with nothing drawn
cargo run --release -- --sim=8                         # how long the dam lasts with nobody helping, by seed
target/release/above-mercy --shot=a.png --size=2560x1440 --ahead=170 --spray=1200 --after=40   # a picture, no window; --view=ex,ey,ez,tx,ty,tz,lens (z up), --hud
target/release/above-mercy --shot=a.png --size=2560x1440 --ahead=190 --bench=600               # frame times, and each pass on the graphics card
target/release/above-mercy --film=folder --seconds=30 --from=0 --ahead=150 --hud               # a stand-in pilot flies a take, saved frame by frame (30 a second, or 60 with --rate=60) with its sound.wav
VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json tools/shoot.sh a.png --size=960x540 --scans=512 --after=10   # with no graphics card (about 1 s a frame)
cargo run -- --touch --size=1280x720                   # the phone's sticks and buttons, a mouse being one finger
tools/android.sh [arm64-v8a|x86_64]                    # the Android APK (needs the SDK and NDK; android/README.md)
target/release/above-mercy --listen=a.wav --seconds=78 --ahead=300 --scene=flying:0 [--told]   # what a take sounds like, with nothing drawn (seconds to make); --told writes down each sound as it plays
python tools/sound/make.py CLIPS [names]               # makes assets/sound/ again from the recordings (its header says where they come from)
tools/bake/all.sh WORK 40                              # bakes the light, meshes and maps again (Python, embree, bpy)
```

`ABOVE_MERCY_SHADERS=src/shaders` reads most shaders from disk and reloads them as they change. `--ahead=seconds` starts with the dam as it would be by then.

## Layout

| Path | What |
|---|---|
| `src/lib.rs`, `src/main.rs` | The game as a library (`run()`, the command line, the app), and the program that calls it; Android loads the library its own way (`crates/android`) |
| `src/cracks.rs` | `Wall`: the dam's troubles with no nodes and nothing drawn. Cracks find their way through `bake/dam_give.png`, open, fork and leak; grout stops them; the damage and wet maps the shaders read |
| `src/pilot.rs` | `Pilot` (flying, the lance, the camera), `Sticks` (what the player asks for, from any device), the suit, flames and grout jet |
| `src/pack.rs`, `tools/bake/pilot.py` | What the jetpack's sixteen parts are doing (nozzles, turbines, outer engines, air brakes, fins, side jets, starting up, the afterburners that light after a second of full stick), with nothing drawn, and the bake that splits them. `--view=... --flying=right,up,ahead,speed,turning,boost,seconds-on` poses it close by for a picture |
| `src/solid.rs`, `tools/bake/solid.py` | What the pilot and the camera can't go through: the dam as sums, everything else as a baked field of distances (`bake/solid.z`; bake it again after moving anything built) |
| `src/story.rs` | Round a flight: a morning on Main Street, the opening over Mercy, following the water into town once the dam goes, who got out (`toll`, from how long the dam held), and another go (`--scene=morning\|opening\|street\|run\|shops\|end:seconds` with `--hud`; the end is 150 s after the break) |
| `src/hints.rs` | How to fly, on the screen until each control has been used, and the list on the pause page |
| `src/breach.rs`, `src/shaders/flood.wesl` | The dam giving way (`--broken=seconds`), and where the flood's front is; the water, town, trees, spray and mist all ask `flood.wesl` |
| `src/town.rs`, `tools/bake/town*.py`, `awnings.py`, `trees.py` | Mercy: built and lit by the bake, drawn by `town.wesl` and `tree.wesl`; `awnings.py` closes the shop awnings' open ends |
| `src/cars.rs`, `src/shaders/car.wesl`, `tools/bake/cars.py` | The cars parked in Mercy (thirteen everyday ones by Daniel Zhabotinsky; all CC BY 4.0 and credited on the pause page, or ours): three sizes by distance, panes you see through, and a baked shadow each throws on itself |
| `tools/bake/cars_more.py`, `cars_made.py` | The six cars worth stopping for. `cars_more.py` readies downloaded ones (Cobra, 1969 Mustang with its nose made a 1969's, Camaro, new Corvette; sources in `cars_src/`); `cars_made.py` makes the 1969 Corvette and the new Mustang from measurements: a body is one smooth sum over space, with openings cut and lines drawn exactly. `SHOW` in `town_light.py` says where each is parked and in what paint |
| `tools/bake/water_sim.py`, `water_look.py`, `foam.py` | The falling water's pictures, from Blender's fluid simulation (needs a full Blender, not pip's bpy), and the flood's foam |
| `src/shaders/street.wesl` | What the street looks like from its middle, for windows, puddles and car paint, and the shade and reflections of parked cars |
| `src/people.rs`, `src/shaders/people.wesl`, `bones.wesl`, `tools/bake/people.py` | The people: fourteen looks from MakeHuman, dressed and given hair and dyes by dice, moved by CMU's motion capture on 22 bones; three sizes by distance |
| `src/mayhem.rs`, `tools/bake/street.py`, `mayhem_cars.py`, `mayhem.py` | The rush out of town, played back from `bake/mayhem.z`: cars crashing (worked out by MuJoCo), everyone running round them, and what flies off. Only the people running need `mayhem.py` again when the clips in `people.bin` change |
| `src/shaders/torrent.wesl`, `flung.wesl`, `tools/bake/front_*.py` | The flood's front down Main Street: a real water simulation kept as a sheet that repeats, and the spray, mist and wreckage off it |
| `src/shaders/after.wesl`, `after()` and `shade()` in `src/town.rs` | The valley from above once the flood has settled, made as the game loads: what still stands (the same dice as `stood` in `flood.wesl`), its shade, and where the water is thrown white round it. `town.wesl` and `river.wesl` ask it once the dam has been gone a minute, since the baked shadows still hold the buildings that went |
| `src/shaders/river.wesl`, `taken.wesl`, `tools/bake/riverbed.py` | The river by the town, which becomes the brown water over it at the end, and what floats in that. Run `riverbed.py` after every `maps.py` or `town_light.py` |
| `tools/bake/rooms.py` | The rooms behind Main Street's windows: a picture and depths of each, looked into by `town.wesl` |
| `tools/bake/tree_parts.py`, `trees_src/` | A scanned tree (Poly Haven) taken apart into wood and sprays of leaves, for `trees.py` |
| `src/film.rs` | The stand-in pilot, flying through `Sticks` as a player does |
| `src/look.rs`, `src/load.rs` | The canyon, `Env` (the sun and the pilot, for every shader), loading bakes and scans |
| `src/surfaces.rs`, `tools/bake/concrete.py` | The dam's face (its poured panels, and broken concrete inside the cracks, are made by `concrete.py`), the lake and the river |
| `src/cliffs.rs`, `src/shaders/cliff.wesl`, `tools/bake/cliffs_*.py` | Photo-scanned rock over the canyon's walls: `cliffs_scan.py` gives each scan sides, `cliffs_place.py` sets them, `cliffs_light.py` lights them (and the made rock round them) into `bake/cliffs.z`; three sizes by distance, and three more from `cliffs_far.py` (`bake/cliffs_far.z`, made again after `cliffs.z`) |
| `src/water.rs` | Leaks as jets: the mist worked out in a grid each frame, and up to 1.5 million spray quads placed by the vertex shader |
| `src/air.rs`, `src/smooth.rs` | Haze and light shafts, the film grade, and gathering frames into smooth edges |
| `src/mixer.rs` | The mixing desk, with nothing of the game in it: loops and single sounds, each with a level for each ear, dullness, a delay and an echo, and one mix out. The speakers and a film's `sound.wav` get the same one |
| `src/sound.rs`, `tools/sound/`, `assets/sound/` | What is heard: each frame it works out every sound from the game's state and from where the camera is (near is louder and brighter, far comes later, as sound does). `make.py` makes the eighty clips from 105 Freesound recordings; everyone whose license asks is named on the pause page, which a test checks |
| `src/hud.rs` | The clock, people out, dam strength, grout |
| `src/pause.rs` | Pausing and its menu (Keep flying, Sound, Start over, Quit), F11, and holding the mouse. A line is chosen in `Last`, so the press that chose it does nothing in the game |
| `src/touch.rs`, `touch/glass.rs` | Playing by touch, as in Potluck: two sticks with glass buttons round them, into `Sticks` |
| `android/`, `crates/android/` | The app round the game on Android, and the library it loads |
| `snap/`, `.github/workflows/`, `tools/version.sh`, `tools/pack-assets.sh` | Builds: the version from git, and the assets every build ships (only the scans `load.rs` and `cliffs.rs` name) |
| `src/shaders/` | WESL; `common.wesl` goes in front of each, `flow.wesl` is shared by the mist and the spray |
| `assets/bake/` | Made by `tools/bake/`; `assets/scans/` and `assets/cliffs/` are Poly Haven scans (CC0, `SOURCES.md`) |

## How it looks the way it does

- **The sun never moves**, so all light on rock and concrete is ray traced beforehand (`tools/bake/light.py`) into corners and maps, in the mockups' own units (sun 22). Only the pilot casts a live shadow. The grade does the exposure and uses the mockups' own film curve (`grade.lut`).
- **Places** in the bake are z up (x downstream); in the game y is up: `(x, z, -y)`. Spots on the dam's face are metres round it and up it (`cracks::face`, `on_face`).
- **WESL traps:** `||` and `&&` need parentheses when mixed; `new` is reserved; a shader that fails to build is only skipped, so read the log. `ABOVE_MERCY_SHADERS` pictures are the quick way to try one.
- **Order of a frame:** mist, air grid, solid things, air laid over them, spray, flames, `smooth`, bloom, grade.
- Anything drawn with its own view matrix must use the frame's nudge (`TemporalJitter`), as `Air::to_clip` does, or it shimmers.
- **Budget:** 60 fps at 1440p on amd-halo's Radeon 8060S. Run `--bench` before and after changes to shaders, and `--without=town,trees,cars,cliffs,rock,flood,people` (any of them) to see what each costs. Triangles smaller than a few dots are the usual culprit. The town, cliffs and flood lay their depth down first.

## Rules

- **Comfort** (Ken gets motion sick): the horizon stays level, and the camera never shakes, bobs or rolls.
- **Controller first**, and the mouse and keyboard always work too. Everything works offline.
- `Wall` steps the same from the same seed: draw dice only from `Dice`.
- Art is our own or CC0/CC BY. Player text is plain, short US English.
- **Tone** (Ken, 2026-12-25): grown up. Not everyone makes it out, and the end says how many. Nobody is shown being hit, hurt or dead: whoever the water reaches is gone in it, and there's no gore.

## Builds

- `snap.yml` builds the snap (amd64 and arm64), `desktop.yml` Windows and a universal macOS app, `android.yml` an arm64 APK and starts an x86_64 one in an emulator. Pushes to `main` build everything; pull requests build the snap, and the others only when they touch how those are built. A published release gets the zips and the APK attached.
- With the `STORE_LOGIN` secret set, pushes to `main` publish the snap to **edge** and releases to **candidate**; stable is by hand. Pull requests never publish.
- Versions are `vYYYY.WW.MINOR` tags, worked out by `tools/version.sh`; CI writes the answer to `VERSION`, which `build.rs` reads. Nobody edits it.
- `load::bytes` and `load::picture` find assets beside the program, in a Mac app's `Resources`, in the source tree, or in the APK. Read assets only through them, or Android can't.
- A phone draws 720 lines (`MainActivity`) with less spray and smaller scans, and the screen stretches them. Everything drawn for touch counts the screen as 720 tall too.
