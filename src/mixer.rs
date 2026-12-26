//! The mixing desk: every sound the game makes put together, 48000 times a
//! second. It knows nothing of the game; `sound.rs` says what is heard, from
//! which side and how muffled. The speakers and a film's sound file are both
//! filled by the same `Mixer`, so a take sounds just as it plays.

use std::sync::{Arc, Mutex};

pub const RATE: u32 = 48_000;
/// What the desk listens to `sound.rs` between, in samples: 5 ms.
const BLOCK: usize = 240;
const R: f32 = RATE as f32;

/// A recording, in one channel.
pub struct Clip {
    pub samples: Vec<i16>,
    /// Its own samples to one of ours.
    pub step: f32,
}

/// How a sound reaches the ears.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Heard {
    pub left: f32,
    pub right: f32,
    /// Nothing above this gets here, in hertz.
    pub dull: f32,
    /// How much of it comes back off the walls.
    pub echo: f32,
}

/// Something that goes on until it's left out.
#[derive(Clone, Copy)]
pub struct Loop {
    /// Which one it is, from one frame to the next.
    pub key: u64,
    pub clip: usize,
    pub heard: Heard,
    pub rate: f32,
}

/// Something that happens once, after so many seconds.
#[derive(Clone, Copy)]
pub struct Once {
    pub clip: usize,
    pub heard: Heard,
    pub rate: f32,
    pub wait: f32,
    /// The menu's own, which sounds while everything else is held.
    pub menu: bool,
}

/// What `sound.rs` hands over each frame.
#[derive(Default)]
pub struct Desk {
    pub clips: Vec<Option<Arc<Clip>>>,
    pub loops: Vec<Loop>,
    pub fresh: bool,
    pub shots: Vec<Once>,
    /// Which walls are round about: the canyon's or the street's.
    pub street: bool,
    pub volume: f32,
    /// Paused: what's sounding stops where it is.
    pub held: bool,
    /// Stop everything at once, for a new flight.
    pub hush: bool,
    /// A hard cut: everything stops dead, echoes too.
    pub cut: bool,
}

struct Voice {
    key: Option<u64>,
    clip: Arc<Clip>,
    at: f64,
    rate: f32,
    to_rate: f32,
    now: Heard,
    to: Heard,
    /// Samples still to wait.
    wait: u32,
    low: [f32; 2],
    street: bool,
    menu: bool,
    ending: bool,
    /// Ending at a hard cut.
    cut: bool,
}

/// Four samples round a place, joined smoothly.
fn read(c: &[i16], at: f64, round: bool) -> f32 {
    let i = at as usize;
    let f = (at - i as f64) as f32;
    let n = c.len();
    let get = |k: usize| if k < n { c[k] as f32 } else if round { c[(k - n) % n] as f32 } else { 0.0 };
    let (a, b, d, e) = (if i > 0 { c[(i - 1).min(n - 1)] as f32 } else if round { c[n - 1] as f32 } else { 0.0 }, get(i), get(i + 1), get(i + 2));
    let (m, k) = ((d - a) * 0.5, (e - b) * 0.5);
    let g = b - d;
    (((2.0 * g + m + k) * f - 3.0 * g - 2.0 * m - k) * f + m) * f + b
}

/// Sound going round between walls: eight ways round of different lengths,
/// each losing a little and the high notes first, and a few plain echoes.
struct Walls {
    lines: [Vec<f32>; 8],
    at: [usize; 8],
    back: [f32; 8],
    low: [f32; 8],
    soft: f32,
    /// Echoes: how late, how loud, and which side.
    slaps: &'static [(f32, f32, f32)],
    came: Vec<f32>,
    now: usize,
    slap_low: [f32; 2],
    before: usize,
}

impl Walls {
    fn new(ways: [f32; 8], lasts: f32, soft: f32, before: f32, slaps: &'static [(f32, f32, f32)]) -> Walls {
        let long = ways.map(|w| (w * R) as usize | 1);
        Walls {
            lines: long.map(|n| vec![0.0; n]),
            at: [0; 8],
            // each trip loses what it should for all of it to be gone together
            back: ways.map(|w| 10f32.powf(-3.0 * w / lasts)),
            low: [0.0; 8],
            soft: 1.0 - (-std::f32::consts::TAU * soft / R).exp(),
            slaps,
            came: vec![0.0; (1.6 * R) as usize],
            now: 0,
            slap_low: [0.0; 2],
            before: (before * R) as usize,
        }
    }

