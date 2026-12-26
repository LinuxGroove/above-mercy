"""The front of the flood going down Main Street, worked out as real water:
particles that carry their speed, and a grid that keeps it from squashing
(FLIP). The grid follows the front down a street of shops, which stand in its
way and then give, so the water piles up, throws itself over and tears.

    python front_sim.py OUT [cell size in metres] [seconds] [cpu|vulkan]

Needs taichi 1.7 and numpy. Writes OUT/NNNN.npz, thirty a second: how full
each cell is, how broken up the water in it is, and how fast it goes, in a box
that moves with the front. front_look.py makes the game's pictures of them.

x is down the valley, y up and z across the street, which goes round: what
leaves on one side comes back on the other."""
import os
import sys
import time

import numpy as np
import taichi as ti

OUT = sys.argv[1]
DX = float(sys.argv[2]) if len(sys.argv) > 2 else 0.8
LONG = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0
ARCH = sys.argv[4] if len(sys.argv) > 4 else "cpu"
os.makedirs(OUT, exist_ok=True)
ti.init(arch=getattr(ti, ARCH), default_fp=ti.f32, random_seed=4)

# the box, in metres
NX, NY, NZ = (int(round(v / DX)) for v in (112.0, 48.0, 128.0))
DEEP, FEED = 17.0, 25.0
G, FPS = 9.8, 30
PER = 8
MOST = int(NX * NZ * (DEEP * 1.45 / DX) * PER)
print("cells", NX, NY, NZ, "particles up to", MOST, flush=True)

x = ti.Vector.field(3, ti.f32, MOST)
v = ti.Vector.field(3, ti.f32, MOST)
# how long since it was last knocked about
torn = ti.field(ti.f32, MOST)
alive = ti.field(ti.i32, MOST)
free = ti.field(ti.i32, MOST)
spare = ti.field(ti.i32, ())
shape = (NX, NY, NZ)
u, w = ti.Vector.field(3, ti.f32, shape), ti.Vector.field(3, ti.f32, shape)
old = ti.Vector.field(3, ti.f32, shape)
kind = ti.field(ti.i32, shape)
many = ti.field(ti.i32, shape)
froth = ti.field(ti.f32, shape)
p, r, s, As, z, b = (ti.field(ti.f32, shape) for _ in range(6))
AIR, WATER, SOLID = 0, 1, 2

# what stands in its way, for either side of the street: how far along each
# begins and ends, how tall it is and how far off its front is, how far off its
# back is, and when it gives
SHOPS, ROWS = 96, 4
shops = ti.Vector.field(4, ti.f32, (ROWS, SHOPS))
behind = ti.field(ti.f32, (ROWS, SHOPS))
gives = ti.field(ti.f32, (ROWS, SHOPS))
dice = np.random.default_rng(11)
rows, backs = np.zeros((ROWS, SHOPS, 4), np.float32), np.zeros((ROWS, SHOPS), np.float32)
for row in range(ROWS):
    at = 20.0 + row * 5
    for k in range(SHOPS):
        if row < 2:
            wide = dice.uniform(8, 15)
            rows[row, k] = (at, at + wide, dice.choice([8.5, 10, 12, 13.5, 15]), 11 + dice.uniform(-0.5, 1.2))
            backs[row, k] = 28 + dice.uniform(0, 4)
            at += wide + (dice.uniform(4, 9) if dice.random() < 0.28 else 0)
        else:
            # houses, with yards between
            wide = dice.uniform(8, 11)
            rows[row, k] = (at, at + wide, dice.uniform(6, 9), 40 + dice.uniform(-3, 4))
            backs[row, k] = rows[row, k, 3] + dice.uniform(8, 11)
            at += wide + dice.uniform(6, 14)
shops.from_numpy(rows)
behind.from_numpy(backs)
gives.fill(1e9)
# when the front got to each metre of the street, for the cars along it
came = ti.field(ti.f32, 4096)
came.fill(1e9)


@ti.func
def wrap(i):
    return i % NX


