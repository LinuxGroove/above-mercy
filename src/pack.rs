//! What the jetpack's parts are doing: nozzles that swing and open, turbines,
//! the outer engines and fins folding out, air brakes, the little side jets,
//! and starting up. Nothing here is drawn; `pilot.rs` puts the parts where
//! this says.

use bevy::prelude::*;

/// The parts in the order `tools/bake/pilot.py` packs them. All from `FAN` on
/// come in pairs, the right one first.
pub const HEAD: usize = 1;
pub const FAN: usize = 2;
pub const NOZZLE: usize = 4;
pub const OUTER: usize = 6;
pub const OUTER_FAN: usize = 8;
pub const OUTER_NOZZLE: usize = 10;
pub const BRAKE: usize = 12;
pub const FIN: usize = 14;
pub const PARTS: usize = 16;

/// When each engine lights after the pack is switched on, in seconds: the
/// inner pair, then the outer.
pub const LIGHTS: [f32; 4] = [0.75, 0.95, 1.45, 1.6];
/// How long full stick has to be held before the afterburners light.
const HOLD: f32 = 1.1;

/// Something moved by a motor: quick, and a touch past where it's going.
#[derive(Clone, Copy, Default)]
struct Servo {
    at: f32,
    speed: f32,
}

impl Servo {
    fn go(&mut self, to: f32, quick: f32, dt: f32) {
        self.speed += ((to - self.at) * quick * quick - self.speed * quick * 1.45) * dt;
        self.at += self.speed * dt;
    }
}

/// How the pilot is moving, as the pack feels it: to the right, up and ahead.
#[derive(Clone, Copy, Default)]
pub struct Feel {
    pub push: Vec3,
    pub speed: Vec3,
    /// Turning, in radians a second, to the left.
    pub turning: f32,
    pub thrust: f32,
    /// Flat out, 0 to 1.
    pub held: f32,
}

#[derive(Clone, Default)]
pub struct Pack {
    /// Seconds since it was switched on.
    pub on: f32,
    /// Seconds the stick has been hard over, and how far the afterburners are in.
    held: f32,
    pub boost: f32,
    /// How each nozzle points: to the side, and back.
    swing: [[Servo; 2]; 4],
    open: Servo,
    spread: Servo,
    brake: Servo,
    fins: Servo,
    trim: Servo,
    head: [Servo; 2],
    turned: f32,
    /// The side jets, by which way each blows: right, left, back and ahead.
    pub puffs: [f32; 4],
    was: Vec3,
}

impl Pack {
    /// Already running, as if it had been for a while.
    pub fn running() -> Pack {
        Pack { on: 60.0, ..default() }
    }

    /// Whether the afterburners are lit.
    pub fn burning(&mut self, hard: bool, dt: f32) -> f32 {
        self.held = if hard { self.held + dt } else { 0.0 };
        let to = if self.held > HOLD { 1.0 } else { 0.0 };
        // they light at once and die away
        self.boost += (to - self.boost) * (1.0 - (-dt * if to > 0.5 { 5.0 } else { 2.2 }).exp());
        self.boost
    }

