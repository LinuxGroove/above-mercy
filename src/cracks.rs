//! What's happening to the dam, with nothing drawn: cracks that grow the way
//! concrete gives, water that finds them, and what grout does about it.
//! Places on the face are metres round it (u) and up it (z).

use bevy::math::Vec2;
use bevy::prelude::Resource;
use std::cmp::Reverse;
use std::collections::BinaryHeap;

/// The face, in metres: 62 degrees either side at 215 m, from under the river
/// to the road.
pub const HALF: f32 = 232.652;
pub const TOP: f32 = 210.0;
pub const TALL: f32 = 224.0;
/// The damage map's size.
pub const MAP: (usize, usize) = (4096, 2048);
/// How far from a crack the map still knows about it.
pub const REACH: f32 = 2.0;
/// The widest a crack gets, as the map keeps it.
pub const WIDEST: f32 = 0.8;
/// The wet map's size.
pub const WET: (usize, usize) = (1024, 512);
const CELL: f32 = 0.3;

/// The dam's thickness at a height.
pub fn thick(z: f32) -> f32 {
    13.7 + 128.0 * ((TOP - z) / TOP).clamp(0.0, 1.1).powf(1.55)
}

/// A spot on the face in the game's world, and the way it faces.
pub fn face(p: Vec2) -> (bevy::math::Vec3, bevy::math::Vec3) {
    use bevy::math::Vec3;
    let phi = p.x / 215.0;
    let r = 260.0 - thick(p.y);
    let dr = thick(p.y + 0.5) - thick(p.y - 0.5);
    (Vec3::new(260.0 - r * phi.cos(), p.y, -r * phi.sin()), Vec3::new(phi.cos(), -dr, phi.sin()).normalize())
}

/// The spot on the face nearest a place, and how far out from it that is.
pub fn on_face(p: bevy::math::Vec3) -> (Vec2, f32) {
    let phi = (-p.z).atan2(260.0 - p.x);
    let mut z = p.y;
    let r = (260.0 - p.x).hypot(p.z);
    // the face leans, so its nearest spot isn't level with the place
    for _ in 0..8 {
        let slope = thick(z - 0.5) - thick(z + 0.5);
        z += ((p.y - z) + (r - 260.0 + thick(z)) * slope) / (1.0 + slope * slope);
    }
    let (q, n) = face(Vec2::new(phi * 215.0, z));
    (Vec2::new(phi * 215.0, z), (p - q).dot(n))
}

/// Small steady dice.
#[derive(Clone)]
pub struct Dice(u64);
impl Dice {
    pub fn new(seed: u64) -> Dice {
        Dice(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0xD1B5_4A32_D192_ED03)
    }
    pub fn f(&mut self) -> f32 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((z ^ (z >> 31)) >> 40) as f32 / (1u64 << 24) as f32
    }
    pub fn range(&mut self, a: f32, b: f32) -> f32 {
        a + (b - a) * self.f()
    }
    pub fn normal(&mut self) -> f32 {
        (-2.0 * self.f().max(1e-7).ln()).sqrt() * (std::f32::consts::TAU * self.f()).cos()
    }
}

pub struct Crack {
    /// Its path, and how far along each point is.
    pub path: Vec<Vec2>,
    pub along: Vec<f32>,
    /// How unevenly it opens, point by point.
    open: Vec<f32>,
    /// How far it's got and how wide it has opened.
    pub reach: f32,
    pub width: f32,
    /// How fast it runs and how wide it could get.
    pace: f32,
    widest: f32,
    depth: u8,
    /// Grout packed into it, point by point, 0 to 1.
    pub grout: Vec<f32>,
    /// Where its branches start: how far along, and where they head.
    forks: Vec<(f32, Vec2)>,
    /// How far and how wide it was when it was last drawn.
    drawn: (f32, f32),
}

