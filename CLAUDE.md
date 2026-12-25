# Above Mercy

Hold a cracking arch dam together from a jetpack for as long as you can, in Rust on Bevy 0.20. The concept is idea 57 in [game-ideas](https://github.com/LinuxGroove/game-ideas/blob/main/ideas/57-above-mercy.md). Like Potluck it is **not Godot** and doesn't use the shared add-on. The bar is Ken's: motion picture quality, in real time.

## Commands

```sh
cargo run --release                                    # fly it (pad, or mouse and keyboard)
cargo test                                             # the dam's rules, with nothing drawn
cargo run --release -- --sim=8                         # how long the dam lasts with nobody helping, by seed
target/release/above-mercy --shot=a.png --size=2560x1440 --ahead=170 --spray=1200 --after=40   # a picture, no window; --view=ex,ey,ez,tx,ty,tz,lens (z up), --hud
target/release/above-mercy --shot=a.png --size=2560x1440 --ahead=190 --bench=600               # frame times, and each pass on the graphics card
target/release/above-mercy --film=folder --seconds=30 --from=0 --ahead=150 --hud               # a stand-in pilot flies a take, saved frame by frame
VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json tools/shoot.sh a.png --size=960x540 --scans=512 --after=10   # with no graphics card (about 1 s a frame)
tools/bake/all.sh WORK 40                              # bakes the light, meshes and maps again (Python, embree, bpy)
```

`ABOVE_MERCY_SHADERS=src/shaders` reads most shaders from disk and reloads them as they change. `--ahead=seconds` starts with the dam as it would be by then.

## Layout

| Path | What |
|---|---|
| `src/cracks.rs` | `Wall`: the dam's troubles with no nodes and nothing drawn. Cracks find their way through `bake/dam_give.png`, open, fork and leak; grout stops them; the damage and wet maps the shaders read |
| `src/lib.rs`, `src/main.rs` | The game is a library (`main` is also Android's entry point, `#[bevy_main]`); `main.rs` just calls it. Phones default to 1024 scans and 300 spray |
| `src/touch.rs` | Touch controls (stick, drag to look, Grout/Up/Down); shown on Android, or after a first touch, or with `--touch` for a picture. `android/` is the Gradle project; `.github/workflows/android.yml` builds the APK |
| `src/pilot.rs` | `Pilot` (flying, the lance, the camera), `Sticks` (what the player asks for, from any device), the suit, flames and grout jet |
| `src/film.rs` | The stand-in pilot, flying through `Sticks` as a player does |
| `src/look.rs`, `src/load.rs` | The canyon, `Env` (the sun and the pilot, for every shader), loading bakes and scans |
| `src/surfaces.rs` | The dam's face, the lake and the river |
| `src/water.rs` | Leaks as jets: the mist worked out in a grid each frame, and up to 1.5 million spray quads placed by the vertex shader |
| `src/air.rs`, `src/smooth.rs` | Haze and light shafts, the film grade, and gathering frames into smooth edges |
| `src/hud.rs` | The clock, people out, dam strength, grout |
| `src/shaders/` | WESL; `common.wesl` goes in front of each, `flow.wesl` is shared by the mist and the spray |
| `assets/bake/` | Made by `tools/bake/`; `assets/scans/` are Poly Haven scans (CC0, `SOURCES.md`) |

## How it looks the way it does

- **The sun never moves**, so all light on rock and concrete is ray traced beforehand (`tools/bake/light.py`) into corners and maps, in the mockups' own units (sun 22). Only the pilot casts a live shadow. The grade does the exposure and uses the mockups' own film curve (`grade.lut`).
- **Places** in the bake are z up (x downstream); in the game y is up: `(x, z, -y)`. Spots on the dam's face are metres round it and up it (`cracks::face`, `on_face`).
- **Order of a frame:** mist, air grid, solid things, air laid over them, spray, flames, `smooth`, bloom, grade.
- Anything drawn with its own view matrix must use the frame's nudge (`TemporalJitter`), as `Air::to_clip` does, or it shimmers.
- **Budget:** 60 fps at 1440p on amd-halo's Radeon 8060S. Run `--bench` before and after changes to shaders.

## Rules

- **Comfort** (Ken gets motion sick): the horizon stays level, and the camera never shakes, bobs or rolls.
- **Controller first**, and the mouse and keyboard always work too. Everything works offline.
- `Wall` steps the same from the same seed: draw dice only from `Dice`.
- Art is our own or CC0/CC BY. Player text is plain, short US English.
- Nobody is ever shown hurt.