    pub fn step(&mut self, f: Feel, dt: f32) {
        if dt <= 0.0 {
            return;
        }
        self.on += dt;
        let up = self.spool();
        self.turned = (self.turned + dt * up * (9.0 + 34.0 * f.thrust + 20.0 * self.boost)) % (std::f32::consts::TAU * 64.0);
        // before it lights it swings each nozzle round once, to see they're free
        let test = ((self.on - 0.1) / 1.3).clamp(0.0, 1.0);
        let check = (test * std::f32::consts::TAU).sin() * (1.0 - (2.0 * test - 1.0).powi(8));
        for (k, n) in self.swing.iter_mut().enumerate() {
            let side = if k % 2 == 0 { 1.0 } else { -1.0 };
            let reach = if k < 2 { 0.32 } else { 0.44 };
            // turning is one side pushing ahead and the other back
            let to = Vec2::new(f.push.x * 0.017, f.push.z * 0.017 + f.turning * side * 0.16) + Vec2::new(check * 0.25 * side, check * 0.25);
            let to = to.clamp_length_max(reach);
            n[0].go(to.x, 15.0, dt);
            n[1].go(to.y, 15.0, dt);
        }
        // shut down small to idle, wide open for the afterburners
        let open = -0.55 + 0.75 * f.thrust + 0.75 * self.boost + 0.7 * (test * std::f32::consts::PI).sin();
        self.open.go(open.clamp(-0.6, 1.0), 13.0, dt);
        let flat = Vec2::new(f.speed.x, f.speed.z);
        let fast = flat.length();
        let slowing = (-Vec2::new(f.push.x, f.push.z).dot(flat) / fast.max(1.0) / 16.0 - 0.25).clamp(0.0, 1.0) * ((fast - 5.0) / 7.0).clamp(0.0, 1.0);
        self.brake.go(slowing.sqrt(), 12.0, dt);
        let ahead = ((fast - 9.0) / 12.0).clamp(0.0, 1.0);
        self.spread.go(0.45 * ahead + 0.55 * self.boost - 0.5 * slowing, 7.0, dt);
        self.fins.go(ahead.max(slowing), 8.0, dt);
        self.trim.go((f.push.x * 0.02 + f.turning * 0.25).clamp(-0.5, 0.5), 12.0, dt);
        self.head[0].go((f.turning * 0.22).clamp(-0.42, 0.42), 7.0, dt);
        self.head[1].go((f.speed.y * 0.012).clamp(-0.22, 0.22), 6.0, dt);
        // a puff whenever the way it's pushed changes all at once
        let kick = f.push - self.was;
        self.was += kick * (1.0 - (-7.0 * dt).exp());
        let ways = [-kick.x, kick.x, kick.z, -kick.z];
        for (p, k) in self.puffs.iter_mut().zip(ways) {
            let to = ((k - 9.0) / 16.0).clamp(0.0, 1.0) * up;
            *p += (to - *p) * (1.0 - (-dt * if to > *p { 40.0 } else { 7.0 }).exp());
        }
    }

    /// How far the turbines have come up to speed.
    fn spool(&self) -> f32 {
        let t = (self.on / 2.2).clamp(0.0, 1.0);
        t * t * (3.0 - 2.0 * t)
    }

    /// How hard an engine burns, against how hard it's asked to, and how cold
    /// it still is: it lights with a bang, orange, and settles to blue.
    /// Whether the afterburners are on, or on their way in.
    pub fn boosting(&self) -> bool {
        self.held > HOLD
    }

    pub fn lit(&self, engine: usize) -> (f32, f32) {
        let t = self.on - LIGHTS[engine];
        if t < 0.0 {
            return (0.0, 1.0);
        }
        (1.0 - 0.55 * (-t * 2.4).exp() + 1.5 * (-t * 9.0).exp(), (-t * 2.6).exp())
    }

    /// How wide the nozzles stand, and how hot they glow.
    pub fn nozzles(&self, thrust: f32) -> (f32, f32) {
        (self.open.at, self.spool() * (0.35 + 0.6 * thrust + 1.2 * self.boost))
    }