    fn empty(&mut self) {
        self.lines.iter_mut().for_each(|l| l.fill(0.0));
        self.came.fill(0.0);
        self.low = [0.0; 8];
        self.slap_low = [0.0; 2];
    }

    fn step(&mut self, x: f32) -> [f32; 2] {
        let n = self.came.len();
        self.came[self.now] = x;
        let ago = |s: usize| self.came[(self.now + n - s) % n];
        let mut out = [0.0f32; 2];
        for &(late, loud, side) in self.slaps {
            let v = ago((late * R) as usize) * loud;
            out[0] += v * (1.0 - side).min(1.0);
            out[1] += v * (1.0 + side).min(1.0);
        }
        // off rock, not glass
        for (l, o) in self.slap_low.iter_mut().zip(&mut out) {
            *l += (*o - *l) * self.soft;
            *o = *l;
        }
        let x = ago(self.before);
        self.now = (self.now + 1) % n;
        let mut v = [0.0f32; 8];
        for k in 0..8 {
            let got = self.lines[k][self.at[k]];
            self.low[k] += (got - self.low[k]) * self.soft;
            v[k] = self.low[k] * self.back[k];
        }
        out[0] += (v[0] + v[2] - v[4] + v[6]) * 0.5;
        out[1] += (v[1] - v[3] + v[5] + v[7]) * 0.5;
        // every way feeds every other
        for half in [4, 2, 1] {
            for i in (0..8).filter(|i| i & half == 0) {
                let (a, b) = (v[i], v[i + half]);
                (v[i], v[i + half]) = ((a + b) * std::f32::consts::FRAC_1_SQRT_2, (a - b) * std::f32::consts::FRAC_1_SQRT_2);
            }
        }
        for k in 0..8 {
            self.lines[k][self.at[k]] = v[k] + x * if k % 3 == 1 { -0.35 } else { 0.35 };
            self.at[k] = (self.at[k] + 1) % self.lines[k].len();
        }
        out
    }
}

/// Keeps the loudest moments whole: it hears them 5 ms early and leans on the
/// level just enough.
struct Limiter {
    late: Vec<[f32; 2]>,
    need: Vec<f32>,
    at: usize,
    gain: f32,
}

/// Under 0.89 (-1 dB) with room for what a converter makes between samples.
const CEILING: f32 = 0.82;
/// Over this the level is leaned on gently, as a film's mix is.
const KNEE: f32 = 0.5;

impl Limiter {
    fn step(&mut self, x: [f32; 2], slow: &mut f32) -> [f32; 2] {
        // a slow hand on the level first
        let loud = x[0].abs().max(x[1].abs());
        *slow += (loud - *slow) * if loud > *slow { 0.0006 } else { 0.000_03 };
        let ease = if *slow > KNEE { (KNEE / *slow).powf(0.4) } else { 1.0 };
        let x = [x[0] * ease, x[1] * ease];
        let n = self.late.len();
        let peak = x[0].abs().max(x[1].abs());
        let out = self.late[self.at];
        self.late[self.at] = x;
        self.need[self.at] = if peak > CEILING { CEILING / peak } else { 1.0 };
        self.at = (self.at + 1) % n;
        // down by the time the loud one comes out, back up slowly
        let need = self.need.iter().copied().fold(1.0, f32::min);
        self.gain += (need - self.gain) * if need < self.gain { 5.0 / n as f32 } else { 0.0002 };
        out.map(|v| (v * self.gain).clamp(-0.97, 0.97))
    }
}

pub struct Mixer {
    desk: Arc<Mutex<Desk>>,
    voices: Vec<Voice>,
    canyon: Walls,
    street: Walls,
    limiter: Limiter,
    slow: f32,
    rumble: [[f32; 2]; 2],
    /// How much of the echoes is let out, and whether they're being stopped.
    echoes: f32,
    choke: bool,
    volume: f32,
    to_volume: f32,
    held: bool,
    /// 1 when playing, 0 once it's held, never at once.
    open: f32,
    out: [f32; BLOCK * 2],
    next: usize,
}