@ti.func
def solid(i, j, k, t):
    """Whether something stands there; i counts from the start of the street."""
    yes = 1 if j < 1 else 0
    X, Y, Z = (i + 0.5) * DX, (j - 0.5) * DX, (k + 0.5) * DX - NZ * DX / 2
    side = 0 if Z < 0 else 1
    far = ti.abs(Z)
    if Y < 16.0:
        for n in range(SHOPS):
            for row in ti.static(range(2)):
                a = shops[side + row * 2, n]
                if a[0] <= X < a[1] and a[3] < far < behind[side + row * 2, n]:
                    # it goes from the face the water meets, and from the top
                    gone = ti.max(t - gives[side + row * 2, n], 0.0)
                    if Y < a[2] - gone * 12.0 and X > a[0] + gone * 21.0 - 1.5:
                        yes = 1
    if Y < 1.7 and far < 10.5 and yes == 0:
        # cars, in rows and left all over the road
        lane = ti.floor(Z / 2.6, ti.i32)
        spot = ti.floor(X / 6.4 + 0.37 * lane, ti.i32)
        h = ti.sin(lane * 127.1 + spot * 311.7) * 43758.5453
        h -= ti.floor(h)
        if h < (0.8 if far > 7.6 else 0.30):
            a, b_ = (X / 6.4 + 0.37 * lane - spot) * 6.4, Z - lane * 2.6
            if 0.8 < a < 5.4 and 0.4 < b_ < 2.2 and t < came[ti.math.clamp(ti.floor(X, ti.i32), 0, 4095)] + 0.35 + 0.4 * h:
                yes = 1
    return yes


@ti.kernel
def mark(x0: ti.i32, t: ti.f32):
    for i, j, k in kind:
        kind[i, j, k] = AIR
        many[i, j, k] = 0
    for q in range(MOST):
        if alive[q]:
            c = ti.floor(x[q] / DX, ti.i32)
            if c[0] < x0 or c[0] >= x0 + NX:
                # left behind
                alive[q] = 0
                free[ti.atomic_add(spare[None], 1)] = q
            elif 0 <= c[1] < NY:
                many[wrap(c[0]), c[1], c[2] % NZ] += 1
    for a, j, k in ti.ndrange(NX, NY, NZ):
        i = wrap(x0 + a)
        if solid(x0 + a, j, k, t):
            kind[i, j, k] = SOLID
        elif many[i, j, k] > 0 and a > 0 and a < NX - 1 and j < NY - 1:
            kind[i, j, k] = WATER


@ti.func
def spread(f):
    return ti.Vector([1.0 - f, f])


@ti.kernel
def to_grid():
    for I in ti.grouped(u):
        u[I] = ti.Vector.zero(ti.f32, 3)
        w[I] = ti.Vector.zero(ti.f32, 3)
    for q in range(MOST):
        if not alive[q]:
            continue
        for d in ti.static(range(3)):
            # each way's speed lives on the faces it goes through
            g = x[q] / DX - 0.5 * (1 - ti.Vector.unit(3, d))
            c = ti.floor(g, ti.i32)
            f = g - c
            for o in ti.static(ti.ndrange(2, 2, 2)):
                j = c[1] + o[1]
                if 0 <= j < NY:
                    m = spread(f[0])[o[0]] * spread(f[1])[o[1]] * spread(f[2])[o[2]]
                    I = ti.Vector([wrap(c[0] + o[0]), j, (c[2] + o[2]) % NZ])
                    u[I][d] += m * v[q][d]
                    w[I][d] += m
    for I in ti.grouped(u):
        for d in ti.static(range(3)):
            if w[I][d] > 1e-6:
                u[I][d] /= w[I][d]
        old[I] = u[I]


@ti.kernel
def push(dt: ti.f32, x0: ti.i32):
    for i, j, k in u:
        u[i, j, k][1] -= G * dt
        # what's on the ground holds it back: cars, trees, curbs
        high = (j - 0.5) * DX
        if high < 6.0:
            u[i, j, k][0] *= ti.exp(-7.0 * (1.0 - high / 6.0) * dt)


