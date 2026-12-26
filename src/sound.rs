//! What there is to hear, and from where: the jetpack on the pilot's back, the
//! lance, the dam giving way inch by inch, the water, and Mercy. This says
//! each frame what sounds, how loud and how muffled by the time it gets to
//! the ears; `mixer.rs` puts it together.
//!
//! Far things are quieter, duller and later, as they are: sound takes three
//! seconds from the dam to the town. Nothing here moves the picture.

use std::sync::{Arc, Mutex};

use bevy::prelude::*;

use crate::breach::{Breach, goes, sill};
use crate::cracks::{Dice, Wall, face};
use crate::film::Film;
use crate::load;
use crate::mayhem::{Left, Mayhem};
use crate::mixer::{Clip, Desk, Heard, Loop, Mixer, Once, RATE};
use crate::pause::Paused;
use crate::pilot::Pilot;
use crate::story::{Scene, Story};

macro_rules! clips {
    ($($name:ident)*) => {
        /// Every recording, by its file's name (`assets/sound/`, made by
        /// tools/sound; SOURCES.md there says whose each one is).
        #[allow(non_camel_case_types)]
        #[derive(Clone, Copy, PartialEq, Eq, Debug)]
        pub enum S { $($name),* }
        const CLIPS: &[&str] = &[$(stringify!($name)),*];
    };
}
clips! {
    // the jetpack and the lance
    roar whine burner light kick puff spray splat valve wind
    // water
    weep gush falls river torrent sub lap
    // the dam
    crack1 crack2 crack3 crack4 tick1 tick2 tick3 tick4 tick5 groan1 groan2 groan3 rubble1 rubble2 rubble3 rumble
    burst slab1 slab2 slab3 slab4
    // Mercy
    morning bell siren panic1 panic2 cry1 cry2 cry3 cry4 cry5 cry6 cry7 cry8 feet
    engine1 engine2 engine3 skid1 skid2 skid3 horn1 horn2 horn3 blare crash1 crash2 crash3 crash4 glass1 glass2 glass3
    split1 split2 split3 split4 fall1 fall2 after
    // the menu
    move_ choose
}

/// How fast sound goes, in metres a second.
const SOUND: f32 = 343.0;
/// Where the siren stands: the pole by the fire house.
const SIREN: Vec3 = Vec3::new(1128.0, 12.0, -118.0);

/// Where the ears are, and which way is right.
#[derive(Clone, Copy)]
struct Ears {
    at: Vec3,
    right: Vec3,
}

impl Ears {
    /// How something at a place is heard when it's `loud` within `near`
    /// metres, and how many seconds later.
    fn hear(&self, at: Vec3, near: f32, loud: f32) -> (Heard, f32) {
        let gap = at - self.at;
        let d = gap.length();
        let side = (gap.dot(self.right) / d.max(0.01)) * (d / (d + near * 0.5));
        let v = loud * near / d.max(near);
        // the air takes the high notes first
        let dull = 15_000.0 * (-d / 320.0).exp() + 700.0;
        // a voice across the canyon is mostly its echo
        let echo = 0.10 + 0.55 * (d / (d + 160.0));
        (Heard { left: v * ((1.0 - 0.82 * side) * 0.5).sqrt(), right: v * ((1.0 + 0.82 * side) * 0.5).sqrt(), dull, echo }, d / SOUND)
    }
}