impl Mixer {
    pub fn new(desk: Arc<Mutex<Desk>>) -> Mixer {
        Mixer {
            desk,
            voices: vec![],
            // rock walls a few hundred metres apart, and shop fronts
            canyon: Walls::new([0.0971, 0.1163, 0.1327, 0.1511, 0.1733, 0.1931, 0.2179, 0.2411], 4.6, 1900.0, 0.11, &[(0.31, 0.42, -0.7), (0.52, 0.36, 0.8), (0.87, 0.24, -0.4), (1.31, 0.15, 0.6)]),
            street: Walls::new([0.0197, 0.0233, 0.0271, 0.0307, 0.0353, 0.0397, 0.0439, 0.0499], 1.25, 3600.0, 0.012, &[(0.058, 0.30, -0.9), (0.071, 0.28, 0.9), (0.133, 0.16, 0.5), (0.162, 0.14, -0.5)]),
            limiter: Limiter { late: vec![[0.0; 2]; 256], need: vec![1.0; 256], at: 0, gain: 1.0 },
            slow: 0.0,
            rumble: [[0.0; 2]; 2],
            echoes: 1.0,
            choke: false,
            volume: 0.0,
            to_volume: 1.0,
            held: false,
            open: 1.0,
            out: [0.0; BLOCK * 2],
            next: BLOCK * 2,
        }
    }

    /// Takes in what `sound.rs` last said, if it isn't busy saying more.
    fn listen(&mut self) {
        let desk = self.desk.clone();
        let Ok(mut d) = desk.try_lock() else { return };
        (self.to_volume, self.held) = (d.volume, d.held);
        if std::mem::take(&mut d.hush) {
            self.voices.iter_mut().for_each(|v| v.ending = true);
        }
        if std::mem::take(&mut d.cut) {
            self.voices.iter_mut().filter(|v| !v.menu).for_each(|v| (v.ending, v.cut) = (true, true));
            self.choke = true;
        }
        let street = d.street;
        for s in std::mem::take(&mut d.shots) {
            if let Some(Some(clip)) = d.clips.get(s.clip) {
                self.voices.push(Voice { key: None, clip: clip.clone(), at: 0.0, rate: s.rate, to_rate: s.rate, now: s.heard, to: s.heard, wait: (s.wait.max(0.0) * R) as u32, low: [0.0; 2], street, menu: s.menu, ending: false, cut: false });
            }
        }
        // too many at once is only noise: the quietest go
        while self.voices.iter().filter(|v| v.key.is_none()).count() > 48 {
            let quiet = |v: &Voice| if v.key.is_some() { f32::MAX } else { v.to.left + v.to.right };
            let k = (0..self.voices.len()).min_by(|&a, &b| quiet(&self.voices[a]).total_cmp(&quiet(&self.voices[b]))).unwrap();
            self.voices.swap_remove(k);
        }
        if !std::mem::take(&mut d.fresh) {
            return;
        }
        for v in &mut self.voices {
            if let Some(k) = v.key {
                v.ending |= !d.loops.iter().any(|l| l.key == k);
            }
        }
        for l in &d.loops {
            match self.voices.iter_mut().find(|v| v.key == Some(l.key) && !v.ending) {
                Some(v) => (v.to, v.to_rate) = (l.heard, l.rate),
                None => {
                    if let Some(Some(clip)) = d.clips.get(l.clip) {
                        // each starts somewhere of its own, so two of the
                        // same never sound as one
                        let at = (l.key.wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 40) as f64 / (1u64 << 24) as f64 * clip.samples.len() as f64;
                        self.voices.push(Voice { key: Some(l.key), clip: clip.clone(), at, rate: l.rate, to_rate: l.rate, now: Heard { left: 0.0, right: 0.0, ..l.heard }, to: l.heard, wait: 0, low: [0.0; 2], street, menu: false, ending: false, cut: false });
                    }
                }
            }
        }
    }

