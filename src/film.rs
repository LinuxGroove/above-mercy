//! A stand-in at the controls: flies a short take of the game through the same
//! sticks a player has, and saves every frame of it.

use bevy::prelude::*;
use bevy::render::view::screenshot::{Screenshot, save_to_disk};

use crate::cracks::{Wall, face};
use crate::pilot::{Pilot, Sticks, ahead, eye};

/// `--film=folder`: what to save, how many frames, and from which second on.
#[derive(Resource, Clone)]
pub struct Film {
    pub to: String,
    pub frames: u32,
    /// Every how many of the game's sixtieths of a second one is saved.
    pub every: u32,
    pub from: f32,
    pub target: Handle<Image>,
}

/// The crack the take is about: its points, from one end to the other.
#[derive(Default)]
pub struct Part {
    path: Vec<Vec2>,
    /// How fast the view is turning, in radians a second.
    turning: Vec2,
    /// Seconds since the dam gave way.
    over: f32,
}

pub fn act(film: Option<Res<Film>>, time: Res<Time>, pilot: Res<Pilot>, wall: Res<Wall>, mut sticks: ResMut<Sticks>, mut part: Local<Part>) {
    if film.is_none() {
        return;
    }
    let t = time.elapsed_secs();
    let over = wall.over();
    if part.path.is_empty() && !over {
        // a leak worth stopping, out in the sun and not under a bigger one's water
        let under = |l: &crate::cracks::Leak| wall.leaks.iter().any(|m| m.at.y > l.at.y + 2.0 && (m.at.x - l.at.x).abs() < 9.0 + 16.0 * m.power);
        let size = |l: &crate::cracks::Leak| if under(l) { 0.0 } else { l.power.min(0.8) };
        let Some(l) = wall.leaks.iter().filter(|l| l.at.x < 20.0 && l.at.y > 90.0).max_by(|a, b| size(a).total_cmp(&size(b))) else { return };
        info!("the take seals the leak at {:?}, power {:.2}", l.at, l.power);
        let c = &wall.cracks[l.crack];
        let near: Vec<Vec2> = c.path.iter().copied().filter(|p| p.distance(l.at) < 7.0).collect();
        part.path = near;
    }
    let (to, see, fire) = if over {
        // well out of its way, backing off as it goes
        part.over += time.delta_secs();
        let s = part.over;
        (Vec3::new(165.0 + 7.0 * s, 222.0 + 2.2 * s, 45.0), Vec3::new(10.0, 158.0, -2.0), false)
    } else {
        let n = part.path.len();
        let mid = part.path[n / 2];
        // where to be and what to look at, scene by scene
        let (work, _) = (part.path[(((t - 10.5) / 7.5).clamp(0.0, 0.999) * n as f32) as usize], 0);
        let (p, out) = face(work);
        let (m, _) = face(mid);
        let side = out.cross(Vec3::Y).normalize();
        if t < 1.6 {
            (Vec3::new(330.0, 262.0, 74.0), Vec3::new(10.0, 150.0, -10.0), false)
        } else if t < 10.0 {
            (m + out * 13.0 + side * 9.0 + Vec3::Y * 4.0, p, false)
        } else if t < 18.5 {
            (p + out * 11.0 + side * 7.0 + Vec3::Y * 3.0, p, true)
        } else if t < 21.0 {
            (m + out * 45.0 + side * 10.0 + Vec3::Y * 25.0, m + Vec3::Y * 5.0, false)
        } else {
            (Vec3::new(75.0, 246.0, -40.0), Vec3::new(-250.0, 215.0, 30.0), false)
        }
    };
    let gap = to - pilot.at;
    let flat = Vec3::new(-pilot.look.x.sin(), 0.0, -pilot.look.x.cos());
    let right = Vec3::new(-flat.z, 0.0, flat.x);
    let want = gap * 0.9 - pilot.vel * 0.15;
    let push = Vec3::new(want.dot(right) / 24.0, want.y / 15.0, want.dot(flat) / 24.0);
    sticks.go = push.clamp(Vec3::splat(-1.0), Vec3::ONE);
    let d = (see - eye(&pilot)).normalize();
    let now = ahead(pilot.look);
    let round = (-d.x).atan2(-d.z) - (-now.x).atan2(-now.z);
    let round = (round + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
    let up = d.y.asin() - now.y.asin();
    let dt = time.delta_secs();
    // eased in as well as out, as a careful hand would: a turn that starts at
    // once is a jolt
    let (quick, soft) = if fire { (3.0, 9.0) } else { (1.5, 3.5) };
    let want = (Vec2::new(round, up) * quick).clamp_length_max(0.8);
    let turning = part.turning + (want - part.turning) * (1.0 - (-soft * dt).exp());
    part.turning = turning;
    sticks.turn = turning * dt;
    sticks.fire = fire && t > 10.6;
}

pub fn roll(mut commands: Commands, film: Res<Film>, time: Res<Time>, mut cams: Query<&mut Camera, With<Camera3d>>, mut frame: Local<u32>, mut step: Local<u32>, waiting: Query<&Screenshot>, mut exit: MessageWriter<AppExit>) {
    let on = time.elapsed_secs() >= film.from;
    for mut c in &mut cams {
        if c.is_active != on {
            c.is_active = on;
        }
    }
    if !on {
        return;
    }
    *step += 1;
    // a few to fill the picture in, then as often as asked
    if *step > 6 && (*step).is_multiple_of(film.every) && *frame < film.frames {
        commands.spawn(Screenshot::image(film.target.clone())).observe(save_to_disk(format!("{}/{:05}.png", film.to, *frame)));
        *frame += 1;
    } else if *frame >= film.frames && waiting.is_empty() {
        exit.write(AppExit::Success);
    }
}
