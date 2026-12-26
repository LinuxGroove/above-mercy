# Where the baked things come from

Everything here is made by `tools/bake/` and is our own, except:

## The cars (`cars.mesh`, `cars_side.png`, `cars_sun.z`)

Thirteen everyday cars by **Daniel Zhabotinsky** (https://sketchfab.com/DanielZhabotinsky), licensed **CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/), as tidied up in **openx-assets** by Dogan Ulus and contributors (https://github.com/vevalabs/openx-assets, MPL-2.0 AND CC-BY-4.0).

Changed for the game by `tools/bake/cars.py`: new license plates, new paint, panels cut finer, simpler shapes for far away, and light baked in. The `.blend` files aren't kept here: put each in `WORK/cars/` from
`https://media.githubusercontent.com/media/vevalabs/openx-assets/main/src/vehicles/generic_<name>/generic_<name>.blend`.

| name | SHA-256 |
|---|---|
| compact_2007 | 9340136002747deffe8069053af843ce2bf1cdef03d8df75dda7c18fbe090a1c |
| hatchback_2007 | 6dda1688d14cd07f4bd1d23120686725993849465c59ed27bf36b5a870f062a8 |
| hatchback_2011 | d0a9ee4017630f4999edcca4222607e1f1a03be33e57c06aea85a567fde8dcb4 |
| sedan_1990 | b502e63f3713721ac336cbb40f51bc7c1e133763681e4bb35668e3afad729198 |
| sedan_1991 | 3449e714dacb8cd2323512b3fa55f114f1f3b763690bde1daaa6d2b0c1899c18 |
| sedan_1994 | 2fc42c03d45e08cda365c2e50fbb84b85a0c41073584194805242b1d87884692 |
| sedan_1995 | cf8460306d9899e709b38c816d1719c0ec7fce3d393651c15cc5e236e65e6f5a |
| sedan_1998 | eb619f0d8829d2b5304c7362a75e05b4b082d81ff0df9f2882affd14e501e577 |
| sedan_1999 | 3d37078e0674ef4228900330b9880badb75a728df5631d6a7a957b3fca5eb640 |
| sedan_2003 | 8bef5348f660b16673bc9c4cd60ef67a31cb1c7f9ae8f3fc809373b66d37ab8b |
| suv_1965 | 42eae84c48f51f80e34673a4de22f20bb9af11a60d292d8acfc31e00403ad9da |
| van_1992 | aac7d4eda1642c7713f670ed1f02ec8e40851bd61de4660bea9a9d53692d068a |
| wagon_1980 | c0f87817b856490b3e09dca388fb8d2104012d0f92f4e8e4e975c63c6f6e1bc3 |

Four more, each changed a good deal (`tools/bake/cars_more.py`; badges and lettering removed), all **CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/), pages and notes in `tools/bake/cars_src/SOURCES.md`:

- Shelby Cobra 427 by **dmitry04**
- Ford Mustang Mach 1 by **BaldGuyMartin** (its door shut, and its nose made a 1969's)
- Camaro 1969 SS by **pixeluvw**
- Chevrolet Corvette C8 Stingray by **source5525** (Hyap)

The 1969 Corvette and the 2026 Mustang are made by `tools/bake/cars_made.py` and are our own; a photo scan by **Austin Beaulier** (CC BY 4.0) helped with the Corvette's proportions, and none of it is in the game.

## The people (`people.z`, `people.bin`, `people/`)

Made by `tools/bake/people.py` from:

- **MakeHuman**'s bodies, clothes, hair and skins (**CC0**, http://www.makehumancommunity.org), as packed in the npm package `ara3d-data` 1.4.0. Maker's marks on the clothes are taken off.
- Motions from **CMU's motion capture database**. The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. It may be used and shared in a product, but the motion data itself isn't to be resold.

`mayhem.z` (who runs and drives where) is our own, worked out by `mayhem_cars.py` with MuJoCo and by `mayhem.py`.

## The trees

The street's trees are built by `tools/bake/trees.py` from the wood and leaves of **tree_small_02** by Poly Haven (**CC0**, https://polyhaven.com/a/tree_small_02), taken apart by `tree_parts.py`.
