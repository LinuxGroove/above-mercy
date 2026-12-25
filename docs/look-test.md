# The look test

Ken's question on 2026-12-25: can Bevy look as good as the mockups, at motion picture quality, while it's being played? The mockup to beat is the first one of [idea 57](https://github.com/LinuxGroove/game-ideas/blob/main/ideas/57-above-mercy.md), a still that took Blender's path tracer minutes to draw.

![The dam, in the game](look-test/still.jpg)

[The film](look-test/film.mp4) is 30 seconds of the game itself: a stand-in pilot flies through the same controls a player has, up to a crack, seals it with grout, and away over the lake. Nothing in it is painted over or drawn slower with better settings, except that the frames were saved one at a time.

## How fast it runs

On amd-halo (Radeon 8060S, a laptop-class graphics chip), nothing turned down:

| At 2560x1440 | A frame | Slowest 1% | Rock, dam and lake | Falling water |
|---|---|---|---|---|
| 600 thousand scraps of water | 13.1 ms (76 fps) | 15.4 ms | 7.2 ms | 3.0 ms |
| 900 thousand | 14.4 ms (69 fps) | 16.8 ms | 7.0 ms | 4.6 ms |

The aim is 60 frames a second at 2560x1440 there. Falling water is the biggest cost after the rock, and how much of it is drawn is one number, so slower machines can have less of it.

## What makes it work

- The sun stands still, so the light bouncing round the canyon is ray traced beforehand and kept with the rock, the concrete and the air.
- The colors go through the same film curve as the mockups.
- The water is hundreds of thousands of torn scraps, each placed by the graphics card from the leak it came from, and each blurred by its own speed as a film camera would. Water that leaves the wall together falls together, which is what makes ropes and gaps in it.
- The cracks are the game's own, not decoration: they find their way through the weak places in the concrete, leak, and stop when they're filled.

## What it doesn't show yet

The town, the flood and the break. No sound. The pilot has one pose. The rock is busier up close than real rock, and there are no loose boulders or plants on it.
