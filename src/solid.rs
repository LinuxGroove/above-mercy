//! What the pilot can't fly through. The dam's two faces and its top are sums;
//! everything else (rock, towers, roofs, streets) is a picture of how far each
//! spot in the air is from the nearest of it (`tools/bake/solid.py`).

use bevy::prelude::*;

use crate::breach::{Breach, goes, sill};
use crate::cracks::{HALF, TOP, face, on_face};
use crate::load;

/// How far off the picture still knows.
const FAR: f32 = 8.0;
/// How much room the pilot takes up, pack, boots and all.
pub const ROOM: f32 = 1.9;
/// How near something the camera goes.
const LENS: f32 = 0.45;
/// The town's own box in the picture.
const TOWN: usize = 2;

struct Grid {
    lo: Vec3,
    size: f32,
    dim: UVec3,
    from: usize,
}

#[derive(Resource)]
pub struct Solid {
    grids: Vec<Grid>,
    far: Vec<u8>,
}

impl Solid {
    pub fn read() -> Solid {
        let raw = zstd::decode_all(&load::bytes("bake/solid.z")[..]).expect("what's solid");
        let n = u32::from_le_bytes(raw[..4].try_into().unwrap()) as usize;
        let mut from = 0;
        let grids = raw[4..4 + n * 28]
            .chunks_exact(28)
            .map(|h| {
                let f = |k: usize| f32::from_le_bytes(h[k * 4..k * 4 + 4].try_into().unwrap());
                let u = |k: usize| u32::from_le_bytes(h[k * 4..k * 4 + 4].try_into().unwrap());
                let g = Grid { lo: Vec3::new(f(0), f(1), f(2)), size: f(3), dim: UVec3::new(u(4), u(5), u(6)), from };
                from += g.dim.element_product() as usize;
                g
            })
            .collect();
        Solid { grids, far: raw[4 + n * 28..].to_vec() }
    }

    /// How far a place is from anything in the picture, up to `FAR`.
    fn picture(&self, p: Vec3, flooded: bool) -> f32 {
        for (k, g) in self.grids.iter().enumerate() {
            let q = (p - g.lo) / g.size;
            if q.cmplt(Vec3::ZERO).any() || q.cmpge(g.dim.as_vec3() - 1.0).any() {
                continue;
            }
            // what stood in town goes with the water
            if k == TOWN && flooded {
                continue;
            }
            let i = q.floor().as_uvec3();
            let f = q - q.floor();
            let at = |x: u32, y: u32, z: u32| self.far[g.from + ((((i.z + z) * g.dim.y + i.y + y) * g.dim.x) + i.x + x) as usize] as f32;
            let row = |y: u32, z: u32| at(0, y, z) + (at(1, y, z) - at(0, y, z)) * f.x;
            let sheet = |z: u32| row(0, z) + (row(1, z) - row(0, z)) * f.y;
            return (sheet(0) + (sheet(1) - sheet(0)) * f.z) / 255.0 * FAR;
        }
        FAR
    }

    /// How far a place is from anything solid (up to `FAR`, less than 0 inside
    /// the dam), and the way straight off it.
    pub fn near(&self, p: Vec3, breach: &Breach) -> (f32, Vec3) {
        let mut best = (FAR, Vec3::Y);
        let r = Vec2::new(260.0 - p.x, -p.z);
        let w = r.y.atan2(r.x) * 215.0;
        let gap = breach.since.is_some_and(|t| {
            let at = Vec2::new(w * breach.side, p.y.min(TOP - 1.0));
            // the tower at the gap's end goes too
            (at.y > sill(at.x) && goes(at) < t) || (t > 3.4 && p.y > 180.0 && (55.0..82.0).contains(&at.x))
        });
        let r = r.length();
        if p.x < 262.0 && w.abs() < HALF + 6.0 && !gap {
            let (spot, off) = on_face(p);
            let (back, top) = (r - 260.0, p.y - TOP);
            let away = Vec3::new(p.x - 260.0, 0.0, p.z) / r.max(1.0);
            best = if off >= back && off >= top { (off, face(spot).1) } else if top >= back { (top, Vec3::Y) } else { (back, away) };
        }
        // what's on top of the wall goes with it
        if !(gap && r > 236.0 && r < 266.0) {
            let flooded = breach.since.is_some_and(|t| p.x < front(t) + 10.0);
            let d = self.picture(p, flooded);
            if d < best.0 {
                let e = 0.7;
                let slope = |a: Vec3| self.picture(p + a * e, flooded) - self.picture(p - a * e, flooded);
                let n = Vec3::new(slope(Vec3::X), slope(Vec3::Y), slope(Vec3::Z)).normalize_or(Vec3::Y);
                best = (d, n);
            }
        }
        best
    }