@ti.kernel
def walls(x0: ti.i32):
    for a, j, k in ti.ndrange(NX, NY, NZ):
        i = wrap(x0 + a)
        for d in ti.static(range(3)):
            e = ti.Vector.unit(3, d, ti.i32)
            n = ti.Vector([wrap(i - e[0]), j - e[1], (k - e[2]) % NZ])
            if n[1] < 0:
                u[i, j, k][d] = ti.max(u[i, j, k][d], 0.0)
            elif kind[i, j, k] == SOLID or kind[n] == SOLID:
                u[i, j, k][d] = 0.0
        if a <= 1:
            u[i, j, k][0] = FEED * (0.82 + 0.25 * ti.min(j * DX / DEEP, 1.0))


@ti.func
def beside(I, d, by):
    e = ti.Vector.unit(3, d, ti.i32) * by
    return ti.Vector([wrap(I[0] + e[0]), I[1] + e[1], (I[2] + e[2]) % NZ])


@ti.kernel
def source(x0: ti.i32, dt: ti.f32) -> ti.f32:
    total = 0.0
    for I in ti.grouped(kind):
        p[I] = 0.0
        b[I] = 0.0
        if kind[I] == WATER:
            out = 0.0
            for d in ti.static(range(3)):
                n = beside(I, d, 1)
                if n[1] < NY:
                    out += u[n][d]
                out -= u[I][d]
            # crowded cells push out
            out -= 0.10 * ti.max(many[I] - PER * 1.25, 0.0) / PER * DX / dt * 0.6
            b[I] = -out
            total += out * out
        r[I] = b[I]
    return total


@ti.func
def round_(I, f):
    """What the neighbours of a cell leave it with."""
    n, sum_ = 0.0, 0.0
    for d in ti.static(range(3)):
        for by in ti.static((-1, 1)):
            J = beside(I, d, by)
            if not (J[1] < 0 or (J[1] < NY and kind[J] == SOLID)):
                n += 1.0
                if J[1] < NY and kind[J] == WATER:
                    sum_ += f[J]
    return n * f[I] - sum_


@ti.func
def ways(I):
    n = 0.0
    for d in ti.static(range(3)):
        for by in ti.static((-1, 1)):
            J = beside(I, d, by)
            if not (J[1] < 0 or (J[1] < NY and kind[J] == SOLID)):
                n += 1.0
    return ti.max(n, 1.0)


@ti.kernel
def begin() -> ti.f32:
    rz = 0.0
    for I in ti.grouped(kind):
        z[I] = 0.0
        if kind[I] == WATER:
            z[I] = r[I] / ways(I)
            rz += r[I] * z[I]
        s[I] = z[I]
    return rz


@ti.kernel
def times() -> ti.f32:
    d = 0.0
    for I in ti.grouped(kind):
        if kind[I] == WATER:
            As[I] = round_(I, s)
            d += s[I] * As[I]
    return d


@ti.kernel
def along(a: ti.f32) -> ti.f32:
    rz = 0.0
    for I in ti.grouped(kind):
        if kind[I] == WATER:
            p[I] += a * s[I]
            r[I] -= a * As[I]
            z[I] = r[I] / ways(I)
            rz += r[I] * z[I]
    return rz


@ti.kernel
def next_way(f: ti.f32):
    for I in ti.grouped(kind):
        if kind[I] == WATER:
            s[I] = z[I] + f * s[I]


def solve(x0, dt):
    source(x0, dt)
    rz = begin()
    first = rz
    for n in range(160):
        d = times()
        if d < 1e-9:
            break
        new = along(rz / d)
        if new < first * 2e-5:
            break
        next_way(new / rz)
        rz = new
    return n


@ti.kernel
def apply():
    for I in ti.grouped(u):
        for d in ti.static(range(3)):
            J = beside(I, d, -1)
            if J[1] >= 0 and kind[I] != SOLID and kind[J] != SOLID and (kind[I] == WATER or kind[J] == WATER):
                a = p[I] if kind[I] == WATER else 0.0
                c = p[J] if kind[J] == WATER else 0.0
                u[I][d] -= a - c