/// Close by, or everywhere: no side, no distance.
fn here(loud: f32, side: f32, dull: f32) -> Heard {
    Heard { left: loud * ((1.0 - side) * 0.5).sqrt(), right: loud * ((1.0 + side) * 0.5).sqrt(), dull, echo: 0.04 }
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Where the middle of the flood's front is (`front_x` in flood.wesl).
fn front(t: f32) -> f32 {
    if t < 21.25 { 100.0 + (t - 3.6) * 34.0 } else { 700.0 + (t - 21.25) * 24.0 }
}

/// How loud the player likes it, 0 to 10.
#[derive(Resource, Clone, Copy, PartialEq)]
pub struct Volume(pub u8);

/// What this frame will sound like, as it's worked out.
#[derive(Default)]
struct Says {
    loops: Vec<Loop>,
    shots: Vec<Once>,
}

impl Says {
    fn on(&mut self, key: u64, clip: S, heard: Heard, rate: f32) {
        if heard.left + heard.right > 0.0004 {
            self.loops.push(Loop { key, clip: clip as usize, heard, rate });
        }
    }
    fn once(&mut self, clip: S, (heard, wait): (Heard, f32), rate: f32) {
        if heard.left + heard.right > 0.0015 {
            self.shots.push(Once { clip: clip as usize, heard, rate, wait, menu: false });
        }
    }
}

/// What was so last frame, to know what's new.
#[derive(Resource)]
pub struct Sound {
    desk: Arc<Mutex<Desk>>,
    dice: Dice,
    /// How far each crack had got when it last sounded.
    cracks: Vec<f32>,
    wall_was: f32,
    pack_on: f32,
    boost: bool,
    puffs: [bool; 4],
    firing: bool,
    groan: f32,
    since: Option<f32>,
    scene: Option<Scene>,
    /// Until the next of each thing that comes at odd moments.
    slabs: f32,
    cries: f32,
    horns: f32,
    splits: f32,
    /// How long before each car may be heard on its brakes again.
    skids: Vec<f32>,
    last: [Option<S>; 4],
    /// Writes down everything that sounds (`--told` with `--listen`).
    told: bool,
}

impl Sound {
    pub fn new(desk: Arc<Mutex<Desk>>) -> Sound {
        Sound {
            desk,
            dice: Dice::new(911),
            cracks: vec![],
            wall_was: 0.0,
            pack_on: 0.0,
            boost: false,
            puffs: [false; 4],
            firing: false,
            groan: 4.0,
            since: None,
            scene: None,
            slabs: 0.0,
            cries: 0.0,
            horns: 0.0,
            splits: 0.0,
            skids: vec![],
            last: [None; 4],
            told: std::env::args().any(|a| a == "--told"),
        }
    }

    /// A sound of the menu's, over whatever is held.
    pub fn menu(&self, clip: S) {
        if let Ok(mut d) = self.desk.lock() {
            d.shots.push(Once { clip: clip as usize, heard: here(0.35, 0.0, 18_000.0), rate: 1.0, wait: 0.0, menu: true });
        }
    }

    /// One of several like it, and never the one that was picked last.
    fn pick<const N: usize>(&mut self, of: [S; N]) -> S {
        let mut k = (self.dice.f() * N as f32) as usize % N;
        if self.last.contains(&Some(of[k])) {
            k = (k + 1) % N;
        }
        self.last.rotate_left(1);
        self.last[3] = Some(of[k]);
        of[k]
    }

    /// The jetpack and what it does to the air.
    fn pack(&mut self, says: &mut Says, pilot: &Pilot, shock: f32) {
        let p = &pilot.pack;
        let (thrust, boost) = (pilot.thrust, p.boost);
        let up = smooth(0.0, 2.2, p.on);
        let lit = if p.on > 0.75 { 1.0 } else { 0.0 };
        says.on(1, S::whine, here(0.050 * up * shock, 0.12, 11_000.0), 0.45 + 0.42 * up + 0.16 * thrust + 0.16 * boost);
        // two of them, a little apart, for the engines either side
        for (k, side) in [-0.45, 0.45].into_iter().enumerate() {
            says.on(2 + k as u64, S::roar, here(lit * shock * (0.055 + 0.13 * (thrust - 0.55).max(0.0) + 0.05 * boost), side, 1500.0 + 4200.0 * thrust + 4000.0 * boost), 0.84 + 0.20 * thrust + 0.03 * k as f32);
            says.on(4 + k as u64, S::burner, here(shock * 0.20 * boost, side * 1.2, 9000.0), 0.95 + 0.06 * k as f32);
        }
        // each engine lights with a bang as it's switched on
        for (k, at) in crate::pack::LIGHTS.into_iter().enumerate() {
            if self.pack_on < at && p.on >= at && p.on < at + 0.5 {
                says.once(S::light, (here(0.22, if k % 2 == 0 { 0.4 } else { -0.4 }, 12_000.0), 0.0), 0.95 + 0.05 * k as f32);
            }
        }
        self.pack_on = p.on;
        let now = p.boosting();
        if now && !self.boost {
            says.once(S::kick, (here(0.42, 0.0, 14_000.0), 0.0), 1.0);
        }
        self.boost = now;
        for (k, side) in [0.6, -0.6, 0.1, -0.1].into_iter().enumerate() {
            let on = p.puffs[k] > 0.35;
            if on && !self.puffs[k] {
                let r = self.dice.range(0.9, 1.15);
                says.once(S::puff, (here(0.10, side, 12_000.0), 0.0), r);
            }
            self.puffs[k] = on;
        }
        let fast = pilot.vel.length();
        says.on(6, S::wind, here(0.012 + 0.11 * (fast / 30.0).powi(2).min(1.4), -0.35, 700.0 + 260.0 * fast), 0.8 + fast * 0.012);
        says.on(7, S::wind, here(0.012 + 0.11 * (fast / 30.0).powi(2).min(1.4), 0.35, 700.0 + 260.0 * fast), 0.86 + fast * 0.012);
    }

    fn lance(&mut self, says: &mut Says, ears: &Ears, pilot: &Pilot) {
        if pilot.firing {
            // it runs thin as the tank empties
            says.on(8, S::spray, here(0.13, 0.25, 9000.0), 0.92 + 0.25 * (1.0 - pilot.tank).powi(3));
            if let Some(p) = pilot.aim {
                let (h, _) = ears.hear(p, 10.0, 0.34);
                says.on(9, S::splat, h, 1.0);
            }
        }
        if pilot.firing != self.firing {
            says.once(S::valve, (here(0.20, 0.25, 9000.0), 0.0), if pilot.firing { 1.0 } else { 0.82 });
        }
        self.firing = pilot.firing;
    }

    /// Cracks running, the wall groaning, and the water coming through.
    fn dam(&mut self, says: &mut Says, ears: &Ears, wall: &Wall, dt: f32) {
        // starting over, or part way: what's there already is old news
        let jump = (wall.time - self.wall_was).abs() > 1.0 || wall.cracks.len() < self.cracks.len();
        self.wall_was = wall.time;
        if jump {
            self.cracks = wall.cracks.iter().map(|c| c.reach).collect();
        }
        for (k, c) in wall.cracks.iter().enumerate() {
            let tip = c.along.partition_point(|&s| s <= c.reach).clamp(1, c.path.len()) - 1;
            let Some(was) = self.cracks.get_mut(k) else {
                // a new one: it goes off like a gun, and the canyon answers
                self.cracks.push(c.reach);
                let (at, main) = (face(c.path[0]).0, c.first());
                let r = self.dice.range(0.86, 1.12);
                if main {
                    let s = self.pick([S::crack1, S::crack2, S::crack3, S::crack4]);
                    let mut h = ears.hear(at, 40.0, 0.95);
                    h.0.echo += 0.35;
                    says.once(s, h, r);
                    let s = self.pick([S::rubble1, S::rubble2, S::rubble3]);
                    let mut h = ears.hear(at, 14.0, 0.5);
                    h.1 += 0.5;
                    says.once(s, h, r);
                } else {
                    let s = self.pick([S::tick1, S::tick2, S::tick3]);
                    says.once(s, ears.hear(at, 16.0, 0.6), r);
                }
                continue;
            };
            // on it runs, in jerks
            if c.reach - *was > 2.6 {
                *was = c.reach;
                let at = face(c.path[tip]).0;
                let s = self.pick([S::tick1, S::tick2, S::tick3, S::tick4, S::tick5]);
                let (loud, r) = (self.dice.range(0.2, 0.6), self.dice.range(0.8, 1.25));
                says.once(s, ears.hear(at, 13.0, loud), r);
            }
        }
        // the whole of it takes the strain, and says so
        let hurt = 1.0 - wall.strength / 100.0;
        let (h, _) = ears.hear(face(Vec2::new(0.0, 110.0)).0, 90.0, 0.42 * hurt.powf(1.4));
        says.on(20, S::rumble, h, 0.9 + 0.15 * hurt);
        self.groan -= dt * if hurt > 0.12 { 1.0 } else { 0.0 };
        if self.groan <= 0.0 {
            self.groan = (17.0 - 13.5 * hurt) * self.dice.range(0.6, 1.4);
            let at = Vec2::new(self.dice.range(-80.0, 80.0), self.dice.range(70.0, 180.0));
            let (s, r) = (self.pick([S::groan1, S::groan2, S::groan3]), self.dice.range(0.8, 1.1));
            says.once(s, ears.hear(face(at).0, 70.0, 0.25 + 0.45 * hurt), r);
            if hurt > 0.5 {
                let s = self.pick([S::rubble1, S::rubble2, S::rubble3]);
                let mut h = ears.hear(face(at).0, 30.0, 0.5 * hurt);
                h.1 += 0.8;
                says.once(s, h, 0.8);
            }
        }
    }

    fn water(&mut self, says: &mut Says, ears: &Ears, wall: &Wall) {
        // the nearest leaks each by themselves
        let mut leaks: Vec<(f32, u64, S, Heard, f32)> = wall
            .leaks
            .iter()
            .map(|l| {
                let at = face(l.at).0;
                let weeps = l.power < 0.32;
                let (h, _) = if weeps { ears.hear(at, 4.5, 0.55 * (l.power / 0.32).sqrt()) } else { ears.hear(at, 9.0 + 7.0 * l.power, 0.40 + 0.30 * l.power) };
                (h.left + h.right, 1000 + l.seed as u64 * 2 + weeps as u64, if weeps { S::weep } else { S::gush }, h, 1.12 - 0.22 * l.power + (l.seed % 16) as f32 * 0.008)
            })
            .collect();
        leaks.sort_by(|a, b| b.0.total_cmp(&a.0));
        for &(_, key, clip, h, rate) in leaks.iter().take(7) {
            says.on(key, clip, h, rate);
        }
        // and all of it landing at the foot of the wall
        let all: f32 = wall.leaks.iter().map(|l| l.power).sum();
        let loud = 0.42 * (1.0 - (-all / 7.0).exp());
        for (k, z) in [-34.0, 34.0].into_iter().enumerate() {
            let (h, _) = ears.hear(Vec3::new(95.0, 2.0, z), 55.0, loud);
            says.on(21 + k as u64, S::falls, h, 0.94 + 0.05 * k as f32);
        }
        let (h, _) = ears.hear(Vec3::new(ears.at.x.clamp(110.0, 900.0), 0.0, ears.at.z * 0.3), 22.0, 0.20);
        says.on(23, S::river, h, 1.0);
    }

    /// The wall coming apart, and the lake coming through.
    fn breaking(&mut self, says: &mut Says, ears: &Ears, breach: &Breach, dt: f32) {
        let Some(t) = breach.since else { return };
        let middle = Vec3::new(30.0, 120.0, -8.0 * breach.side);
        let far = ears.at.distance(middle) / SOUND;
        if self.since.is_none() && t < 0.5 {
            let mut h = ears.hear(middle, 230.0, 1.6);
            h.0.dull = h.0.dull.max(7000.0);
            says.once(S::burst, h, 1.0);
        }
        // slab after slab, each where the hole has got to
        self.slabs -= dt;
        if t < 7.0 && self.slabs <= 0.0 {
            self.slabs = self.dice.range(0.10, 0.34);
            let a = self.dice.range(0.0, std::f32::consts::TAU);
            let at = Vec2::new(8.0 + t * 25.0 * a.cos() / 0.92, 125.0 + t * 25.0 * a.sin() * 1.3);
            if at.y < 210.0 && at.y > sill(at.x) {
                debug_assert!((goes(at) - t).abs() < 0.1);
                let (s, r) = (self.pick([S::slab1, S::slab2, S::slab3, S::slab4, S::rubble1, S::crack2]), self.dice.range(0.65, 1.0));
                let loud = self.dice.range(0.4, 0.9);
                says.once(s, ears.hear(face(Vec2::new(at.x * breach.side, at.y)).0, 60.0, loud), r);
            }
        }
        // the water: the gap itself while it's near, and the front on its way
        let heard = t - far;
        let gap = smooth(0.4, 5.0, heard) * (1.0 - 0.75 * smooth(60.0, 120.0, t));
        for (k, z) in [-26.0, 26.0].into_iter().enumerate() {
            let (h, _) = ears.hear(Vec3::new(70.0, 70.0, z), 170.0, 0.85 * gap);
            says.on(30 + k as u64, S::torrent, h, 0.86 + 0.05 * k as f32);
        }
        let (h, _) = ears.hear(Vec3::new(70.0, 60.0, 0.0), 260.0, 0.80 * gap);
        says.on(32, S::sub, h, 1.0);
    }

    /// The flood coming down on Mercy.
    fn flood(&mut self, says: &mut Says, ears: &Ears, breach: &Breach, dt: f32) {
        let Some(t) = breach.since.filter(|&t| t < 90.0) else { return };
        let x = front(t);
        // it comes as wide as the valley: what's nearest is what's heard
        let ahead = ears.at.x - x;
        let near = if ahead > 0.0 { ahead } else { (-ahead * 0.12).min(30.0) };
        let deep = 1.0 / (1.0 + near / 48.0);
        for (k, z) in [-48.0, 48.0].into_iter().enumerate() {
            let (mut h, _) = ears.hear(Vec3::new(x.min(ears.at.x - 4.0), 6.0, ears.at.z + z), 1e5, 1.05 * deep);
            h.dull = 900.0 + 9000.0 * deep * deep;
            says.on(40 + k as u64, S::torrent, h, 0.92 + 0.07 * k as f32);
        }
        says.on(42, S::sub, here(0.95 / (1.0 + near / 110.0), 0.0, 400.0), 1.05);
        // and takes Main Street apart as it goes
        self.splits -= dt;
        if (930.0..1360.0).contains(&x) && self.splits <= 0.0 {
            self.splits = self.dice.range(0.10, 0.42);
            let at = Vec3::new(x + self.dice.range(-12.0, 8.0), 4.0, -96.0 + self.dice.range(15.0, 40.0) * if self.dice.f() < 0.5 { -1.0 } else { 1.0 });
            let s = self.pick([S::split1, S::split2, S::split3, S::split4, S::fall1, S::fall2, S::glass2, S::slab2]);
            let (r, loud) = (self.dice.range(0.62, 1.0), self.dice.range(0.5, 1.0));
            says.once(s, ears.hear(at, 26.0, loud), r);
        }
    }

    /// Whoever is left in the street: on foot and at the wheel.
    fn mercy(&mut self, says: &mut Says, ears: &Ears, mayhem: &Mayhem, t: f32, dt: f32, started: bool) {
        let here_now: Vec<Vec3> = (0..mayhem.people.len()).filter(|&k| mayhem.people[k].gone > t + 0.2).map(|k| mayhem.person(k, t).translation).collect();
        // the crowd, either side of us
        for (k, half) in [-1.0f32, 1.0].into_iter().enumerate() {
            let (mut sum, mut at) = (0.0, Vec3::ZERO);
            for p in here_now.iter().filter(|p| (**p - ears.at).dot(ears.right) * half >= 0.0) {
                let w = 1.0 / (81.0 + p.distance_squared(ears.at));
                sum += w;
                at += *p * w;
            }
            if sum > 0.0 {
                let at = at / sum;
                let (h, _) = ears.hear(at, 1e5, (0.62 * sum.sqrt()).min(0.42));
                let d = at.distance(ears.at);
                let h = Heard { dull: 9000.0 * (-d / 160.0).exp() + 900.0, echo: 0.22 + 0.2 * (d / (d + 60.0)), ..h };
                says.on(50 + k as u64, if k == 0 { S::panic1 } else { S::panic2 }, h, 1.0);
                says.on(52 + k as u64, S::feet, Heard { left: h.left * 0.55, right: h.right * 0.55, ..h }, 0.96 + 0.09 * k as f32);
            }
        }
        // one voice out of it, now and then
        self.cries -= dt;
        if self.cries <= 0.0 && !here_now.is_empty() {
            self.cries = self.dice.range(0.35, 1.1);
            let near: Vec<Vec3> = here_now.iter().copied().filter(|p| p.distance(ears.at) < 75.0).collect();
            if !near.is_empty() {
                let at = near[(self.dice.f() * near.len() as f32) as usize % near.len()];
                let s = self.pick([S::cry1, S::cry2, S::cry3, S::cry4, S::cry5, S::cry6, S::cry7, S::cry8]);
                let (r, loud) = (self.dice.range(0.92, 1.08), self.dice.range(0.55, 1.1));
                says.once(s, ears.hear(at + Vec3::Y * 1.6, 9.0, loud), r);
            }
        }
        // the cars
        let n = mayhem.cars.len();
        if started || self.skids.len() != n {
            // whatever is on its brakes already began at a time of its own
            self.skids = (0..n).map(|_| self.dice.range(0.0, 1.6)).collect();
        }
        self.horns -= dt;
        let mut heard = vec![];
        for (k, c) in mayhem.cars.iter().enumerate() {
            let (a, b) = (mayhem.car(k, t - 0.05), mayhem.car(k, t));
            let at = b.at.translation;
            let vel = (at - a.at.translation) / 0.05;
            let speed = vel.length().min(40.0);
            let wrecked = c.dents.iter().any(|d| d[0] < t && d[4] > 0.16);
            // under water, or tossed about by it: silent
            let drowned = front(t) > at.x + 6.0;
            for d in c.dents.iter().filter(|d| d[0] <= t && d[0] > t - dt && d[0] < 90.0) {
                let deep = d[4].clamp(0.0, 0.5);
                let s = if deep > 0.12 { self.pick([S::crash1, S::crash2, S::crash3]) } else { S::crash4 };
                let r = self.dice.range(0.85, 1.1);
                says.once(s, ears.hear(at, 13.0, 0.45 + 1.2 * deep), r);
                if deep > 0.12 {
                    let s = self.pick([S::glass1, S::glass2, S::glass3]);
                    let mut h = ears.hear(at, 9.0, 0.6);
                    h.1 += 0.05;
                    says.once(s, h, r);
                }
            }
            if c.parked.is_none() && t > c.since && !drowned && !wrecked {
                let toward = vel.dot((ears.at - at).normalize_or_zero());
                let pitch = SOUND / (SOUND - toward.clamp(-60.0, 60.0));
                let (h, _) = ears.hear(at, 7.0, 0.16 + 0.018 * speed);
                let revs = 0.72 + (speed % 9.0) / 9.0 * 0.5 + speed * 0.012;
                heard.push((h.left + h.right, 100 + k as u64, [S::engine1, S::engine2, S::engine3][k % 3], h, revs * pitch));
            }
            // hard on the brakes, or sideways
            let slip = b.brake * smooth(4.0, 9.0, speed) + (b.at.rotation * Vec3::X).dot(vel).abs().min(9.0) / 9.0 * smooth(3.0, 7.0, speed);
            self.skids[k] -= dt;
            if slip > 0.55 && self.skids[k] <= 0.0 && !drowned {
                self.skids[k] = self.dice.range(1.5, 3.2);
                let (s, r) = (self.pick([S::skid1, S::skid2, S::skid3]), self.dice.range(0.86, 1.12));
                says.once(s, ears.hear(at, 10.0, 0.42), r);
            }
            if self.horns <= 0.0 && c.parked.is_none() && t > c.since && !drowned && self.dice.f() < 0.12 {
                self.horns = self.dice.range(0.5, 1.6);
                let (s, r) = ([S::horn1, S::horn2, S::horn3][k % 3], 0.94 + 0.03 * (k % 5) as f32);
                says.once(s, ears.hear(at, 11.0, 0.42), r);
            }
            // one of them never lets go of it
            if c.parked.is_none() && k % 7 == 3 && wrecked && !drowned {
                let (h, _) = ears.hear(at, 11.0, 0.22);
                says.on(90 + k as u64, S::blare, h, 0.96 + 0.02 * (k % 4) as f32);
            }
        }
        heard.sort_by(|a, b| b.0.total_cmp(&a.0));
        for (_, key, clip, h, rate) in heard.into_iter().take(7) {
            says.on(key, clip, h, rate);
        }
    }

    /// Everything, for this frame.
    #[allow(clippy::too_many_arguments)]
    fn all(&mut self, says: &mut Says, ears: Ears, scene: Scene, dark: f32, pilot: &Pilot, wall: &Wall, breach: &Breach, mayhem: &Mayhem, anyone: bool, dt: f32) {
        let started = self.scene != Some(scene);
        self.scene = Some(scene);
        // the blast takes the ears for a moment: everything close goes small
        let shock = breach.since.map_or(1.0, |t| 1.0 - 0.72 * (-(t - 0.3).max(0.0) / 1.1).exp() * smooth(0.0, 0.1, t));
        // the siren goes from when the wall starts to go until the water has it
        let drowned = breach.since.is_some_and(|t| front(t) > SIREN.x - 10.0);
        if !matches!(scene, Scene::Morning | Scene::Opening) && !drowned {
            let (h, _) = ears.hear(SIREN, 55.0, 0.19);
            says.on(60, S::siren, h, 1.0);
        }
        match scene {
            Scene::Morning | Scene::Opening => {
                let low = scene == Scene::Morning;
                says.on(70, S::morning, here(if low { 0.20 } else { 0.10 }, -0.3, if low { 15_000.0 } else { 5000.0 }), 1.0);
                says.on(71, S::morning, here(if low { 0.17 } else { 0.09 }, 0.4, if low { 13_000.0 } else { 5000.0 }), 0.97);
                says.on(6, S::wind, here(if low { 0.018 } else { 0.10 }, 0.2, if low { 900.0 } else { 2200.0 }), 0.8);
                if started && low {
                    says.once(S::bell, ears.hear(Vec3::new(1290.0, 22.0, -30.0), 26.0, 0.8), 1.0);
                }
                if started && !low {
                    // the first word from the dam, a long way up the valley
                    for (s, wait) in [(S::crack3, 2.2), (S::groan1, 2.6)] {
                        let mut h = ears.hear(Vec3::new(20.0, 120.0, 0.0), 420.0, 0.75);
                        h.1 = wait;
                        says.once(s, h, 0.8);
                    }
                }
                let (h, _) = ears.hear(Vec3::new(ears.at.x - 20.0, -6.0, 0.0), 30.0, 0.08);
                says.on(23, S::river, h, 1.0);
            }
            Scene::Flying | Scene::Going => {
                self.pack(says, pilot, shock);
                self.lance(says, &ears, pilot);
                if !wall.over() {
                    self.dam(says, &ears, wall, dt);
                }
                self.water(says, &ears, wall);
                self.breaking(says, &ears, breach, dt);
            }
            Scene::Street | Scene::Run | Scene::Shops => {
                self.flood(says, &ears, breach, dt);
                if let Some(t) = breach.since.filter(|_| anyone) {
                    self.mercy(says, &ears, mayhem, t, dt, started);
                }
            }
            Scene::End => {
                // what's left to hear: water moving in the streets, and air
                says.on(80, S::lap, here(0.17, -0.45, 9000.0), 0.95);
                says.on(81, S::lap, here(0.15, 0.5, 8000.0), 1.03);
                says.on(82, S::after, here(0.11, 0.0, 5000.0), 1.0);
                says.on(6, S::wind, here(0.055, -0.3, 900.0), 0.72);
                says.on(7, S::wind, here(0.05, 0.4, 800.0), 0.66);
                self.splits -= dt;
                if self.splits <= 0.0 {
                    self.splits = self.dice.range(3.5, 8.0);
                    let (s, r) = (self.pick([S::groan2, S::split3, S::tick4]), self.dice.range(0.5, 0.7));
                    let at = ears.at + Vec3::new(-self.dice.range(40.0, 120.0), -8.0, self.dice.range(-50.0, 50.0));
                    says.once(s, ears.hear(at, 14.0, 0.35), r);
                }
            }
        }
        // a cut takes a breath, but never goes silent; and a flight keeps well
        // under what the end of it will be
        let far = if scene == Scene::Flying && breach.since.is_none() { 0.8 } else { 1.0 };
        let k = (1.0 - 0.45 * dark) * far;
        for h in says.loops.iter_mut().map(|l| &mut l.heard).chain(says.shots.iter_mut().map(|s| &mut s.heard)) {
            (h.left, h.right) = (h.left * k, h.right * k);
        }
        self.since = breach.since;
    }
}

#[allow(clippy::too_many_arguments)]
fn listen(
    time: Res<Time>,
    mut sound: ResMut<Sound>,
    cams: Query<&Transform, With<Camera3d>>,
    story: Option<Res<Story>>,
    paused: Option<Res<Paused>>,
    volume: Res<Volume>,
    (pilot, wall, breach): (Res<Pilot>, Res<Wall>, Res<Breach>),
    (mayhem, left): (Res<Mayhem>, Res<Left>),
) {
    let Some(cam) = cams.iter().next() else { return };
    let t = time.elapsed_secs();
    let held = paused.is_some_and(|p| p.0);
    let mut says = Says::default();
    let (scene, dark) = story.map_or((Scene::Flying, 0.0), |s| (s.scene, s.dark()));
    let again = sound.scene.is_some_and(|s| !s.flies()) && scene == Scene::Flying;
    if !held {
        let ears = Ears { at: cam.translation, right: *cam.right() };
        sound.all(&mut says, ears, scene, dark, &pilot, &wall, &breach, &mayhem, left.0 > 0, time.delta_secs());
    }
    if sound.told {
        for s in &says.shots {
            println!("{t:7.2} {:?} {scene:?} {} {:.3} {:.3} in {:.2}", breach.since, CLIPS[s.clip], s.heard.left, s.heard.right, s.wait);
        }
        if (t * 60.0).round() as u32 % 30 == 0 {
            let mut l: Vec<_> = says.loops.iter().map(|l| (l.heard.left.hypot(l.heard.right), format!("{} {:.3} x{:.2}", CLIPS[l.clip], l.heard.left.hypot(l.heard.right), l.rate))).collect();
            l.sort_by(|a, b| b.0.total_cmp(&a.0));
            println!("{t:7.2} {:?} {scene:?}: {}", breach.since, l.iter().take(12).map(|l| l.1.as_str()).collect::<Vec<_>>().join(", "));
        }
    }
    let desk = sound.desk.clone();
    let Ok(mut d) = desk.lock() else { return };
    d.held = held;
    // twice as many steps up is twice as loud
    d.volume = (volume.0 as f32 / 10.0).powf(1.7);
    if !held {
        d.street = !scene.flies() && scene != Scene::Opening;
        d.hush |= again;
        d.loops = says.loops;
        d.shots.append(&mut says.shots);
        d.fresh = true;
    }
}

/// A recording as the mixer wants it.
fn read(name: &str) -> Clip {
    let raw = load::bytes(&format!("sound/{}.ogg", name.trim_end_matches('_')));
    let mut ogg = lewton::inside_ogg::OggStreamReader::new(std::io::Cursor::new(raw)).unwrap_or_else(|e| panic!("{name}: {e}"));
    let mut samples = vec![];
    while let Some(p) = ogg.read_dec_packet_itl().unwrap_or_else(|e| panic!("{name}: {e}")) {
        samples.extend(p);
    }
    assert_eq!(ogg.ident_hdr.audio_channels, 1, "{name} isn't in one channel");
    Clip { samples, step: ogg.ident_hdr.audio_sample_rate as f32 / RATE as f32 }
}

/// Reads every recording, a few at once.
fn read_all(desk: &Arc<Mutex<Desk>>) {
    let next = std::sync::atomic::AtomicUsize::new(0);
    std::thread::scope(|s| {
        for _ in 0..4 {
            s.spawn(|| {
                while let Some(name) = CLIPS.get(next.fetch_add(1, std::sync::atomic::Ordering::Relaxed)) {
                    let k = CLIPS.iter().position(|n| n == name).unwrap();
                    let clip = Arc::new(read(name));
                    desk.lock().unwrap().clips[k] = Some(clip);
                }
            });
        }
    });
}

/// The desk as the speakers want it.
#[derive(Asset, TypePath)]
struct Speakers(Mutex<Option<Mixer>>);

struct Playing(Mixer);

impl Iterator for Playing {
    type Item = f32;
    fn next(&mut self) -> Option<f32> {
        Some(self.0.sample())
    }
}

impl rodio::Source for Playing {
    fn current_span_len(&self) -> Option<usize> {
        None
    }
    fn channels(&self) -> std::num::NonZero<u16> {
        std::num::NonZero::new(2).unwrap()
    }
    fn sample_rate(&self) -> std::num::NonZero<u32> {
        std::num::NonZero::new(RATE).unwrap()
    }
    fn total_duration(&self) -> Option<std::time::Duration> {
        None
    }
}

impl bevy::audio::Decodable for Speakers {
    type Decoder = Playing;
    fn decoder(&self) -> Playing {
        Playing(self.0.lock().unwrap().take().expect("one pair of speakers"))
    }
}

/// A film's sound, saved as it's made.
#[derive(Resource)]
pub struct Tape {
    mixer: Mixer,
    pub samples: Vec<i16>,
}

impl Tape {
    /// A sixtieth of a second more.
    pub fn roll(&mut self, keep: bool) {
        for _ in 0..RATE / 60 * 2 {
            let v = self.mixer.sample();
            if keep {
                self.samples.push((v * 32767.0) as i16);
            }
        }
    }

    pub fn save(&self, to: &str) {
        let n = self.samples.len() as u32 * 2;
        let mut out = Vec::with_capacity(n as usize + 44);
        out.extend(b"RIFF");
        out.extend((36 + n).to_le_bytes());
        out.extend(b"WAVEfmt ");
        out.extend(16u32.to_le_bytes());
        out.extend(1u16.to_le_bytes());
        out.extend(2u16.to_le_bytes());
        out.extend(RATE.to_le_bytes());
        out.extend((RATE * 4).to_le_bytes());
        out.extend(4u16.to_le_bytes());
        out.extend(16u16.to_le_bytes());
        out.extend(b"data");
        out.extend(n.to_le_bytes());
        out.extend(self.samples.iter().flat_map(|s| s.to_le_bytes()));
        std::fs::write(to, out).unwrap_or_else(|e| panic!("{to}: {e}"));
    }
}

/// Where what the player likes is kept, if there's anywhere.
fn kept() -> Option<std::path::PathBuf> {
    let var = |k: &str| std::env::var_os(k).filter(|v| !v.is_empty()).map(std::path::PathBuf::from);
    var("ABOVE_MERCY_HOME").or(var("SNAP_USER_COMMON")).or(var("XDG_CONFIG_HOME").map(|p| p.join("above-mercy"))).or(var("APPDATA").map(|p| p.join("Above Mercy"))).or(var("HOME").map(|p| p.join(".config/above-mercy")))
}

impl Volume {
    pub fn read() -> Volume {
        let said = kept().and_then(|p| std::fs::read_to_string(p.join("volume")).ok()).and_then(|s| s.trim().parse::<u8>().ok());
        Volume(said.unwrap_or(8).min(10))
    }

    pub fn keep(self) {
        if let Some(p) = kept() {
            let _ = std::fs::create_dir_all(&p);
            let _ = std::fs::write(p.join("volume"), self.0.to_string());
        }
    }
}

/// Runs a film's sound along with its pictures, and saves it once it's whole.
fn wind(film: Res<Film>, time: Res<Time>, tape: ResMut<Tape>, mut step: Local<u32>, mut done: Local<bool>, mut exit: MessageWriter<AppExit>) {
    let tape = tape.into_inner();
    let on = time.elapsed_secs() >= film.from;
    *step += on as u32;
    // from the step `film::roll` saves its first picture on
    let first = 6 + film.every;
    let whole = (film.frames * film.every * (RATE / 60) * 2) as usize;
    tape.roll(on && *step >= first && tape.samples.len() < whole);
    if tape.samples.len() >= whole && !*done {
        *done = true;
        if film.to.ends_with(".wav") {
            tape.save(&film.to);
            exit.write(AppExit::Success);
        } else {
            tape.save(&format!("{}/sound.wav", film.to));
        }
    }
}

/// Sound for playing, or with `tape` for a film.
pub fn plugin(app: &mut App, tape: bool) {
    let desk = Arc::new(Mutex::new(Desk { clips: CLIPS.iter().map(|_| None).collect(), volume: 0.0, ..default() }));
    let mixer = Mixer::new(desk.clone());
    if tape {
        read_all(&desk);
        app.insert_resource(Tape { mixer, samples: vec![] }).insert_resource(Volume(10)).add_systems(PostUpdate, wind.after(listen));
    } else {
        let d = desk.clone();
        // the picture never waits for it
        std::thread::spawn(move || read_all(&d));
        use bevy::audio::AddAudioSource;
        app.add_audio_source::<Speakers>();
        let speakers = app.world_mut().resource_mut::<Assets<Speakers>>().add(Speakers(Mutex::new(Some(mixer))));
        app.add_systems(Startup, move |mut commands: Commands| {
            commands.spawn(AudioPlayer(speakers.clone()));
        });
    }
    app.insert_resource(Sound::new(desk)).add_systems(PostUpdate, listen);
}

/// The game with nothing drawn, only heard (`--listen=`): the same flight a
/// film's pilot takes and the same story, many times faster than it plays.
pub fn alone(film: Film, asked: crate::Asked, wall: Wall, broken: Option<f32>, start: (Scene, f32), seed: u64) {
    use crate::pilot;
    let mut app = App::new();
    app.add_plugins(MinimalPlugins.set(bevy::app::ScheduleRunnerPlugin::run_loop(std::time::Duration::ZERO)))
        .insert_resource(bevy::time::TimeUpdateStrategy::ManualDuration(std::time::Duration::from_secs_f64(1.0 / 60.0)))
        .init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<ButtonInput<MouseButton>>()
        .add_message::<bevy::input::touch::TouchInput>()
        .init_resource::<Paused>()
        .init_resource::<crate::smooth::Cut>()
        .init_resource::<Breach>()
        .init_resource::<pilot::Sticks>()
        .insert_resource(crate::solid::Solid::read())
        .insert_resource(Mayhem::read())
        .insert_resource(Left(u32::MAX))
        .insert_resource(pilot::Pilot::new(Vec3::new(342.0, 262.0, 76.0), Vec2::new(1.33, -0.3)))
        .insert_resource(Story::new(Some(start), seed))
        .insert_resource(wall)
        .insert_resource(asked)
        .insert_resource(film)
        .add_systems(Update, (crate::play, crate::film::act, pilot::fly, pilot::follow, crate::story::tell, crate::breach::go_on).chain());
    app.world_mut().spawn((Camera3d::default(), Transform::default()));
    if let Some(s) = broken {
        app.insert_resource(crate::breach::Already(s));
    }
    plugin(&mut app, true);
    app.run();
}