    fn block(&mut self) {
        self.listen();
        self.out.fill(0.0);
        self.next = 0;
        let (open, dt) = (if self.held { 0.0 } else { 1.0 }, BLOCK as f32 / R);
        let still = self.held && self.open < 1e-3;
        if still && !self.voices.iter().any(|v| v.menu) {
            return;
        }
        let mut menu = [0.0f32; BLOCK * 2];
        let (mut canyon, mut street) = ([0.0f32; BLOCK], [0.0f32; BLOCK]);
        // levels go where they're sent in about 40 ms, so nothing clicks
        let ease = 1.0 - (-dt / 0.04).exp();
        for v in self.voices.iter_mut().filter(|v| v.menu || !still) {
            let was = v.now;
            let to = if v.ending { Heard { left: 0.0, right: 0.0, echo: 0.0, ..v.to } } else { v.to };
            let slow = if v.cut { 1.0 - (-dt / 0.012).exp() } else if v.ending { 1.0 - (-dt / 0.15).exp() } else { ease };
            v.now = Heard { left: was.left + (to.left - was.left) * slow, right: was.right + (to.right - was.right) * slow, dull: was.dull + (to.dull - was.dull) * ease, echo: was.echo + (to.echo - was.echo) * slow };
            v.rate += (v.to_rate - v.rate) * ease;
            let soft = 1.0 - (-std::f32::consts::TAU * v.now.dull.clamp(20.0, 20_000.0) / R).exp();
            let bus = if v.street { &mut street } else { &mut canyon };
            let out = if v.menu { &mut menu } else { &mut self.out };
            let (step, n, round) = ((v.rate * v.clip.step) as f64, v.clip.samples.len() as f64, v.key.is_some());
            for i in 0..BLOCK {
                if v.wait > 0 {
                    v.wait -= 1;
                    continue;
                }
                if v.at >= n {
                    if !round {
                        break;
                    }
                    v.at -= n;
                }
                let s = read(&v.clip.samples, v.at, round) * (1.0 / 32768.0);
                v.at += step;
                v.low[0] += (s - v.low[0]) * soft;
                v.low[1] += (v.low[0] - v.low[1]) * soft;
                let (s, f) = (v.low[1], i as f32 / BLOCK as f32);
                out[i * 2] += s * (was.left + (v.now.left - was.left) * f);
                out[i * 2 + 1] += s * (was.right + (v.now.right - was.right) * f);
                bus[i] += s * (was.left + was.right) * 0.5 * v.now.echo;
            }
        }
        self.voices.retain(|v| if v.key.is_some() { !v.ending || v.now.left + v.now.right > 1e-5 } else { v.at < v.clip.samples.len() as f64 && (!v.ending || v.now.left + v.now.right > 1e-5) });
        if self.choke && self.echoes < 1e-3 {
            self.choke = false;
            self.canyon.empty();
            self.street.empty();
        }
        for i in 0..BLOCK {
            let (a, b) = if still { Default::default() } else { (self.canyon.step(canyon[i]), self.street.step(street[i])) };
            self.echoes += (if self.choke { 0.0 } else { 1.0 } - self.echoes) * 0.002;
            self.open += (open - self.open) * 0.0004;
            self.volume += (self.to_volume - self.volume) * 0.0005;
            let mut x = [0, 1].map(|s| (self.out[i * 2 + s] + (a[s] + b[s]) * self.echoes) * self.open + menu[i * 2 + s]);
            // nothing under what speakers can move
            for r in &mut self.rumble {
                for (r, x) in r.iter_mut().zip(&mut x) {
                    *r += (*x - *r) * 0.0025;
                    *x -= *r;
                }
            }
            let y = self.limiter.step(x, &mut self.slow);
            self.out[i * 2] = y[0] * self.volume;
            self.out[i * 2 + 1] = y[1] * self.volume;
        }
    }