@ti.func
def at_(f, q, d):
    g = q / DX - 0.5 * (1 - ti.Vector.unit(3, d))
    c = ti.floor(g, ti.i32)
    t = g - c
    out, much = 0.0, 0.0
    for o in ti.static(ti.ndrange(2, 2, 2)):
        j = c[1] + o[1]
        if 0 <= j < NY:
            I = ti.Vector([wrap(c[0] + o[0]), j, (c[2] + o[2]) % NZ])
            m = spread(t[0])[o[0]] * spread(t[1])[o[1]] * spread(t[2])[o[2]]
            # only from where there's any water
            if w[I][d] > 1e-6:
                out += m * f[I][d]
                much += m
    return out / ti.max(much, 1e-6) if much > 1e-6 else 0.0


@ti.kernel
def back(dt: ti.f32, x0: ti.i32, t: ti.f32):
    for q in range(MOST):
        if not alive[q]:
            continue
        c = ti.floor(x[q] / DX, ti.i32)
        I = ti.Vector([wrap(c[0]), ti.math.clamp(c[1], 0, NY - 1), c[2] % NZ])
        new, was = ti.Vector.zero(ti.f32, 3), ti.Vector.zero(ti.f32, 3)
        for d in ti.static(range(3)):
            new[d] = at_(u, x[q], d)
            was[d] = at_(old, x[q], d)
        alone = many[I] <= 2 and kind[I] == WATER
        keep = 0.985
        to = new + keep * (v[q] - was)
        if alone:
            to = v[q] + ti.Vector([0.0, -G * dt, 0.0])
        knocked = (new - was).norm() + 0.35 * (v[q] - was).norm()
        torn[q] = ti.min(torn[q] * ti.exp(-dt / 2.6) + ti.max(knocked - 0.55, 0.0) * 0.10 + (0.9 * dt if alone else 0.0), 1.6)
        v[q] = to
        # two short steps, so nothing jumps a corner
        go = v[q] if alone else new
        for _ in range(2):
            was_at = x[q]
            x[q] += go * dt * 0.5
            for d in ti.static(range(3)):
                e = ti.floor(ti.Vector([x[q][0] if d == 0 else was_at[0], x[q][1] if d <= 1 else was_at[1], x[q][2]]) / DX, ti.i32)
                J = ti.Vector([wrap(e[0]), e[1], e[2] % NZ])
                hit = e[1] < 1
                if 0 <= e[1] < NY:
                    hit = hit or kind[J] == SOLID
                if hit:
                    x[q][d] = was_at[d]
                    v[q][d] *= -0.08
                    go[d] = 0.0
        a = x[q][0] / DX - x0
        if x[q][1] < DX:
            x[q][1] = DX * (1.0 + 0.2 * ti.random())
        if a < 0.0 or a >= NX - 1 or x[q][1] >= (NY - 1) * DX:
            alive[q] = 0
            free[ti.atomic_add(spare[None], 1)] = q
        width = NZ * DX
        if x[q][2] < 0:
            x[q][2] += width
        elif x[q][2] >= width:
            x[q][2] -= width