    /// Moves something on, and lets it slide along what it meets.
    pub fn go(&self, at: &mut Vec3, vel: &mut Vec3, dt: f32, breach: &Breach) {
        // never so far at once that it's through something before it's noticed
        let steps = (vel.length() * dt / 0.5).ceil().max(1.0);
        for _ in 0..steps as u32 {
            *at += *vel * dt / steps;
            for _ in 0..4 {
                let (d, n) = self.near(*at, breach);
                if d >= ROOM {
                    break;
                }
                *at += n * (ROOM - d + 0.002);
                *vel -= n * vel.dot(n).min(0.0);
            }
            // over water that rises under them, the jetpack takes them up
            let low = water(*at, breach);
            if at.y < low {
                at.y = low.min(at.y + 26.0 * dt / steps);
                vel.y = vel.y.max(0.0);
            }
        }
        // as far as the canyon goes
        *at = at.clamp(Vec3::new(-130.0, -5.0, -390.0), Vec3::new(1560.0, 330.0, 390.0));
    }

    /// How much of the way from the pilot to where the camera wants to be is
    /// clear.
    pub fn clear(&self, from: Vec3, to: Vec3, breach: &Breach) -> f32 {
        let long = from.distance(to);
        let mut s = 0.0;
        while s < long {
            let d = self.near(from.lerp(to, s / long), breach).0;
            if d < LENS {
                break;
            }
            s += (d - LENS).max(0.06);
        }
        (s / long).min(1.0)
    }
}

/// How far down the valley the flood is, a while after the dam gives way
/// (`front_x` in flood.wesl).
pub fn front(t: f32) -> f32 {
    if t < 21.25 { 100.0 + (t - 3.6) * 34.0 } else { 700.0 + (t - 21.25) * 24.0 }
}

/// How low the pilot gets over the lake, the river and the flood.
fn water(p: Vec3, breach: &Breach) -> f32 {
    let r = (260.0 - p.x).hypot(p.z);
    if r > 258.0 && p.x < 200.0 {
        // it bends down to go out through the gap
        let w = (-p.z).atan2(260.0 - p.x) * 215.0 * breach.side;
        let far = ((r - 258.0) / 60.0).min(1.0);
        let out = if breach.since.is_some_and(|t| t > 7.0) { (sill(w) + 14.0).min(202.0) } else { 202.0 };
        return out + (202.0 - out) * far * far;
    }
    match breach.since {
        Some(t) if t > 7.0 && p.x > 60.0 && p.x < front(t) + 4.0 => 34.0,
        _ => -5.0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cracks::Dice;

    /// Flies at everything, from everywhere, as hard as the jetpack goes.
    #[test]
    fn nothing_solid_lets_the_pilot_through() {
        let solid = Solid::read();
        let whole = Breach::default();
        let mut dice = Dice::new(3);
        let mut hits = 0;
        // open air by the dam, over it, by the powerhouse and over the town
        let starts = [(150.0, 160.0, 20.0), (60.0, 235.0, 0.0), (230.0, 60.0, 10.0), (90.0, 120.0, -70.0), (-20.0, 225.0, 60.0), (45.0, 238.0, -110.0), (1100.0, 60.0, -96.0), (1250.0, 50.0, 40.0)];
        for k in 0..320 {
            let mut at = Vec3::from(starts[k % starts.len()]);
            let side = |p: Vec3| on_face(p).1 > 0.0;
            for _ in 0..8 {
                let push = Vec3::new(dice.range(-1.0, 1.0), dice.range(-1.0, 0.5), dice.range(-1.0, 1.0)).normalize() * 28.0;
                for _ in 0..90 {
                    let mut vel = push;
                    let before = at;
                    solid.go(&mut at, &mut vel, 1.0 / 30.0, &whole);
                    let (d, _) = solid.near(at, &whole);
                    assert!(d > 0.9, "{d} m from something at {at}, coming from {before}");
                    assert!(at.distance(before) < 4.0, "thrown from {before} to {at}");
                    if at.y < 207.0 && before.y < 207.0 && at.x < 200.0 {
                        assert_eq!(side(before), side(at), "through the dam at {at} from {before}");
                    }
                    hits += (d < 2.0) as u32;
                }
            }
        }
        assert!(hits > 2000, "only {hits}");
    }

    #[test]
    fn the_gap_can_be_flown_through() {
        let solid = Solid::read();
        let gone = Breach { since: Some(20.0), side: 1.0 };
        let (mut at, mut vel) = (face(Vec2::new(8.0, 170.0)).0 + Vec3::X * 30.0, Vec3::NEG_X * 24.0);
        for _ in 0..90 {
            solid.go(&mut at, &mut vel, 1.0 / 30.0, &gone);
        }
        assert!(at.x < 5.0, "{at}");
    }
}
