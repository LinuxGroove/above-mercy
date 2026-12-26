"""Makes every sound in assets/sound from recordings people have shared.

    python tools/sound/make.py CLIPS [name ...]

CLIPS is a folder of FSD50K recordings, one mono file each, named by their
Freesound number (1234.ogg or 1234.wav); sources.json says which are used and
whose they are. Everything is cut, slowed down, laid over one another and
brought to one level, so the game only has to say how loud a thing is where
it stands. Loops join up with themselves. Needs numpy, scipy and ffmpeg.
"""

import json
import pathlib
import subprocess
import sys

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import butter, istft, sosfilt, sosfiltfilt, stft

R = 48000
HERE = pathlib.Path(__file__).parent
OUT = HERE.parent.parent / "assets" / "sound"
CLIPS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
used, had = {}, {}
making = ""


# ------------------------------------------------------------------- the tools
def clip(n, a=0.0, b=None, rate=1.0):
    """A recording from a to b seconds, played at `rate` (lower is slower)."""
    if n not in had:
        f = next(p for p in (CLIPS / f"{n}.wav", CLIPS / f"{n}.ogg") if p.exists())
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-nostdin", "-i", str(f), "-ar", str(R), "-ac", "1", "-f", "f32le", "-"], capture_output=True, check=True).stdout
        had[n] = np.frombuffer(raw, np.float32).astype(np.float64)
    used.setdefault(n, set()).add(making)
    x = had[n][int(a * R) : None if b is None else int(b * R)]
    if rate != 1.0:
        x = np.interp(np.arange(0, len(x) - 1, rate), np.arange(len(x)), x)
        if rate > 1.0:
            x = lp(x, 20000 / rate)
    return x