    /// The next sample, left and right in turn.
    pub fn sample(&mut self) -> f32 {
        if self.next >= self.out.len() {
            self.block();
        }
        self.next += 1;
        self.out[self.next - 1]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tone(hz: f32) -> Arc<Clip> {
        Arc::new(Clip { samples: (0..RATE).map(|i| ((i as f32 / R * hz * std::f32::consts::TAU).sin() * 20_000.0) as i16).collect(), step: 1.0 })
    }

    fn mixer(clips: Vec<Arc<Clip>>) -> (Mixer, Arc<Mutex<Desk>>) {
        let desk = Arc::new(Mutex::new(Desk { clips: clips.into_iter().map(Some).collect(), volume: 1.0, ..Default::default() }));
        (Mixer::new(desk.clone()), desk)
    }

    fn run(m: &mut Mixer, seconds: f32) -> Vec<[f32; 2]> {
        (0..(seconds * R) as usize).map(|_| [m.sample(), m.sample()]).collect()
    }

    fn level(x: &[[f32; 2]], side: usize) -> f32 {
        (x.iter().map(|s| s[side] * s[side]).sum::<f32>() / x.len() as f32).sqrt()
    }

    const PLAIN: Heard = Heard { left: 0.3, right: 0.3, dull: 20_000.0, echo: 0.0 };

    #[test]
    fn a_loop_goes_on_until_it_is_left_out() {
        let (mut m, desk) = mixer(vec![tone(441.0)]);
        let one = Loop { key: 7, clip: 0, heard: Heard { left: 0.4, right: 0.1, ..PLAIN }, rate: 1.0 };
        (desk.lock().unwrap().loops, desk.lock().unwrap().fresh) = (vec![one], true);
        let x = run(&mut m, 2.5);
        let late = &x[(1.2 * R) as usize..];
        assert!(level(late, 0) > 3.0 * level(late, 1) && level(late, 1) > 0.01);
        // no clicks, at its own end or anywhere
        assert!(x.windows(2).all(|w| (w[1][0] - w[0][0]).abs() < 0.03));
        (desk.lock().unwrap().loops, desk.lock().unwrap().fresh) = (vec![], true);
        run(&mut m, 3.0);
        assert!(m.voices.is_empty() && level(&run(&mut m, 0.2), 0) < 1e-4);
    }

    #[test]
    fn far_things_are_late_dull_and_come_back() {
        let (mut m, desk) = mixer(vec![tone(3000.0)]);
        desk.lock().unwrap().shots.push(Once { clip: 0, heard: PLAIN, rate: 1.0, wait: 0.5, menu: false });
        let x = run(&mut m, 1.4);
        assert!(level(&x[..(0.45 * R) as usize], 0) < 1e-6 && level(&x[(0.6 * R) as usize..], 0) > 0.05);
        let (mut m, desk) = mixer(vec![tone(3000.0)]);
        desk.lock().unwrap().shots.push(Once { clip: 0, heard: Heard { dull: 500.0, ..PLAIN }, rate: 1.0, wait: 0.5, menu: false });
        assert!(level(&run(&mut m, 1.4)[(0.6 * R) as usize..], 0) < 0.2 * level(&x[(0.6 * R) as usize..], 0));
        // the canyon answers, then dies away
        let (mut m, desk) = mixer(vec![tone(300.0)]);
        desk.lock().unwrap().shots.push(Once { clip: 0, heard: Heard { echo: 0.5, ..PLAIN }, rate: 1.0, wait: 0.0, menu: false });
        let x = run(&mut m, 9.0);
        let at = |s: f32| level(&x[(s * R) as usize..((s + 0.4) * R) as usize], 0);
        assert!(at(1.3) > 1e-3 && at(1.3) > 2.0 * at(4.0) && at(8.5) < 1e-4, "{} {} {}", at(1.3), at(4.0), at(8.5));
    }

    #[test]
    fn it_never_goes_over() {
        let (mut m, desk) = mixer(vec![tone(90.0), tone(777.0)]);
        for k in 0..40 {
            desk.lock().unwrap().shots.push(Once { clip: k % 2, heard: Heard { left: 1.0, right: 1.0, dull: 20_000.0, echo: 0.6 }, rate: 1.0 + k as f32 * 0.01, wait: 0.3, menu: false });
        }
        let x = run(&mut m, 3.0);
        assert!(x.iter().flatten().all(|v| v.is_finite() && v.abs() <= 0.97));
        // and it isn't squared off against the top
        assert!(x.iter().filter(|s| s[0].abs() > 0.96).count() < 50);
    }

    #[test]
    fn pausing_holds_it() {
        let (mut m, desk) = mixer(vec![tone(500.0)]);
        desk.lock().unwrap().shots.push(Once { clip: 0, heard: PLAIN, rate: 1.0, wait: 0.0, menu: false });
        run(&mut m, 0.3);
        desk.lock().unwrap().held = true;
        let x = run(&mut m, 2.0);
        assert!(level(&x[(1.0 * R) as usize..], 0) < 1e-3);
        desk.lock().unwrap().held = false;
        assert!(level(&run(&mut m, 0.4), 0) > 0.05, "it goes on from where it was");
    }
}