    /// How a part has moved from where it was modelled, in the pilot's own
    /// space: `about` is what each turns about, and `up` the way the pack is.
    pub fn place(&self, part: usize, about: &[Vec3], up: Vec3) -> Transform {
        let round = |k: usize, turn: Quat| Transform { translation: about[k] - turn * about[k], rotation: turn, scale: Vec3::ONE };
        let k = part % 2;
        let side = if k == 0 { 1.0 } else { -1.0 };
        let back = |a: f32| Quat::from_axis_angle(up, -a * side);
        // the outer engines swing on the inner ones, back for speed
        let outer = round(OUTER + k, back(0.62 * self.spread.at));
        let nozzle = |n: usize| {
            let [x, y] = [self.swing[n][0].at, self.swing[n][1].at];
            Quat::from_rotation_x(-y) * Quat::from_rotation_z(-x)
        };
        match part - if part < FAN { 0 } else { k } {
            HEAD => round(HEAD, Quat::from_rotation_y(self.head[0].at) * Quat::from_rotation_x(self.head[1].at)),
            FAN => round(part, Quat::from_axis_angle(up, self.turned * side)),
            NOZZLE => round(part, nozzle(k)),
            OUTER => outer,
            OUTER_FAN => outer * round(part, Quat::from_axis_angle(up, -self.turned * 1.3 * side)),
            OUTER_NOZZLE => outer * round(part, nozzle(2 + k)),
            BRAKE => round(part, Quat::from_rotation_x(-0.95 * self.brake.at)),
            // folded back along its engine until there's speed to steer by
            FIN => outer * round(part, back(1.5 * (1.0 - self.fins.at) - 0.35 * self.spread.at * self.fins.at) * Quat::from_rotation_x(self.trim.at * side)),
            _ => Transform::IDENTITY,
        }
    }

    /// How much the fin tips draw vapor.
    pub fn vapor(&self, speed: f32) -> f32 {
        (((speed - 19.0) / 9.0).clamp(0.0, 1.0) + 0.5 * self.trim.at.abs()).min(1.0) * self.fins.at.clamp(0.0, 1.0) * ((speed - 12.0) / 8.0).clamp(0.0, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn flown(f: Feel, seconds: f32) -> Pack {
        let mut p = Pack::running();
        for _ in 0..(seconds * 60.0) as u32 {
            p.step(f, 1.0 / 60.0);
        }
        p
    }

    #[test]
    fn the_nozzles_push_the_way_the_pilot_goes() {
        let about = [Vec3::ZERO; PARTS];
        let down = |p: &Pack, part: usize| p.place(part, &about, Vec3::Y).rotation * Vec3::NEG_Y;
        // to go ahead (-z) and right (+x), what comes out goes back and left
        let p = flown(Feel { push: Vec3::new(20.0, 0.0, 20.0), thrust: 1.0, ..default() }, 1.0);
        for part in [NOZZLE, NOZZLE + 1] {
            let d = down(&p, part);
            assert!(d.z > 0.1 && d.x < -0.1 && d.y < -0.8, "{d}");
        }
        // turning left, the right side pushes ahead and the left back
        let p = flown(Feel { turning: 1.5, thrust: 0.7, ..default() }, 1.0);
        assert!(down(&p, NOZZLE).z > 0.1 && down(&p, NOZZLE + 1).z < -0.1);
    }

    #[test]
    fn the_brakes_open_only_to_slow_down() {
        let going = Feel { speed: Vec3::new(0.0, 0.0, 22.0), thrust: 1.0, ..default() };
        assert!(flown(going, 1.0).brake.at < 0.05);
        assert!(flown(Feel { push: Vec3::new(0.0, 0.0, -30.0), ..going }, 1.0).brake.at > 0.8);
    }

    #[test]
    fn it_starts_from_cold_and_settles() {
        let mut p = Pack::default();
        assert_eq!(p.lit(0).0, 0.0);
        for _ in 0..600 {
            p.step(Feel { thrust: 0.7, ..default() }, 1.0 / 60.0);
            for n in &p.swing {
                assert!(n[0].at.abs() < 0.6 && n[1].at.abs() < 0.6);
            }
        }
        for k in 0..4 {
            let (much, cold) = p.lit(k);
            assert!((much - 1.0).abs() < 0.01 && cold < 0.01);
        }
        assert!(p.swing[0][0].at.abs() < 0.01);
    }

    #[test]
    fn afterburners_need_the_stick_held() {
        let mut p = Pack::running();
        for _ in 0..50 {
            p.burning(true, 1.0 / 60.0);
        }
        assert!(p.boost < 0.01);
        for _ in 0..90 {
            p.burning(true, 1.0 / 60.0);
        }
        assert!(p.boost > 0.9);
    }
}
