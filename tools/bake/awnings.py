"""The striped awnings over Main Street's shops come from the kit as open
sheets: this closes in both ends of each run of them, as cloth ones are."""
import numpy as np

RED = (0.807, 0.061, 0.042, 0.62, 0, 0, 0, 0.026)


def awnings(objs):
    """Which of the town's things are awnings: 2 m along the street and this tall."""
    out = {}
    for i, o in enumerate(objs):
        p = o[2].reshape(-1, 3)
        e = np.ptp(p, axis=0)
        if o[0] == "i" and abs(e[0] - 2) < 0.03 and abs(e[2] - 0.68) < 0.03:
            out[i] = p.min(0), p.max(0)
    return out


def close_ends(objs):
    found = awnings(objs)
    middles = np.array([(a + b) / 2 for a, b in found.values()])
    ends = 0
    for i, (lo, hi) in found.items():
        kind, piece, v, n, c = objs[i]
        p = v.reshape(-1, 3)
        # the wall's side is where it's highest
        wall, out = (lo[1], hi[1]) if p[p[:, 2] > hi[2] - 0.02][:, 1].mean() < (lo[1] + hi[1]) / 2 else (hi[1], lo[1])
        # where the slope ends and the hem hangs from
        hem = p[np.abs(p[:, 1] - out) < 0.06][:, 2].max()
        for way in (-1, 1):
            if (np.abs(middles - (lo + hi) / 2 - [2 * way, 0, 0]).max(1) < 0.1).any():
                continue
            ends += 1
            for x, face in ((((hi if way > 0 else lo)[0] - way * 0.012), way), (((hi if way > 0 else lo)[0] - way * 0.030), -way)):
                q = np.array([(x, wall, lo[2] + 0.06), (x, out, lo[2] + 0.06), (x, out, hem), (x, wall, hi[2] - 0.02)])
                t = q[[[0, 1, 2], [0, 2, 3]]]
                if np.cross(t[0, 1] - t[0, 0], t[0, 2] - t[0, 0])[0] * face < 0:
                    t = t[:, ::-1]
                v = np.concatenate([v, t.astype(v.dtype)])
                n = np.concatenate([n, np.tile(np.array([face, 0, 0], n.dtype), (2, 3, 1))])
                own = np.array(RED, c.dtype)
                own[6:] = c[0, 6:]
                c = np.concatenate([c, np.tile(own, (2, 1))])
        objs[i] = (kind, piece, v, n, c)
    print("awnings", len(found), "ends", ends)