impl Crack {
    pub fn length(&self) -> f32 {
        *self.along.last().unwrap_or(&0.0)
    }
    /// Whether it began by itself, rather than off another.
    pub fn first(&self) -> bool {
        self.depth == 0
    }
    /// How wide it is at a point, in metres.
    pub fn wide(&self, i: usize) -> f32 {
        let s = self.along[i];
        if s > self.reach {
            return 0.0;
        }
        // thin at the running end, and at the end it started from when it's a first crack
        let tip = ((self.reach - s) / (self.length() * 0.45 + 4.0)).clamp(0.0, 1.0).powf(0.6);
        let root = if self.depth == 0 { ((s + 1.0) / (self.length() * 0.2)).clamp(0.0, 1.0).powf(0.6) } else { 1.0 };
        self.width * tip * root * self.open[i]
    }
    /// How much of it is still open.
    pub fn loose(&self) -> f32 {
        let n = self.along.partition_point(|&s| s <= self.reach).max(1);
        self.grout[..n].iter().filter(|&&g| g < 0.6).count() as f32 / n as f32
    }
}

/// Water coming through at one spot.
#[derive(Clone, Copy)]
pub struct Leak {
    pub at: Vec2,
    pub crack: usize,
    pub point: usize,
    /// 0 to about 1.4: a weep to a burst.
    pub power: f32,
    pub full: f32,
    pub age: f32,
    pub seed: u32,
}

/// A piece of the damage map that changed, to send to the graphics card.
pub struct Patch {
    pub x: u32,
    pub y: u32,
    pub w: u32,
    pub h: u32,
    pub data: Vec<u8>,
}

#[derive(Resource)]
pub struct Wall {
    give: Vec<f32>,
    size: (usize, usize),
    /// Where the face isn't buried in the canyon's rock.
    bare: Vec<bool>,
    pub cracks: Vec<Crack>,
    pub leaks: Vec<Leak>,
    dice: Dice,
    pub time: f32,
    next: f32,
    /// How much the dam has left, out of 100.
    pub strength: f32,
    /// The damage map: how near, how wide, how grouted, unused.
    pub map: Vec<[u8; 4]>,
    pub wet: Vec<u8>,
    flow: Vec<f32>,
    pub patches: Vec<Patch>,
    wet_due: f32,
    pub wet_new: bool,
}

impl Wall {
    pub fn new(seed: u64) -> Wall {
        let im = crate::load::picture("bake/dam_give.png").to_luma8();
        let size = (im.width() as usize, im.height() as usize);
        let light = crate::load::bytes("bake/dam_light.rgba");
        let mut w = Wall {
            give: im.as_raw().iter().map(|&v| 0.25 + v as f32 / 255.0 * 4.0).collect(),
            size,
            bare: light.chunks_exact(4).map(|c| c[3] > 70).collect(),
            cracks: vec![],
            leaks: vec![],
            dice: Dice::new(seed),
            time: 0.0,
            next: 2.0,
            strength: 100.0,
            map: vec![[255, 0, 0, 0]; MAP.0 * MAP.1],
            wet: vec![0; WET.0 * WET.1],
            flow: vec![0.0; WET.0 * WET.1],
            patches: vec![],
            wet_due: 0.0,
            wet_new: false,
        };
        w.next = w.dice.range(1.0, 3.0);
        w
    }

    /// The dam as good as new, for another go.
    pub fn again(&mut self, seed: u64) {
        (self.cracks, self.leaks) = (vec![], vec![]);
        (self.dice, self.time, self.strength) = (Dice::new(seed), 0.0, 100.0);
        self.next = self.dice.range(1.0, 3.0);
        self.map.fill([255, 0, 0, 0]);
        self.wet.fill(0);
        self.flow.fill(0.0);
        (self.wet_due, self.wet_new) = (0.0, true);
        self.patches = vec![Patch { x: 0, y: 0, w: MAP.0 as u32, h: MAP.1 as u32, data: self.map.as_flattened().to_vec() }];
    }

