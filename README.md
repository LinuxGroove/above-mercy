# Above Mercy

A great arch dam is failing above the town of Mercy, and you have a jetpack and a grout lance. Fly the wall, seal the cracks and hold the lake back for as long as you can while the town gets out. Not everyone will.

Built in Rust on [Bevy](https://bevy.org) 0.20. The idea, the research and the mockups are in [game-ideas](https://github.com/LinuxGroove/game-ideas/blob/main/ideas/57-above-mercy.md).

One flight runs from a morning on Main Street to the dam giving way and the water reaching town, and the end says who got out. [docs/look-test.md](docs/look-test.md) is how the look began.

## Flying

| To | Pad | Keyboard and mouse | Touch |
|---|---|---|---|
| Fly | Left stick | W A S D | Left stick, or a drag on the left |
| Look | Right stick | Mouse | Right stick, or a drag on the right |
| Rise | A or LT | Space | Rise, or push the left stick out onto it |
| Sink | B or LB | Ctrl, Shift or C | Sink |
| Spray grout | RT | Left click | Hold Grout and drag to aim |
| Pause, start over, quit | Start | Escape | The button at the top left |

The pause page also sets how loud it is. The same list is on the screen until you've used each one, and on the pause page. F11 switches between a window and the whole screen, and `--windowed` starts in a window. It needs a graphics card with Vulkan (Metal on a Mac, DirectX 12 or Vulkan on Windows).

## Builds

Every push builds the game: [the snap](https://github.com/LinuxGroove/above-mercy/actions/workflows/snap.yml), [Windows and macOS](https://github.com/LinuxGroove/above-mercy/actions/workflows/desktop.yml) and [Android](https://github.com/LinuxGroove/above-mercy/actions/workflows/android.yml) ([how to install it](android/README.md)). Sign in to GitHub, open the newest run with a green check, and download it under **Artifacts**. The Windows and macOS builds aren't signed by Microsoft or Apple: on Windows choose **More info**, **Run anyway**; on a Mac, open it once, then allow it in System Settings, Privacy & Security.

The everyday cars are by [Daniel Zhabotinsky](https://sketchfab.com/DanielZhabotinsky), the Cobra by dmitry04, the 1969 Mustang by BaldGuyMartin, the Camaro by pixeluvw and the new Corvette by source5525 (all CC BY 4.0, changed); the 1969 Corvette and the new Mustang are our own. The people are from [MakeHuman](http://www.makehumancommunity.org) (CC0) and move as captured by [CMU](http://mocap.cs.cmu.edu), whose database was created with funding from NSF EIA-0196217. The scans are from [Poly Haven](https://polyhaven.com) (CC0): [cars, people and trees](assets/bake/SOURCES.md), [scans](assets/scans/SOURCES.md). The sounds are made from 117 recordings shared on [Freesound](https://freesound.org) (CC0 and CC BY 3.0): [who recorded what](assets/sound/SOURCES.md).

Copyright The LinuxGroove team. AGPL-3.0-or-later.