@ti.kernel
def feed(x0: ti.i32, upto: ti.i32, first: ti.i32):
    for a, j, k in ti.ndrange(upto, NY, NZ):
        i = wrap(x0 + a)
        if 1 <= j and (j - 0.5) * DX < DEEP and kind[i, j, k] != SOLID:
            for _ in range(ti.max(PER - many[i, j, k], 0) if many[i, j, k] < PER // 2 or first else 0):
                n = ti.atomic_sub(spare[None], 1) - 1
                if n >= 0:
                    q = free[n]
                    alive[q] = 1
                    x[q] = (ti.Vector([x0 + a + ti.random(), j + ti.random(), k + ti.random()])) * DX
                    v[q] = ti.Vector([FEED * (0.82 + 0.25 * ti.min(j * DX / DEEP, 1.0)), 0.0, 0.0]) + 1.5 * (ti.Vector([ti.random(), ti.random(), ti.random()]) - 0.5)
                    torn[q] = 0.25 * ti.random()
                else:
                    ti.atomic_add(spare[None], 1)


@ti.kernel
def reach(x0: ti.i32) -> ti.i32:
    """How far on the front is: the last slice with a good deal of water."""
    far = 0
    for a in range(NX):
        n = 0
        for j, k in ti.ndrange(NY, NZ):
            if kind[wrap(x0 + a), j, k] == WATER and many[wrap(x0 + a), j, k] > 3:
                n += 1
        if n * DX * DX > 90.0:
            ti.atomic_max(far, a)
    return x0 + far


@ti.kernel
def met(x0: ti.i32, t: ti.f32):
    for row, n in shops:
        a = shops[row, n]
        if gives[row, n] > 1e8:
            i = ti.floor(a[0] / DX, ti.i32) - 1
            if i > x0 + 2 and i < x0 + NX - 2:
                wet = 0
                for j, k in ti.ndrange(NY, NZ):
                    Z = (k + 0.5) * DX - NZ * DX / 2
                    if ((Z < 0) == (row % 2 == 0)) and a[3] < ti.abs(Z) < behind[row, n] and kind[wrap(i), j, k] == WATER:
                        wet += 1
                if wet * DX * DX > 0.25 * a[2] * (behind[row, n] - a[3]):
                    gives[row, n] = t + 0.12
    for X in came:
        i = ti.floor((X + 0.5) / DX, ti.i32)
        if came[X] > 1e8 and i > x0 + 2 and i < x0 + NX - 2:
            wet = 0
            for k in range(NZ):
                if ti.abs((k + 0.5) * DX - NZ * DX / 2) < 9.0 and kind[wrap(i), int(1 + 1.0 / DX), k] == WATER:
                    wet += 1
            if wet * DX > 4.0:
                came[X] = t


full = ti.field(ti.f32, shape)
going = ti.Vector.field(3, ti.f32, shape)


@ti.kernel
def picture(x0: ti.i32):
    for I in ti.grouped(full):
        full[I] = 0.0
        froth[I] = 0.0
        going[I] = ti.Vector.zero(ti.f32, 3)
    for q in range(MOST):
        if alive[q]:
            g = x[q] / DX - 0.5
            g[0] -= x0
            c = ti.floor(g, ti.i32)
            f = g - c
            for o in ti.static(ti.ndrange(2, 2, 2)):
                I = c + ti.Vector(o)
                if 0 <= I[0] < NX and 0 <= I[1] < NY:
                    I[2] %= NZ
                    m = spread(f[0])[o[0]] * spread(f[1])[o[1]] * spread(f[2])[o[2]] / PER
                    full[I] += m
                    froth[I] += m * ti.min(torn[q], 1.0)
                    going[I] += m * v[q]
    for I in ti.grouped(full):
        if full[I] > 1e-4:
            froth[I] /= full[I]
            going[I] /= full[I]


free.from_numpy(np.arange(MOST, dtype=np.int32))
spare[None] = MOST
x0 = 0
mark(x0, 0.0)
feed(x0, int(26 / DX), 1)
t, frame, start = 0.0, 0, time.time()
WARM = 5.5
while t < WARM + LONG:
    dt = 1 / FPS / 3
    for _ in range(3):
        mark(x0, t)
        feed(x0, 3, 0)
        mark(x0, t)
        to_grid()
        push(dt, x0)
        walls(x0)
        its = solve(x0, dt)
        apply()
        back(dt, x0, t)
        t += dt
        met(x0, t)
        far = reach(x0)
        x0 = max(x0, far - int(86 / DX))
    frame += 1
    if frame % 10 == 0 or frame < 3:
        print(f"{t:.2f}s front {far * DX:.1f} m, water {MOST - spare[None]}, {its} rounds, {(time.time() - start) / frame:.2f} s a frame", flush=True)
    if t > WARM:
        picture(x0)
        half = lambda a, m: np.clip(np.round(a * m), 0, 255).astype(np.uint8)
        solid_ = np.roll(kind.to_numpy() == SOLID, -(x0 % NX), 0)
        np.savez_compressed(f"{OUT}/{frame:04d}.npz", full=half(full.to_numpy(), 100), froth=half(froth.to_numpy(), 255), go=np.clip(going.to_numpy() * 2, -127, 127).astype(np.int8), solid=np.packbits(solid_), x0=x0 * DX, t=t, dx=DX)