    /// Whether a spot on the face is out in the open, not behind the rock.
    pub fn is_bare(&self, p: Vec2) -> bool {
        let (x, y) = ((p.x + HALF) / (2.0 * HALF) * 512.0, (TOP - p.y) / TALL * 256.0);
        x >= 0.0 && y >= 0.0 && x < 512.0 && y < 256.0 && self.bare[y as usize * 512 + x as usize]
    }

    fn cell(&self, p: Vec2) -> (usize, usize) {
        let x = ((p.x + HALF) / CELL).clamp(1.0, self.size.0 as f32 - 2.0) as usize;
        let y = ((TOP - p.y) / CELL).clamp(1.0, self.size.1 as f32 - 2.0) as usize;
        (x, y)
    }

    /// The way concrete would crack from one spot to another: the cheapest
    /// path through how strong it is, then broken up finer than that map.
    fn path(&mut self, a: Vec2, b: Vec2) -> Vec<Vec2> {
        let (sa, sb) = (self.cell(a), self.cell(b));
        let pad = 40;
        let (x0, x1) = (sa.0.min(sb.0).saturating_sub(pad), (sa.0.max(sb.0) + pad).min(self.size.0 - 1));
        let (y0, y1) = (sa.1.min(sb.1).saturating_sub(pad), (sa.1.max(sb.1) + pad).min(self.size.1 - 1));
        let (w, h) = (x1 - x0 + 1, y1 - y0 + 1);
        let at = |x: usize, y: usize| (y - y0) * w + x - x0;
        let mut best = vec![f32::MAX; w * h];
        let mut from = vec![u32::MAX; w * h];
        let mut heap = BinaryHeap::new();
        let left = |x: usize, y: usize| ((x as f32 - sb.0 as f32).hypot(y as f32 - sb.1 as f32)) * 0.26;
        best[at(sa.0, sa.1)] = 0.0;
        heap.push(Reverse(((left(sa.0, sa.1) * 1000.0) as u64, sa.0, sa.1)));
        while let Some(Reverse((_, x, y))) = heap.pop() {
            if (x, y) == sb {
                break;
            }
            let d = best[at(x, y)];
            for (dx, dy) in [(-1i32, 0i32), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)] {
                let (nx, ny) = (x as i32 + dx, y as i32 + dy);
                if nx < x0 as i32 || ny < y0 as i32 || nx > x1 as i32 || ny > y1 as i32 {
                    continue;
                }
                let (nx, ny) = (nx as usize, ny as usize);
                let step = if dx != 0 && dy != 0 { 1.414 } else { 1.0 };
                let c = d + step * 0.5 * (self.give[y * self.size.0 + x] + self.give[ny * self.size.0 + nx]);
                if c < best[at(nx, ny)] {
                    best[at(nx, ny)] = c;
                    from[at(nx, ny)] = at(x, y) as u32;
                    heap.push(Reverse((((c + left(nx, ny)) * 1000.0) as u64, nx, ny)));
                }
            }
        }
        let mut cells = vec![];
        let mut i = at(sb.0, sb.1);
        while i as u32 != u32::MAX {
            cells.push(Vec2::new((i % w + x0) as f32 * CELL - HALF, TOP - (i / w + y0) as f32 * CELL));
            i = from[i] as usize;
            if from.get(i).is_none() {
                break;
            }
        }
        cells.reverse();
        let mut p: Vec<Vec2> = cells.iter().step_by(2).copied().collect();
        // the grid's corners rounded off, then the breaks a crack really has
        for _ in 0..2 {
            let q = p.clone();
            for i in 1..p.len().saturating_sub(1) {
                p[i] = q[i] * 0.5 + (q[i - 1] + q[i + 1]) * 0.25;
            }
        }
        for _ in 0..2 {
            let mut q = Vec::with_capacity(p.len() * 2);
            for s in p.windows(2) {
                let d = s[1] - s[0];
                q.push(s[0]);
                q.push((s[0] + s[1]) * 0.5 + Vec2::new(-d.y, d.x) * self.dice.normal() * 0.17);
            }
            q.extend(p.last());
            p = q;
        }
        p
    }

    /// Starts a crack. `None` when there's no room for it.
    pub fn crack(&mut self, a: Vec2, b: Vec2, widest: f32, pace: f32, depth: u8) -> Option<usize> {
        let path = self.path(a, b);
        if path.len() < 8 {
            return None;
        }
        let mut along = vec![0.0];
        for s in path.windows(2) {
            along.push(along.last().unwrap() + s[0].distance(s[1]));
        }
        let len = *along.last().unwrap();
        let n = path.len();
        let knots: Vec<f32> = (0..n / 24 + 3).map(|_| self.dice.range(0.55, 1.15)).collect();
        let open = (0..n).map(|i| { let (k, f) = (i / 24, (i % 24) as f32 / 24.0); knots[k] + (knots[k + 1] - knots[k]) * f }).collect();
        let mut forks = vec![];
        if depth < 3 {
            for _ in 0..(len / if depth == 0 { 9.0 } else { 8.0 }) as usize {
                let j = (self.dice.range(0.05, 0.93) * n as f32) as usize;
                let d = path[(j + 12).min(n - 1)] - path[j.saturating_sub(12)];
                let side = if self.dice.f() < 0.5 { -1.0 } else { 1.0 };
                let turn = d.y.atan2(d.x) + side * self.dice.range(0.45, 1.25);
                let e = path[j] + Vec2::from_angle(turn) * len * self.dice.range(0.10, 0.34) * if depth == 0 { 1.0 } else { 0.8 };
                if e.distance(path[j]) > 1.5 && e.y > -10.0 && e.y < TOP - 3.0 && self.is_bare(e) {
                    forks.push((along[j], e));
                }
            }
            forks.sort_by(|a, b| a.0.total_cmp(&b.0));
        }
        self.cracks.push(Crack { grout: vec![0.0; n], path, along, open, reach: 0.0, width: 0.01, pace, widest, depth, forks, drawn: (0.0, 0.0) });
        Some(self.cracks.len() - 1)
    }

    /// Somewhere new for the wall to give.
    fn trouble(&mut self) {
        for _ in 0..40 {
            // most of it across the middle, where the arch bends most
            let a = Vec2::new(-28.0 + self.dice.normal() * 62.0, 118.0 + self.dice.normal() * 34.0);
            let turn = if self.dice.f() < 0.65 { self.dice.normal() * 0.45 } else { 1.57 + self.dice.normal() * 0.35 } + if self.dice.f() < 0.5 { 3.14 } else { 0.0 };
            let long = self.dice.range(22.0, 46.0) * (1.0 + self.time / 500.0).min(2.2);
            let b = a + Vec2::from_angle(turn) * long;
            if a.y < TOP - 4.0 && b.y < TOP - 4.0 && b.y > 5.0 && self.is_bare(a) && self.is_bare(b) {
                let pace = (0.9 + self.time / 240.0) * self.dice.range(0.7, 1.3);
                let widest = self.dice.range(0.16, 0.40);
                self.crack(a, b, widest, pace, 0);
                return;
            }
        }
    }

    /// Runs the wall on. `dt` of a sixtieth in play, longer to skip ahead.
    pub fn step(&mut self, dt: f32) {
        self.time += dt;
        self.next -= dt;
        if self.next <= 0.0 {
            self.trouble();
            self.next = (13.0 * (-self.time / 1000.0).exp()).max(1.2) * self.dice.range(0.7, 1.3);
        }
        let mut born = vec![];
        let mut lost = 0.0;
        for (id, c) in self.cracks.iter_mut().enumerate() {
            let len = c.length();
            let tip = c.along.partition_point(|&s| s <= c.reach).clamp(1, c.path.len()) - 1;
            // grout at the end stops it running, and all along it stops it opening
            let held = c.grout[tip.saturating_sub(6)..=tip].iter().any(|&g| g > 0.6);
            if !held && c.reach < len {
                // it runs in jerks, as concrete does
                let jerk = 0.25 + 2.2 * ((self.time * 0.7 + id as f32 * 1.7).sin() * 0.5 + 0.5).powi(4);
                c.reach = (c.reach + c.pace * jerk * dt).min(len);
            }
            let loose = c.loose();
            if loose > 0.15 {
                c.width = (c.width + c.widest * 0.012 * loose * dt * (0.4 + c.reach / len)).min(c.widest);
                lost += 0.00016 * c.reach * loose * (0.3 + c.width * 4.0);
            }
            while c.forks.first().is_some_and(|f| f.0 + 3.0 < c.reach) {
                let (s, e) = c.forks.remove(0);
                let i = c.along.partition_point(|&v| v < s).min(c.path.len() - 1);
                if c.grout[i] < 0.5 {
                    born.push((c.path[i], e, c.widest * 0.45, c.pace * 0.7, c.depth + 1));
                }
            }
            // water finds the wide places, a good way apart
            for i in (0..=tip).step_by(16) {
                let w = c.wide(i);
                if w > 0.075 && c.grout[i] < 0.3 && self.leaks.iter().all(|l| l.at.distance(c.path[i]) > 24.0 + 70.0 * w) {
                    // a few come through hard; most only weep
                    let full = if self.dice.f() < 0.35 { self.dice.range(0.8, 1.4) } else { self.dice.range(0.10, 0.45) };
                    self.leaks.push(Leak { at: c.path[i], crack: id, point: i, power: 0.0, full, age: 0.0, seed: (self.dice.f() * 1e6) as u32 });
                }
            }
        }
        lost += self.leaks.iter().map(|l| l.power * 0.012).sum::<f32>();
        self.strength = (self.strength - lost * dt).max(0.0);
        for (a, b, w, p, d) in born {
            self.crack(a, b, w, p, d);
        }
        for l in &mut self.leaks {
            let c = &self.cracks[l.crack];
            let shut = c.grout[l.point.saturating_sub(5)..(l.point + 6).min(c.grout.len())].iter().fold(1.0f32, |a, &g| a.min(g));
            let want = (l.full * (c.wide(l.point) / 0.16).min(1.3) * (1.0 - shut)).min(1.5);
            l.age += dt;
            l.power += (want - l.power) * (dt * if want < l.power { 1.6 } else { 0.25 }).min(1.0);
        }
        self.leaks.retain(|l| l.age < 3.0 || l.power > 0.01);
        self.wet_due -= dt;
        if self.wet_due <= 0.0 {
            self.wet_due += 0.1;
            self.soak();
        }
    }

    /// Whether it has given way.
    pub fn over(&self) -> bool {
        self.strength <= 0.0
    }

    /// Packs grout into the cracks round a spot. Says how much went in.
    pub fn pack(&mut self, at: Vec2, round: f32, much: f32) -> f32 {
        let mut used = 0.0;
        for c in &mut self.cracks {
            let mut hit = false;
            let tip = c.along.partition_point(|&s| s <= c.reach);
            for i in 0..tip {
                let d = c.path[i].distance(at);
                if d < round && c.grout[i] < 1.0 {
                    let g = (much * (1.3 - d / round)).min(1.0 - c.grout[i]).max(0.0);
                    c.grout[i] += g;
                    used += g;
                    hit = true;
                }
            }
            if hit {
                c.drawn.0 = -1.0;
            }
        }
        used
    }

    /// Lets the water run a step down the wall.
    fn soak(&mut self) {
        let (w, h) = WET;
        let (px, pz) = (2.0 * HALF / w as f32, TALL / h as f32);
        let mut src = vec![0.0f32; w * h];
        for l in &self.leaks {
            let wide = 0.8 + 3.4 * l.power;
            let (cx, cy) = (((l.at.x + HALF) / px) as i32, ((TOP - l.at.y) / pz) as i32);
            for y in cy..=cy + 1 {
                for x in cx - 12..=cx + 12 {
                    if x >= 0 && y >= 0 && x < w as i32 && y < h as i32 {
                        let d = (x as f32 + 0.5) * px - HALF - l.at.x;
                        let v = &mut src[y as usize * w + x as usize];
                        *v = v.max((-(d / wide).powi(2)).exp() * (l.power * 1.6).min(1.0));
                    }
                }
            }
        }
        for c in &self.cracks {
            let tip = c.along.partition_point(|&s| s <= c.reach);
            for i in (0..tip).step_by(2) {
                let v = (c.wide(i) * 6.0).min(0.8) * (1.0 - c.grout[i]);
                let (x, y) = (((c.path[i].x + HALF) / px) as usize, ((TOP - c.path[i].y) / pz) as usize);
                if x < w && y < h {
                    let s = &mut src[y * w + x];
                    *s = s.max(v);
                }
            }
        }
        // top to bottom from the last step's flow, so it runs down in time
        for y in (0..h).rev() {
            for x in 0..w {
                let i = y * w + x;
                let up = if y > 0 {
                    let u = i - w;
                    let (l, r) = (self.flow[if x > 0 { u - 1 } else { u }], self.flow[if x + 1 < w { u + 1 } else { u }]);
                    (self.flow[u] * 0.94 + (l + r) * 0.03) * 0.9945 - 0.0006
                } else {
                    0.0
                };
                let f = src[i].max(up).max(0.0);
                self.flow[i] = f;
                let old = self.wet[i] as f32 / 255.0;
                let v = if f > old { old + (f - old) * 0.35 } else { old - (old - f) * 0.012 - 0.0004 };
                self.wet[i] = (v.clamp(0.0, 1.0) * 255.0 + if f > old { 0.9 } else { 0.0 }).min(255.0) as u8;
            }
        }
        self.wet_new = true;
    }

    /// Draws what changed into the damage map. At most `most` cracks a call.
    pub fn draw(&mut self, most: usize) {
        let mut done = 0;
        for id in 0..self.cracks.len() {
            let c = &self.cracks[id];
            let grew = c.reach - c.drawn.0;
            if done >= most || (grew < 0.35 && c.width - c.drawn.1 < 0.006 && !(c.reach >= c.length() && grew > 0.0)) {
                continue;
            }
            done += 1;
            self.stamp(id);
            let c = &mut self.cracks[id];
            c.drawn = (c.reach, c.width);
        }
    }

    fn stamp(&mut self, id: usize) {
        let c = &self.cracks[id];
        let (px, pz) = (2.0 * HALF / MAP.0 as f32, TALL / MAP.1 as f32);
        let tip = c.along.partition_point(|&s| s <= c.reach).max(2).min(c.path.len());
        let (mut lo, mut hi) = (Vec2::splat(1e9), Vec2::splat(-1e9));
        for p in &c.path[..tip] {
            lo = lo.min(*p);
            hi = hi.max(*p);
        }
        for i in 0..tip - 1 {
            let (a, b) = (c.path[i], c.path[i + 1]);
            let (wa, wb) = (c.wide(i), c.wide(i + 1));
            let (ga, gb) = (c.grout[i], c.grout[i + 1]);
            let (mn, mx) = (a.min(b) - REACH, a.max(b) + REACH);
            let x0 = ((mn.x + HALF) / px).max(0.0) as usize;
            let x1 = (((mx.x + HALF) / px) as usize).min(MAP.0 - 1);
            let y0 = ((TOP - mx.y) / pz).max(0.0) as usize;
            let y1 = (((TOP - mn.y) / pz).max(0.0) as usize).min(MAP.1 - 1);
            let ab = b - a;
            let l2 = ab.length_squared().max(1e-6);
            for y in y0..=y1 {
                let z = TOP - (y as f32 + 0.5) * pz;
                for x in x0..=x1 {
                    let p = Vec2::new((x as f32 + 0.5) * px - HALF, z);
                    let t = ((p - a).dot(ab) / l2).clamp(0.0, 1.0);
                    let d = p.distance(a + ab * t);
                    if d >= REACH {
                        continue;
                    }
                    let w = wa + (wb - wa) * t;
                    let q = &mut self.map[y * MAP.0 + x];
                    let was = q[0] as f32 / 255.0 * REACH - q[1] as f32 / 255.0 * WIDEST * 0.5;
                    if d - w * 0.5 <= was + 0.009 {
                        let g = ga + (gb - ga) * t;
                        *q = [(d / REACH * 255.0 + 0.5) as u8, ((w / WIDEST * 255.0 + 0.5) as u8).max(1), (g * 255.0) as u8, 0];
                    }
                }
            }
        }
        let x0 = ((lo.x - REACH + HALF) / px).max(0.0) as usize;
        let x1 = (((hi.x + REACH + HALF) / px) as usize + 1).min(MAP.0);
        let y0 = ((TOP - hi.y - REACH) / pz).max(0.0) as usize;
        let y1 = (((TOP - lo.y + REACH) / pz) as usize + 1).min(MAP.1);
        let mut data = Vec::with_capacity((x1 - x0) * (y1 - y0) * 4);
        for y in y0..y1 {
            data.extend_from_slice(bytemuck::cast_slice(&self.map[y * MAP.0 + x0..y * MAP.0 + x1]));
        }
        self.patches.push(Patch { x: x0 as u32, y: y0 as u32, w: (x1 - x0) as u32, h: (y1 - y0) as u32, data });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(wall: &mut Wall, seconds: f32) {
        let end = wall.time + seconds;
        while wall.time < end && !wall.over() {
            wall.step(1.0 / 30.0);
        }
    }

    #[test]
    fn the_same_seed_breaks_the_same_way() {
        let (mut a, mut b) = (Wall::new(7), Wall::new(7));
        run(&mut a, 60.0);
        run(&mut b, 60.0);
        assert_eq!(a.cracks.len(), b.cracks.len());
        assert_eq!(a.strength, b.strength);
        assert!(a.cracks.iter().zip(&b.cracks).all(|(x, y)| x.path == y.path && x.reach == y.reach));
    }

    #[test]
    fn it_gives_way_with_nobody_there_but_not_at_once() {
        let mut w = Wall::new(3);
        run(&mut w, 150.0);
        assert!(w.strength > 60.0, "{} left after two and a half minutes", w.strength);
        run(&mut w, 450.0);
        assert!(w.over(), "{} left after ten minutes", w.strength);
    }

    #[test]
    fn grout_stops_a_leak_and_saves_the_dam() {
        let mut w = Wall::new(3);
        run(&mut w, 120.0);
        assert!(!w.leaks.is_empty());
        // seal everything, twice a second, as no player could
        let end = w.time + 40.0;
        let before = w.strength;
        while w.time < end {
            let spots: Vec<Vec2> = w.cracks.iter().flat_map(|c| c.path.iter().step_by(3).copied()).collect();
            for s in spots {
                w.pack(s, 1.5, 1.0);
            }
            run(&mut w, 1.0);
        }
        assert!(w.leaks.iter().all(|l| l.power < 0.1), "{:?}", w.leaks.iter().map(|l| l.power).collect::<Vec<_>>());
        assert!(before - w.strength < 2.0, "lost {}", before - w.strength);
    }

    #[test]
    fn a_spot_on_the_face_is_found_again() {
        for p in [Vec2::new(-120.0, 190.0), Vec2::new(0.0, 100.0), Vec2::new(60.0, 30.0)] {
            let (at, n) = face(p);
            let (q, off) = on_face(at + n * 5.0);
            assert!(q.distance(p) < 1.5 && (off - 5.0).abs() < 0.5, "{p} came back as {q}, {off} m out");
        }
    }
}
