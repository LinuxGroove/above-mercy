"""How high whatever stands along Main Street is, for everyone running and
driving down it to go round (mayhem_cars.py and mayhem.py).

    python street.py BAKE WORK     # BAKE is ../../assets/bake

Writes WORK/street_block.npy: metres up from the road, every quarter of a
metre, x from 900 to 1340 and z 12 either side of the street's middle."""
import struct
import sys

import numpy as np
import zstandard


def triangles(path):
    """Each part of one of the game's meshes, as the corners of its triangles."""
    b = zstandard.ZstdDecompressor().stream_reader(open(path, "rb")).read()
    at, out = 4, []
    for _ in range(struct.unpack("<I", b[:4])[0]):
        v, k = struct.unpack("<2I", b[at : at + 8])
        at += 8
        p = np.frombuffer(b, np.uint8, v * 36, at).reshape(v, 36)[:, :12].copy().view("<f4")
        at += v * 36
        out.append(p[np.frombuffer(b, "<u4", k, at).reshape(-1, 3)])
        at += k * 4
    return out


if __name__ == "__main__":
    from embreex import mesh_construction, rtcore_scene

    bake, work = sys.argv[1:3]
    s = rtcore_scene.EmbreeScene()
    parts = [p for n in ("valley", "mid", "built", "town") for p in triangles(f"{bake}/{n}.mesh")]
    mesh_construction.TriangleMesh(s, np.concatenate(parts).astype(np.float32))
    x, z = np.meshgrid(np.arange(900, 1340, 0.25), np.arange(-108, -84, 0.25))
    # from over anyone's head, so awnings and wires are out of it
    top = 2.2
    eye = np.stack([x, -0.004 * x - 0.6 + top, z], -1).reshape(-1, 3).astype(np.float32)
    r = s.run(eye, np.tile(np.float32([0, -1, 0]), (len(eye), 1)), output=1)
    high = np.where(r["primID"] == np.uint32(0xFFFFFFFF), 0, top - r["tfar"]).reshape(x.shape)
    high = np.where(np.abs(high) > 50, 0, high).astype(np.float32)
    np.save(work + "/street_block.npy", high)