def lp(x, hz, n=4):
    return sosfiltfilt(butter(n // 2, min(hz, R * 0.49), "low", fs=R, output="sos"), x)


def hp(x, hz, n=4):
    return sosfiltfilt(butter(n // 2, hz, "high", fs=R, output="sos"), x)


def level(x):
    return np.sqrt(np.mean(x**2) + 1e-20)


def loud(x):
    """How loud its loudest twentieth of a second is."""
    n = R // 20
    e = np.convolve(x**2, np.ones(n) / n, "same") if len(x) > n else np.array([np.mean(x**2)])
    return np.sqrt(e.max() + 1e-20)


def one(x, to=1.0):
    return x * (to / loud(x))


def even(x, to=1.0):
    return x * (to / level(x))


def clean(x, much=1.0):
    """Takes out the hiss and hum that's there all the time."""
    f, t, Z = stft(x, R, nperseg=1024, noverlap=768)
    m = np.abs(Z)
    floor = np.percentile(m, 15, axis=1, keepdims=True) * 2.2 * much
    g = np.clip(1.0 - (floor / np.maximum(m, 1e-12)) ** 2, 0.03, 1.0)
    # no lone notes left ringing
    k = np.ones(5) / 5
    g = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 1, g)
    return istft(Z * g, R, nperseg=1024, noverlap=768)[1][: len(x)]


def untone(x, most=2.2):
    """No one note stands out from what's round it."""
    f, t, Z = stft(x, R, nperseg=4096, noverlap=3072)
    m = np.abs(Z)
    near = median_filter(m, size=(25, 3)) + 1e-9
    g = np.minimum(1.0, most * near / np.maximum(m, 1e-12))
    return istft(Z * g, R, nperseg=4096, noverlap=3072)[1][: len(x)]


def ends(x, a=0.003, b=0.05):
    x = x.copy()
    n, m = min(int(a * R), len(x) // 2), min(int(b * R), len(x) // 2)
    x[:n] *= np.linspace(0, 1, n)
    x[len(x) - m :] *= np.cos(np.linspace(0, np.pi / 2, m)) ** 2
    return x


def snap(x, at=0.12):
    """From where it really begins: nothing before the first loud moment."""
    n = R // 500
    e = np.sqrt(np.convolve(x**2, np.ones(n) / n, "same"))
    k = max(0, int(np.argmax(e > at * e.max())) - n)
    return x[k:]


def hit(n, a, b, rate=1.0):
    return snap(clip(n, a, b, rate))


def fade(x, half):
    """Dies away, half as loud every so many seconds."""
    return x * 0.5 ** (np.arange(len(x)) / R / half)


def lay(long, *parts):
    """Parts laid over one another: (sound, when, how loud)."""
    out = np.zeros(int(long * R))
    for x, at, much in parts:
        i = int(at * R)
        x = x[: max(0, len(out) - i)]
        out[i : i + len(x)] += x * much
    return out


def steady(x, over=1.2, much=0.8):
    """Irons out the slow ups and downs, so a loop has no beat to it."""
    n = int(over * R)
    pad = np.pad(x**2, n, "reflect")
    e = np.sqrt(np.convolve(pad, np.ones(n) / n, "same")[n:-n] + 1e-12)
    return x * (np.median(e) / e) ** much


def round_(x, long, join=0.8):
    """A loop so many seconds long, its end run into its beginning. A short
    recording goes round a few times, starting elsewhere each time."""
    n, j = int(long * R), int(join * R)
    j = min(j, len(x) // 3)
    up, down = np.sin(np.linspace(0, np.pi / 2, j)), np.cos(np.linspace(0, np.pi / 2, j))
    while len(x) < n + j:
        k = np.random.default_rng(len(x)).integers(0, max(1, len(x) // 4))
        y = x[k:]
        x = np.concatenate([x[:-j], x[-j:] * down + y[:j] * up, y[j:]])
    x = x[: n + j].copy()
    x[:j] = x[:j] * up + x[n:] * down
    return x[:n]


def ring(x, hz, kind="low"):
    """A filter for a loop: it hears what came before the beginning."""
    n = len(x)
    return (lp if kind == "low" else hp)(np.tile(x, 3), hz)[n : 2 * n]


def pink(long, seed):
    n = int(long * R)
    r = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / R)
    z = (r.normal(size=len(f)) + 1j * r.normal(size=len(f))) / np.sqrt(np.maximum(f, 20))
    return even(np.fft.irfft(z, n))


def drift(long, seed, slowest, fastest):
    """Something wandering about 0 that comes back to where it began."""
    n, r = int(long * R), np.random.default_rng(seed)
    t = np.arange(n) / n * 2 * np.pi
    x = np.zeros(n)
    for k in range(max(1, int(slowest * long)), int(fastest * long) + 1):
        x += np.sin(k * t + r.uniform(0, 7)) * r.normal() / np.sqrt(k)
    return x / (np.std(x) + 1e-9)


def squash(x, drive=1.6):
    return np.tanh(x * drive) / np.tanh(drive)


def stones(long, seed, many, sizes=(0.35, 0.9), dies=1.0):
    """Lumps of concrete coming down and rolling, each a real one landing."""
    r = np.random.default_rng(seed)
    hits = [(93959, a, a + 0.55) for a in (1.02, 2.38, 4.75, 6.15, 8.3, 10.3, 12.65, 14.8, 17.05, 19.85)]
    hits += [(232358, a, a + 0.35) for a in (0.5, 1.22, 2.12, 2.98, 3.8, 4.68, 5.8, 6.5)]
    hits += [(204110, a, a + 0.3) for a in (0.62, 1.5, 2.45, 2.72, 2.95, 3.2)]
    out = np.zeros(int(long * R))
    when = np.sort(long * r.power(1.0, many) ** 1.7)
    for t in when:
        n, a, b = hits[r.integers(len(hits))]
        size = r.uniform(*sizes)
        x = ends(one(hit(n, a, b, size)), 0.002, 0.2)
        i = int(t * R)
        x = x[: len(out) - i]
        out[i : i + len(x)] += x * r.uniform(0.25, 1.0) * np.exp(-dies * t / long * 1.6) * (1.2 - size)
    return out


# ------------------------------------------------------------------ the sounds
SOUNDS = {}


def loop(f):
    SOUNDS[f.__name__] = (f, True)
    return f


def shot(f):
    SOUNDS[f.__name__] = (f, False)
    return f


# the jetpack and the lance
@loop
def roar():
    # an airliner's engines, a balloon's burner and a big fire under them
    a = round_(steady(clip(140582, 0.3, 8.8)), 9)
    b = round_(steady(clip(176724, 0.2, 6.5, 0.9)), 9)
    c = round_(steady(clip(387924, 1, 18, 1.5)), 9)
    x = even(a) * 0.8 + even(b) * 0.7 + even(hp(c, 45)) * 0.6
    # the flame flutters
    return hp(x * (1 + 0.10 * drift(9, 4, 7, 19)), 40)


@loop
def whine():
    # two small turbines, never quite together
    long, r = 8.0, np.random.default_rng(12)
    n = int(long * R)
    t = np.arange(n) / R
    x = np.zeros(n)
    for spool, share in ((1.0, 1.0), (1.031, 0.8)):
        wob = np.cumsum(drift(long, int(spool * 1000), 0.1, 1.5)) / R
        for f, a in ((790, 0.30), (1580, 0.55), (2370, 0.22), (3318, 0.8), (4977, 0.30), (6636, 0.34), (9954, 0.12)):
            f = round(f * spool * long) / long
            am = 1 + 0.25 * drift(long, int(f), 0.2, 6)
            x += share * a * am * np.sin(2 * np.pi * f * t + 2 * np.pi * f * 0.007 * wob + r.uniform(0, 7))
    air = pink(long, 5)
    f = np.fft.rfftfreq(n, 1 / R)
    z = np.fft.rfft(air) * (np.exp(-((f - 3350) / 420) ** 2) + 0.7 * np.exp(-((f - 6700) / 900) ** 2) + 0.12 * (f > 900))
    return even(x) * 0.8 + even(np.fft.irfft(z, n)) * 1.0


@loop
def burner():
    a = round_(steady(clip(244230, 0.6, 14.6)), 8)
    b = round_(steady(clip(176724, 0.2, 6.5, 0.7)), 8)
    c = round_(steady(clip(140582, 0.3, 8.8, 0.8)), 8)
    x = even(a) * 0.8 + even(b) * 0.8 + even(c) * 0.6 + even(hp(pink(8, 8), 1500)) * 0.18
    # torn at the edges, as a loud jet is
    return squash(even(x, 0.4) * (1 + 0.16 * drift(8, 6, 11, 31)), 0.9)


@shot
def light():
    a = fade(hit(244229, 7.12, 8.2), 0.16)
    b = snap(clean(clip(102709, 4.32, 5.0)))
    c = fade(hit(212594, 0.02, 0.9, 0.9), 0.12)
    return ends(lay(1.1, (one(a), 0.03, 0.9), (one(b), 0.0, 0.8), (one(c), 0.03, 0.45)), 0.002, 0.3)


@shot
def kick():
    a = hit(63831, 0.05, 1.8, 0.8)
    b = hit(244229, 7.12, 9.0, 0.8)
    c = fade(hit(212594, 0.02, 1.8, 0.7), 0.25)
    n = len(b)
    b = b * np.minimum(1, np.arange(n) / R / 0.05) * 0.5 ** (np.arange(n) / R / 0.4)
    return ends(lay(2.0, (one(a), 0, 0.7), (one(b), 0.02, 0.8), (one(c), 0, 0.8)), 0.002, 0.7)


@shot
def puff():
    return ends(fade(hp(clip(155516, 3.98, 4.5), 250), 0.09), 0.006, 0.15)


@loop
def spray():
    a = round_(steady(clip(155516, 4.3, 6.4), 0.15), 6, 0.5)
    b = round_(steady(hp(clip(182359, 9, 13.8), 350)), 6)
    c = round_(steady(clip(153290, 1.4, 4.4)), 6)
    x = even(hp(a, 200)) + even(b) * 0.7 + even(hp(c, 1200)) * 0.35
    # a thick stream spits
    return x * (1 + 0.16 * drift(6, 3, 6, 23))


@loop
def splat():
    a = round_(steady(clip(36554, 0.8, 7.4, 0.62)), 7)
    b = round_(steady(clip(127840, 0, None, 0.8)), 7)
    return (even(a) + even(b) * 0.8) * (1 + 0.2 * drift(7, 9, 5, 17))


@shot
def valve():
    a = snap(clean(clip(182359, 0.95, 1.5)))
    b = fade(hit(48980, 0.0, 0.4, 1.7), 0.05)
    c = fade(hp(hit(155516, 3.98, 4.4), 400), 0.05)
    return ends(lay(0.5, (one(a), 0, 0.5), (one(b), 0.01, 0.7), (one(c), 0.03, 0.5)), 0.002, 0.15)


@loop
def wind():
    # the rush of it past the ears: noise that swells and moves, over the
    # buffeting a microphone picks up in a real one
    long = 14
    x, n = pink(long, 2), int(long * R)
    out = np.zeros(n)
    for k, (lo, hi) in enumerate(((90, 260), (260, 700), (700, 1700), (1700, 4200), (4200, 11000))):
        f = np.fft.rfftfreq(n, 1 / R)
        z = np.fft.rfft(x) * np.exp(-((np.log(np.maximum(f, 1)) - np.log(np.sqrt(lo * hi))) / (np.log(hi / lo) * 0.62)) ** 2)
        out += np.fft.irfft(z, n) * np.exp(0.42 * drift(long, 20 + k, 0.1, 1.6)) * (1.0, 1.1, 0.9, 0.7, 0.45)[k]
    low = round_(steady(hp(clip(68706, 0.3, 8.6), 30), 0.8), long)
    return even(out) + even(low) * 0.35


# water
@loop
def weep():
    a = round_(steady(clip(34361, 1, 27)), 11)
    b = round_(steady(clip(190506, 1.5, 6.6)), 11)
    return even(hp(a, 250)) + even(hp(b, 250)) * 0.6


@loop
def gush():
    a = round_(steady(clip(49633, 1, 23)), 11)
    b = round_(steady(clip(127840)), 11)
    c = round_(steady(clip(216397, 0.5, 14)), 11)
    return even(a) + even(b) * 0.8 + even(c) * 0.35


@loop
def falls():
    a = round_(steady(clip(58273, 2, 26)), 13)
    b = round_(steady(clip(28657, 1, 23)), 13)
    c = round_(steady(clip(128049, 0.2, 6.6)), 13)
    return even(a) + even(b) * 0.7 + even(c) * 0.5


@loop
def river():
    return even(round_(steady(clip(205177, 0.5, 15.5)), 11)) + even(round_(steady(clip(145229, 0.2, 7)), 11)) * 0.35


@loop
def torrent():
    # big falls, slowed until they weigh what this does
    a = round_(steady(clip(44880, 0, None, 0.8)), 12)
    b = round_(steady(clip(145229, 0.1, 7.1, 0.55)), 12)
    c = round_(steady(clip(28657, 1, 23, 0.7)), 12)
    d = round_(steady(clip(82270, 1, 27, 0.8), 3, 0.5), 12)
    x = even(a) + even(b) * 0.8 + even(c) * 0.8 + even(hp(d, 60)) * 0.7 + even(round_(steady(clip(49633, 1, 23, 0.8)), 12)) * 0.45
    return x * np.exp(0.13 * drift(12, 31, 0.3, 4))


@loop
def sub():
    a = round_(steady(clip(387924, 1, 18, 0.6)), 12)
    b = round_(steady(clip(22931, 2, 13.5)), 12)
    x = ring(even(a) + even(b) * 0.7, 105)
    # felt more than heard; a little higher up so small speakers have some
    return even(x) + even(ring(ring(a, 90, "high"), 260)) * 0.42


@loop
def hiss():
    # what's thrown off the top of it: surf and big falls as they were, only
    # their upper half
    a = round_(steady(clip(167369, 0.3, 7.0), 0.4), 11)
    b = round_(steady(clip(49633, 1, 23)), 11)
    c = round_(steady(clip(44880)), 11)
    x = even(ring(a, 2200, "high")) + even(ring(b, 2600, "high")) * 0.8 + even(ring(c, 2000, "high")) * 0.8
    return x * np.exp(0.2 * drift(11, 41, 0.4, 5))


def plunge(seed, rate, *parts):
    """Something the size of a house going into deep water."""
    p = [(one(hit(n, a, b, k)), at, much) for n, a, b, k, at, much in parts]
    p.append((one(fade(hit(212594, 0.02, 2.4, rate), 0.4)), 0.0, 0.55))
    # what it throws up comes down again
    rain = hp(clip(167369, 2.0, 7.0, 0.8), 500)
    p.append((one(rain * np.minimum(1, np.arange(len(rain)) / R / 0.7) * 0.5 ** (np.arange(len(rain)) / R / 0.9)), 0.35, 0.30))
    return ends(lay(5.0, *p), 0.002, 1.6)


@shot
def plunge1():
    return plunge(1, 0.6, (9508, 0.0, 1.9, 0.38, 0.0, 0.9), (50782, 0.0, 2.6, 0.5, 0.04, 0.6))


@shot
def plunge2():
    return plunge(2, 0.5, (61015, 0.0, 2.1, 0.42, 0.0, 0.9), (32073, 0.0, 3.4, 0.6, 0.05, 0.5))


@shot
def plunge3():
    return plunge(3, 0.55, (77033, 0.0, 2.1, 0.4, 0.0, 0.8), (233411, 0.0, 2.4, 0.45, 0.02, 0.8))


@shot
def tower():
    # its foot shearing, steel and all, and then what comes down with it
    long = 5.4
    tear = clean(clip(132399, 1.0, 6.0, 0.42), 0.6)
    n = len(tear)
    tear = tear * np.minimum(1, np.arange(n) / R / 1.6)
    return ends(
        lay(
            long,
            (one(groan(clip(152730, 1.6, 3.4, 0.30), 6)), 0.0, 0.55),
            (one(tear), 0.2, 0.55),
            (one(hit(109359, 1.02, 1.7, 0.4)), 1.1, 0.5),
            (one(hit(354104, 0.2, 2.6, 0.45)), 1.9, 0.75),
            (one(hit(142017, 0.02, 1.4, 0.55)), 2.3, 0.8),
            (one(stones(3.0, 51, 60, (0.25, 0.6), 0.5)), 2.3, 0.75),
        ),
        0.02,
        1.2,
    )


@shot
def over():
    # the flood's crest coming down on whoever is watching
    a = hit(167369, 0.0, 6.5, 0.62)
    b = one(hit(50782, 0.0, 2.6, 0.62)) * 0.8
    return ends(lay(2.6, (one(a), 0, 0.9), (b, 0.0, 0.7), (one(hit(61015, 0.0, 2.0, 0.55)), 0.06, 0.6), (one(fade(hit(212594, 0.02, 2.0, 0.5), 0.3)), 0, 0.5)), 0.01, 0.4)


@loop
def lap():
    a = round_(steady(hp(clip(58504, 1.5, 23), 90), 1.5, 0.9), 17, 1.5)
    b = round_(steady(hp(clip(90720, 4, 22), 90), 2.0, 0.5), 17, 1.5)
    return lp(even(a) + even(b) * 0.55, 3200)


# the dam
def report(big, much, first, at=0.0, low=0.6):
    """A crack in a wall 40 metres thick: the snap, the bang, and the weight."""
    thump = fade(lp(clip(212594, 0.02, 2.2, 0.55), 160), 0.22)
    return ends(lay(3.2, (one(first), 0.0, 0.75), (one(big), at, much), (one(snap(thump)), 0.0, low)), 0.001, 0.9)


@shot
def crack1():
    return report(hit(142017, 0.02, 1.5, 0.85), 0.9, hit(183453, 0.04, 0.8, 0.7))


@shot
def crack2():
    return report(hit(142016, 0.0, 3.0, 0.9), 0.9, hit(352178, 0.42, 1.5, 0.6))


@shot
def crack3():
    return report(hit(29675, 8.38, 11.6, 0.9), 0.9, hit(109359, 1.02, 1.7, 0.6))


@shot
def crack4():
    return report(hit(2689, 0.55, 3.6), 0.9, hit(144890, 1.1, 1.9, 0.55))


def tick(n, a, b, rate, low=0.35):
    x = snap(clean(clip(n, a, b, rate), 0.8))
    return ends(lay(1.6, (one(x), 0, 1.0), (one(fade(lp(hit(93959, 2.38, 2.9, 0.8), 300), 0.05)), 0.0, low)), 0.001, 0.3)


# five recordings, each at three sizes
TICKS = [(70108, 0.05, 0.6), (70110, 0.62, 1.3), (177214, 1.25, 2.05), (262635, 0.1, 0.9), (96166, 2.55, 3.15)]
for k in range(15):

    def one_tick(k=k):
        n, a, b = TICKS[k % 5]
        return tick(n, a, b, (0.68, 0.5, 0.92)[k // 5] * (1 + 0.03 * (k % 5)), (0.35, 0.55, 0.15)[k // 5])

    one_tick.__name__ = f"tick{k + 1}"
    shot(one_tick)


@loop
def crackle():
    # all of it at once, from far enough to run together
    r, long = np.random.default_rng(77), 13
    x = np.zeros(long * R)
    for _ in range(420):
        n, a, b = TICKS[r.integers(5)]
        y = one(clean(hit(n, a, b, r.uniform(0.45, 1.1)), 0.8))[: R // 3]
        y = ends(y, 0.001, 0.1) * r.uniform(0.1, 1.0) ** 2
        x[(r.integers(len(x)) + np.arange(len(y))) % len(x)] += y
    return ring(x, 4500)


def groan(x, seed, long=4.5):
    """Something the size of a hill, bending."""
    n = int(long * R)
    x = np.pad(x, (0, max(0, n - len(x))))[:n]
    # rock grinding on rock rides on it, in jerks
    grit = clean(clip(132408, 2 + 3 * seed, 2 + 3 * seed + 0.45 * long + 0.1, 0.45), 0.6)[:n]
    grit = np.pad(lp(hp(grit, 380), 1700), (0, n - len(grit)))
    x = untone(lp(hp(x, 45), 1500))
    up = np.sin(np.linspace(0, np.pi, n)) ** 0.7
    under = lp(clip(22931, 3 + seed, 3 + seed + long + 0.1), 140)[:n]
    return ends(one(x * up) + one(under * up) * 0.5 + one(grit * up) * 0.55, 0.2, 1.2)


@shot
def groan1():
    return groan(clip(152730, 1.6, 3.4, 0.33), 0)


@shot
def groan2():
    return groan(clean(clip(95264, 8.0, 10.6, 0.5)), 2)


@shot
def groan3():
    # two of them at odds: one clear note would be a machine's
    x, y = clean(clip(95264, 2.6, 4.6, 0.4)), clip(152730, 4.4, 5.8, 0.29)
    n = min(len(x), len(y))
    x = one(x[:n]) + 0.7 * one(y[:n]) * (1 + 0.5 * drift(n / R, 9, 5, 30)[:n])
    return groan(x, 4)


@shot
def rubble1():
    return ends(stones(3.4, 1, 26), 0.01, 0.8)


@shot
def rubble2():
    x = clean(clip(258042, 0.1, 2.0, 0.55), 0.6)
    return ends(lay(3.6, (one(x), 0, 0.6), (one(stones(3.4, 2, 18)), 0.05, 0.8)), 0.01, 0.8)


@shot
def rubble3():
    x = clip(204110, 0.3, 3.4, 0.5)
    return ends(lay(4.2, (one(fade(x, 1.6)), 0, 0.5), (one(stones(4.0, 3, 30)), 0, 0.8)), 0.01, 1.2)


@loop
def rumble():
    a = round_(steady(clip(22931, 2, 13.5)), 12)
    b = round_(steady(clip(257541, 0.2, 10.4, 0.6)), 12)
    return ring(even(a) + even(b) * 0.4, 300)


@shot
def burst():
    long = 9.0
    t = np.arange(int(long * R)) / R
    f = 27 + 26 * np.exp(-t * 1.6)
    drop = np.sin(2 * np.pi * np.cumsum(f) / R) * np.minimum(1, t / 0.012) * np.exp(-t / 1.5)
    tear = clean(hit(258042, 0.1, 2.9, 0.75), 0.5)
    more = clean(clip(132399, 3.0, 5.2, 0.6), 0.5)
    tear = lay(3.5, (one(tear), 0, 0.8), (one(more), 0.0, 0.8), (one(hit(354104, 0.2, 2.4, 0.7)), 0.25, 0.7))
    tear = fade(tear, 0.8)
    x = lay(
        long,
        (one(hit(142017, 0.02, 1.4, 0.7)), 0.0, 0.7),
        (one(hit(73005, 0.12, 3.6, 0.6)), 0.0, 1.0),
        (one(hit(35643, 0.0, 5.0, 0.62)), 0.02, 0.8),
        (one(hit(212594, 0.02, 2.5, 0.42)), 0.0, 0.9),
        (one(hit(2689, 0.55, 5.5, 0.7)), 0.30, 0.55),
        (one(hit(37299, 0.1, 9.0)), 0.65, 0.55),
        (one(hit(29675, 8.38, 14.0, 0.7)), 0.95, 0.45),
        (one(stones(7.5, 9, 90, (0.25, 0.7), 0.6)), 0.5, 0.60),
        (drop, 0.0, 0.6),
        # and close up: the snap of it, and concrete tearing
        (one(hp(hit(142017, 0.02, 1.4), 300)), 0.0, 0.9),
        (one(hp(hit(183453, 0.04, 1.2, 0.6), 300)), 0.03, 0.8),
        (one(hp(tear, 350)), 0.08, 0.95),
    )
    return ends(squash(one(x, 0.5), 1.1), 0.001, 3.0)


def slab(n, a, seed, rate):
    """A block the size of a house, landing."""
    lump = hit(n, a, a + 0.8, rate)
    low = fade(hit(212594, 0.02, 2.4, rate), 0.35)
    crunch = fade(hit(258042, 0.2, 2.0, 0.5), 0.6)
    return ends(lay(3.0, (one(lump), 0, 0.8), (one(low), 0, 0.8), (one(crunch), 0.02, 0.4), (one(stones(2.6, seed, 22)), 0.12, 0.5)), 0.002, 1.0)


@shot
def slab1():
    return slab(93959, 4.75, 21, 0.45)


@shot
def slab2():
    return slab(232358, 6.48, 22, 0.4)


@shot
def slab3():
    return slab(160612, 0.03, 23, 0.55)


@shot
def slab4():
    return slab(93959, 14.8, 24, 0.38)


# Mercy
@loop
def morning():
    a = round_(clean(hp(clip(122764, 0.5, 19.5), 900), 0.7), 16, 1.5)
    b = round_(steady(clip(121287, 0.5, 15.4)), 16, 1.5)
    c = round_(hp(clip(59251, 1, 23), 200), 16, 1.5)
    return hp(even(a) * 0.8 + even(b) * 0.35 + even(c) * 0.5, 90)


@shot
def bell():
    return ends(snap(clean(clip(57070, 0.98, 10.5), 0.7)), 0.002, 3.0)


@loop
def siren():
    return round_(steady(clean(clip(262278, 1.0, 12.6), 0.3), 0.6), 9.5, 1.6)


def crowd(order, seed):
    """Forty people who are truly shouting, and then more of them."""
    r = np.random.default_rng(seed)
    long = 13
    mob = round_(steady(clip(316640)), long, 1.0)
    scared = [clip(150961, 0.7, 6.3), clip(150961, 1.2, 6.3, 0.93), clip(381895, 1.2, 4.9), clip(150961, 0.7, 6.0, 0.87)]
    x = np.zeros(long * R)
    for k in range(5):
        y = ends(even(scared[order[k % len(order)]]), 0.5, 0.9)
        i = int((k * 2.6 + r.uniform(0, 0.8)) * R)
        x[(i + np.arange(len(y))) % len(x)] += y
    return hp(even(mob) * 0.55 + even(steady(x, 2.0, 0.6)) * 0.8, 170)


@loop
def panic1():
    return crowd((0, 3, 2, 1), 1)


@loop
def panic2():
    return crowd((1, 0, 3, 0), 2)


def cry(n, a, b, rate=1.0):
    return ends(snap(hp(clip(n, a, b, rate), 150), 0.05), 0.01, 0.12)


@shot
def cry1():
    return cry(180341, 0.05, 1.0)


@shot
def cry2():
    return cry(180344, 0.02, 0.68, 0.95)


@shot
def cry3():
    return cry(163728, 0.1, 1.38)


@shot
def cry4():
    return cry(336537, 1.02, 1.75)


@shot
def cry5():
    return cry(30276, 0.8, 1.95)


@shot
def cry6():
    return cry(30277, 0.5, 1.55, 0.95)


@shot
def cry7():
    return cry(250935, 1.6, 3.1)


@shot
def cry8():
    return cry(250936, 0.9, 3.0, 1.04)


@loop
def feet():
    r = np.random.default_rng(6)
    long = 9
    x = np.zeros(long * R)
    for k in range(9):
        n, a, b = ((151226, 0.3, 10.6), (85560, 0.1, 7.9))[k % 2]
        y = ends(one(clean(hp(clip(n, a, b, r.uniform(0.86, 1.16)), 70))), 0.05, 0.05)
        i = r.integers(len(x))
        # never laid over itself
        y = y[: len(x)]
        x[(i + np.arange(len(y))) % len(x)] += y * r.uniform(0.4, 1.0)
    return x


def step(n, at, rate=1.0):
    """One shoe, once: the so-manieth that comes down in a recording."""
    x = hp(clip(n), 60)
    e = np.convolve(x**2, np.ones(480) / 480, "same")
    when, t = [], 0
    while t < len(x):
        k = t + int(np.argmax(e[t : t + int(0.22 * R)]))
        if e[k] > 0.12 * e.max():
            when.append(k)
        t = k + int(0.16 * R)
    k = when[at % len(when)]
    x = x[max(0, k - int(0.02 * R)) : k + int(0.14 * R)]
    if rate != 1.0:
        x = np.interp(np.arange(0, len(x) - 1, rate), np.arange(len(x)), x)
    return ends(x, 0.004, 0.07)


STEPS = [(138337, 1), (151226, 3), (85560, 4), (138340, 1), (151226, 9), (85560, 9)]
for k in range(6):

    def one_step(k=k):
        return step(*STEPS[k], 0.94 + 0.03 * k)

    one_step.__name__ = f"step{k + 1}"
    shot(one_step)


@shot
def shoe1():
    # somebody on the roof shifting their weight
    return ends(lay(0.8, (one(step(90336, 2, 0.85)), 0, 0.8), (one(step(90336, 5, 0.9)), 0.34, 0.45)), 0.004, 0.1)


@shot
def shoe2():
    return ends(step(90336, 7, 0.8), 0.004, 0.08)


@loop
def murmur():
    # people on the next roofs, too far off for words
    return ring(round_(steady(clip(60688, 0.5, 16.5), 2.0, 0.7), 13, 1.5), 900)


@loop
def engine1():
    return hp(round_(clip(147242, 0, None, 1.7), 5, 0.4), 35)


@loop
def engine2():
    return hp(round_(steady(clip(57939, 5, 19, 1.8)), 6, 0.4), 45)


@loop
def engine3():
    a = round_(steady(clip(36837, 1.4, 5.3, 2.0)), 5, 0.4)
    b = round_(steady(clip(94710, 1, 11, 1.9)), 5, 0.4)
    return squash(even(hp(a, 85), 0.35) + even(hp(b, 60), 0.25), 0.8)


def skid(n, a, b):
    x = hp(clip(n, a, b, 0.78), 330)
    # no single whistling note: rubber on a wet road is a good part hiss
    road = lp(hp(pink(len(x) / R + 0.1, n), 700), 3800)[: len(x)]
    e = np.sqrt(np.convolve(x**2, np.ones(2400) / 2400, "same"))
    return ends(even(lp(x, 2600)) + even(road * e) * 0.6, 0.04, 0.25)


@shot
def skid1():
    return skid(71741, 6.2, 8.0)


@shot
def skid2():
    return skid(76804, 7.45, 9.7)


@shot
def skid3():
    return skid(71740, 3.1, 5.0)


@shot
def horn1():
    return ends(hit(164627, 0.3, 1.75), 0.004, 0.1)


@shot
def horn2():
    return ends(hit(125520, 2.15, 4.35), 0.004, 0.1)


@shot
def horn3():
    return ends(hp(snap(clean(clip(73168, 0.0, 0.75))), 250), 0.004, 0.1)


@loop
def blare():
    return round_(steady(clip(164627, 0.45, 1.36, 0.92), 0.2), 3.0, 0.25)


@shot
def crash1():
    return ends(lay(2.4, (one(snap(clean(clip(20791, 1.55, 3.2)))), 0, 0.9), (one(hit(121678, 1.55, 2.9, 0.75)), 0, 0.7), (one(hit(118515, 0.02, 0.9, 0.9)), 0, 0.6)), 0.001, 0.6)


@shot
def crash2():
    return ends(lay(2.6, (one(hit(339369, 0.33, 2.4, 0.85)), 0, 0.8), (one(snap(clean(clip(188396, 1.45, 3.0, 0.6)))), 0.02, 0.5), (one(hit(54850, 1.38, 2.2, 0.7)), 0, 0.8), (one(hit(118515, 0.02, 0.9, 0.7)), 0.02, 0.5)), 0.001, 0.8)


@shot
def crash3():
    return ends(lay(2.6, (one(hit(121685, 0.05, 1.6, 0.8)), 0, 0.7), (one(hit(48980, 0.0, 1.1, 0.8)), 0, 0.8), (one(snap(clean(clip(60643, 1.75, 3.7, 0.8)))), 0.05, 0.5), (one(hit(54850, 0.05, 0.9, 0.6)), 0, 0.6)), 0.001, 0.6)


@shot
def crash4():
    return ends(hit(121684, 0.02, 0.75, 0.9), 0.001, 0.2)


@shot
def glass1():
    return ends(snap(clean(clip(126877, 0.13, 1.5))), 0.001, 0.4)


@shot
def glass2():
    return ends(lay(3.4, (one(snap(clean(clip(115916, 3.88, 6.2)))), 0, 0.9), (one(snap(clean(clip(216748, 0.3, 3.2, 0.9)))), 0.05, 0.7)), 0.001, 0.8)


@shot
def glass3():
    return ends(lay(1.6, (one(hit(41348, 0, 1.0)), 0, 0.8), (one(hit(145558, 0.6, 1.55, 0.9)), 0.08, 0.6)), 0.001, 0.4)


def split(parts, seed):
    """Beams going: fences and boughs, slowed to the size of a house."""
    r = np.random.default_rng(seed)
    p = [(one(clip(n, a, b, rate)), at, much) for n, a, b, rate, at, much in parts]
    p.append((one(fade(clip(212594, 0.02, 2.0, 0.6), 0.2)), r.uniform(0.0, 0.1), 0.45))
    return ends(lay(2.8, *p), 0.002, 0.7)


@shot
def split1():
    return split([(352181, 3.45, 4.8, 0.6, 0, 0.9), (183450, 0.1, 1.0, 0.5, 0.1, 0.6)], 1)


@shot
def split2():
    return split([(352186, 1.5, 3.4, 0.62, 0, 0.9), (96167, 0.2, 1.2, 0.5, 0.2, 0.6)], 2)


@shot
def split3():
    return split([(352207, 0.2, 2.4, 0.55, 0, 0.8), (354099, 0.2, 1.4, 0.5, 0.3, 0.6)], 3)


@shot
def split4():
    return split([(352197, 1.5, 2.8, 0.55, 0, 0.9), (89391, 0.0, 1.0, 0.5, 0.15, 0.6)], 4)


def collapse(seed, parts):
    p = [(one(clip(n, a, b, rate)), at, much) for n, a, b, rate, at, much in parts]
    p.append((one(stones(3.8, seed, 40)), 0.2, 0.6))
    p.append((one(clip(37299, 4.6, 8.5, 0.8)), 0.0, 0.5))
    return ends(lay(4.6, *p), 0.01, 1.6)


@shot
def fall1():
    return collapse(41, [(258042, 0.1, 2.2, 0.5, 0.1, 0.7), (352186, 1.5, 3.4, 0.45, 0, 0.7), (89391, 0, 1.4, 0.5, 0.9, 0.5)])


@shot
def fall2():
    return collapse(42, [(258042, 0.6, 2.2, 0.42, 0.0, 0.7), (352181, 3.4, 5.0, 0.45, 0.2, 0.7), (216748, 0.3, 3.2, 0.7, 0.5, 0.3)])


@loop
def after():
    return round_(hp(clip(59251, 0.5, 23.8), 120), 18, 2.0)


# the menu
def blip(notes, long):
    t = np.arange(int(long * R)) / R
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / d) for f, a, d in notes)
    return ends(x, 0.002, long * 0.5)


@shot
def move():
    return blip(((620, 1, 0.012), (1240, 0.3, 0.008)), 0.08)


@shot
def choose():
    return blip(((330, 1, 0.045), (495, 0.7, 0.05), (990, 0.2, 0.02)), 0.25)


# ------------------------------------------------------------------ all of them
def finish(x, goes_on):
    """Loops all to one level, and what happens once as loud at its loudest."""
    if goes_on:
        x = even(x, 0.17)
        k = 0.97
        # the odd peak bends rather than clips
        x = np.where(np.abs(x) > 0.7, np.sign(x) * (0.7 + (k - 0.7) * np.tanh((np.abs(x) - 0.7) / (k - 0.7))), x)
        return x
    # 0.32 at its loudest, unless a sharp peak would go over
    x = one(x, 0.32)
    peak = np.abs(x).max()
    if peak > 0.97:
        s = 0.55
        x = np.where(np.abs(x) > s, np.sign(x) * (s + (0.97 - s) * np.tanh((np.abs(x) - s) / (0.97 - s))), x)
    # nothing after it's too quiet to hear
    e = np.abs(x) > 10 ** (-62 / 20)
    return ends(x[: min(len(x), len(x) - np.argmax(e[::-1]) + 480)], 0.0005, 0.02)


def write(name, x):
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{name}.ogg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(R), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-c:a", "libvorbis", "-q:a", "5", str(f)], input=x.astype(np.float32).tobytes(), check=True)


def credits():
    """Whose recordings they are, for the game and for the folder."""
    who = json.loads((HERE / "sources.json").read_text())
    rows = sorted(used, key=lambda n: (who[str(n)]["by"].lower(), n))
    out = [
        "# Where the sounds come from",
        "",
        "Made by `tools/sound/make.py` from recordings shared on [Freesound](https://freesound.org), as collected in [FSD50K](https://zenodo.org/record/4060432) (Fonseca et al., 2020). All of them were cut, filtered, slowed down or mixed with others. `whine`, `wind`, `move` and `choose` are mostly or wholly made from numbers.",
        "",
        "| By | Recording | License | In |",
        "|---|---|---|---|",
    ]
    for n in rows:
        w = who[str(n)]
        lic = "[CC0](https://creativecommons.org/publicdomain/zero/1.0/)" if w["free"] else "[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)"
        title = w["title"].replace("|", "/")
        out.append(f"| {w['by']} | [{title}](https://freesound.org/s/{n}/) | {lic} | {', '.join(sorted(used[n]))} |")
    (OUT / "SOURCES.md").write_text("\n".join(out) + "\n")
    names = sorted({who[str(n)]["by"] for n in used if not who[str(n)]["free"]}, key=str.lower)
    print(len(used), "recordings; to credit:", ", ".join(names))


def main():
    global making
    only = sys.argv[2:]
    total = 0
    for name, (f, goes_on) in SOUNDS.items():
        if only and name not in only:
            continue
        making = name
        x = finish(f(), goes_on)
        assert np.isfinite(x).all(), name
        write(name, x)
        total += len(x) / R
        print(f"{name:10} {len(x) / R:5.1f} s  peak {np.abs(x).max():.2f}  level {level(x):.3f}{'  loop' if goes_on else ''}")
    print(f"{total:.0f} s in all")
    if not only:
        credits()


main()
