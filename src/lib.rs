//! Above Mercy: hold a failing dam together from a jetpack.

mod air;
mod cracks;
mod film;
mod hud;
mod load;
mod look;
mod pilot;
mod smooth;
mod surfaces;
mod touch;
mod water;

use bevy::app::ScheduleRunnerPlugin;
use bevy::camera::{Exposure, Hdr, RenderTarget};
use bevy::core_pipeline::tonemapping::{DebandDither, Tonemapping};
use bevy::post_process::bloom::{Bloom, BloomCompositeMode, BloomPrefilter};
use bevy::prelude::*;
use bevy::render::RenderPlugin;
use bevy::render::render_resource::{TextureFormat, TextureUsages};
use bevy::render::view::screenshot::{Screenshot, save_to_disk};
use bevy::window::{ExitCondition, PresentMode, WindowResolution};
use bevy::winit::WinitPlugin;
use std::time::Duration;

/// What the command line asked for.
#[derive(Resource, Clone)]
struct Asked {
    size: UVec2,
    /// Draws without a window, saves this picture and stops.
    shot: Option<String>,
    /// How many frames to draw first.
    after: u32,
    /// Where the camera is and what it looks at, in the bake's own terms
    /// (z up), and its lens in millimetres.
    view: [f32; 7],
    exposure: f32,
    /// Flies round for this many frames with the dam breaking, timing them.
    bench: Option<u32>,
}

/// The game. On Android this is the entry point, and the command line is empty.
#[cfg_attr(target_os = "android", bevy_main)]
pub fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let opt = |k: &str| args.iter().find_map(|a| a.strip_prefix(&format!("--{k}=")).map(str::to_string));
    let mut view = [345.0, -75.0, 262.0, 10.0, 10.0, 150.0, 19.0];
    if let Some(v) = opt("view") {
        v.split(',').zip(&mut view).for_each(|(s, d)| *d = s.trim().parse().unwrap_or(*d));
    }
    let size = opt("size").and_then(|s| s.split_once('x').and_then(|(w, h)| Some(UVec2::new(w.parse().ok()?, h.parse().ok()?)))).unwrap_or(UVec2::new(1920, 1080));
    let bench = opt("bench").and_then(|v| v.parse::<u32>().ok());
    let asked = Asked {
        size,
        shot: opt("shot").or(opt("film")),
        after: bench.map(|n| n + WARM).or(opt("after").and_then(|v| v.parse().ok())).unwrap_or(4),
        view,
        bench,
        exposure: opt("exposure").and_then(|v| v.parse().ok()).unwrap_or(-2.65),
    };
    // how long the dam lasts with nobody helping: --sim=how many seeds
    if let Some(n) = opt("sim").and_then(|v| v.parse::<u64>().ok()) {
        std::thread::scope(|s| {
            for seed in 0..n {
                s.spawn(move || {
                    let mut w = cracks::Wall::new(seed);
                    let mut half = 0.0;
                    while !w.over() && w.time < 1800.0 {
                        w.step(1.0 / 30.0);
                        if w.strength > 50.0 {
                            half = w.time;
                        }
                    }
                    println!("seed {seed}: half gone at {half:.0} s, all at {:.0} s, {} cracks, {} leaks", w.time, w.cracks.len(), w.leaks.len());
                });
            }
        });
        return;
    }
    let mut wall = cracks::Wall::new(opt("seed").and_then(|v| v.parse().ok()).unwrap_or(57));
    // skips ahead: the dam as it would be with nobody looking after it
    let ahead: f32 = opt("ahead").and_then(|v| v.parse().ok()).unwrap_or(0.0);
    while wall.time < ahead {
        wall.step(0.1);
    }
    wall.draw(usize::MAX);
    println!("{:.0} s: {} cracks, {} leaks, strength {:.1}", wall.time, wall.cracks.len(), wall.leaks.len(), wall.strength);
    wall.patches.clear();
    let film = opt("film").map(|to| {
        std::fs::create_dir_all(&to).expect("somewhere to put the film");
        let num = |k: &str, or: f32| opt(k).and_then(|v| v.parse().ok()).unwrap_or(or);
        film::Film { to, frames: (num("seconds", 24.0) * film::RATE) as u32, from: num("from", 0.0), target: default() }
    });
    let asked_shot_none = asked.shot.is_none();
    let hud = asked.shot.is_none() || args.iter().any(|a| a == "--hud");
    let mut app = App::new();
    let mut plugins = DefaultPlugins.build();
    if asked.shot.is_some() {
        plugins = plugins.set(WindowPlugin { primary_window: None, exit_condition: ExitCondition::DontExit, ..default() }).disable::<WinitPlugin>();
        // a picture waits for its shaders
        plugins = plugins.set(RenderPlugin { synchronous_pipeline_compilation: true, ..default() });
        // time runs evenly however long a frame takes
        app.insert_resource(bevy::time::TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)));
        app.add_plugins(ScheduleRunnerPlugin::run_loop(Duration::ZERO));
    } else {
        plugins = plugins.set(WindowPlugin {
            primary_window: Some(Window { title: "Above Mercy".into(), resolution: WindowResolution::new(size.x, size.y), present_mode: PresentMode::Fifo, ..default() }),
            ..default()
        });
    }
    app.insert_resource(ClearColor(Color::BLACK))
        .add_systems(Update, play)
        .insert_resource(look::ScanSize(opt("scans").and_then(|v| v.parse().ok()).unwrap_or(if cfg!(target_os = "android") { 1024 } else { 2048 })))
        .insert_resource(water::Spray { quads: opt("spray").and_then(|v| v.parse().ok()).unwrap_or(if cfg!(target_os = "android") { 300 } else { 600 }), warm: if ahead > 0.0 { 60 } else { 0 } })
        .insert_resource(wall)
        .insert_resource(if asked.shot.is_some() && film.is_none() {
            let v = asked.view;
            pilot::Pilot::posed(turned(v[0], v[1], v[2]), turned(v[3], v[4], v[5]))
        } else {
            if film.is_some() { pilot::Pilot::new(Vec3::new(342.0, 262.0, 76.0), Vec2::new(1.33, -0.3)) } else { pilot::Pilot::new(Vec3::new(150.0, 160.0, 20.0), Vec2::new(1.4, -0.1)) }
        })
        .insert_resource(asked)
        .add_plugins(plugins)
        .add_plugins((look::plugin, surfaces::plugin, air::plugin, water::plugin, pilot::plugin, smooth::plugin))
        .add_systems(Startup, camera)
        .add_systems(Update, shot.run_if(|a: Res<Asked>, f: Option<Res<film::Film>>| a.shot.is_some() && f.is_none()))
        .add_systems(Update, film::roll.run_if(resource_exists::<film::Film>));
    if let Some(f) = film {
        app.insert_resource(f);
    }
    if bench.is_some() {
        app.add_plugins(bevy::render::diagnostic::RenderDiagnosticsPlugin).add_systems(Update, time_it);
    }
    if hud {
        app.add_plugins(hud::plugin);
    }
    // a phone or tablet flies by touch; elsewhere the controls show when a screen is touched
    let touching = args.iter().any(|a| a == "--touch");
    if asked_shot_none || touching {
        app.add_plugins(touch::plugin);
        // --touch also shows them from the start, for a picture
        if touching {
            app.world_mut().resource_mut::<touch::Touch>().show();
        }
    }
    app.run();
}

/// The bake's z-up places in the game's y-up world.
pub fn turned(x: f32, y: f32, z: f32) -> Vec3 {
    Vec3::new(x, z, -y)
}

#[derive(Resource)]
struct Shot(Handle<Image>);

fn camera(mut commands: Commands, asked: Res<Asked>, mut images: ResMut<Assets<Image>>, film: Option<ResMut<film::Film>>) {
    let v = asked.view;
    let aspect = asked.size.x as f32 / asked.size.y as f32;
    let fov = 2.0 * (18.0 / v[6] / aspect).atan();
    let mut cam = commands.spawn((
        Camera3d { depth_texture_usages: (TextureUsages::RENDER_ATTACHMENT | TextureUsages::TEXTURE_BINDING).into(), ..default() },
        Hdr,
        Msaa::Off,
        Projection::Perspective(PerspectiveProjection { fov, aspect_ratio: aspect, near: 0.1, far: 60000.0, ..default() }),
        Transform::from_translation(turned(v[0], v[1], v[2])).looking_at(turned(v[3], v[4], v[5]), Vec3::Y),
        // light in the bake's own units; the grade does the exposure
        Exposure { ev100: -(1.2f32.log2()) },
        Tonemapping::None,
        DebandDither::Disabled,
        Bloom { intensity: 0.06, low_frequency_boost: 0.5, prefilter: BloomPrefilter { threshold: 0.0, threshold_softness: 0.0 }, composite_mode: BloomCompositeMode::EnergyConserving, ..default() },
        air::Air { haze: Vec4::new(2.2e-4, 1.0 / 300.0, 1.0, 0.0), ..default() },
        smooth::Smooth::default(),
        air::Grade::film(asked.exposure),
        IsDefaultUiCamera,
    ));
    if asked.shot.is_some() {
        let mut im = Image::new_target_texture(asked.size.x, asked.size.y, TextureFormat::Rgba8UnormSrgb, None);
        im.texture_descriptor.usage |= TextureUsages::COPY_SRC;
        let h = images.add(im);
        cam.insert(RenderTarget::Image(h.clone().into()));
        if let Some(mut f) = film {
            f.target = h.clone();
        }
        commands.insert_resource(Shot(h));
    }
}

fn shot(mut commands: Commands, asked: Res<Asked>, target: Res<Shot>, mut frame: Local<u32>, waiting: Query<&Screenshot>, mut exit: MessageWriter<AppExit>) {
    *frame += 1;
    if *frame == asked.after {
        commands.spawn(Screenshot::image(target.0.clone())).observe(save_to_disk(asked.shot.clone().unwrap()));
    } else if *frame > asked.after + 2 && waiting.is_empty() {
        exit.write(AppExit::Success);
    }
}

/// Runs the dam's troubles in even steps.
fn play(time: Res<Time>, asked: Res<Asked>, film: Option<Res<film::Film>>, mut wall: ResMut<cracks::Wall>, mut left: Local<f32>) {
    if (asked.shot.is_some() && asked.bench.is_none() && film.is_none()) || wall.over() {
        return;
    }
    *left = (*left + time.delta_secs()).min(0.1);
    while *left >= 1.0 / 60.0 {
        wall.step(1.0 / 60.0);
        *left -= 1.0 / 60.0;
    }
}

/// Frames drawn before the timing starts.
const WARM: u32 = 60;

/// Turns the camera about the dam and writes down how long frames take.
fn time_it(asked: Res<Asked>, mut frame: Local<u32>, mut last: Local<Option<std::time::Instant>>, mut took: Local<Vec<f32>>, mut cam: Query<&mut Transform, With<Camera3d>>, store: Res<bevy::diagnostic::DiagnosticsStore>) {
    *frame += 1;
    let now = std::time::Instant::now();
    if let Some(l) = last.replace(now)
        && *frame > WARM
    {
        took.push((now - l).as_secs_f32() * 1000.0);
    }
    let v = asked.view;
    let a = (*frame as f32 / asked.after as f32 * std::f32::consts::TAU).sin() * 0.12;
    for mut t in &mut cam {
        let (eye, to) = (turned(v[0], v[1], v[2]), turned(v[3], v[4], v[5]));
        *t = Transform::from_translation(to + Quat::from_rotation_y(a) * (eye - to)).looking_at(to, Vec3::Y);
    }
    if *frame == asked.after - 1 {
        let mean = took.iter().sum::<f32>() / took.len() as f32;
        took.sort_by(f32::total_cmp);
        let at = |q: f32| took[((took.len() - 1) as f32 * q) as usize];
        println!("{}x{}: {:.2} ms a frame ({:.0} fps), median {:.2}, slowest 1% {:.2}, worst {:.2}", asked.size.x, asked.size.y, mean, 1000.0 / mean, at(0.5), at(0.99), at(1.0));
        let mut parts: Vec<(String, f64)> = store.iter().filter(|d| d.path().as_str().contains("elapsed")).filter_map(|d| Some((d.path().as_str().to_string(), d.average()?))).collect();
        parts.sort_by(|a, b| b.1.total_cmp(&a.1));
        for (n, t) in parts.iter().filter(|p| p.1 > 0.02) {
            println!("  {t:7.3} ms  {n}");
        }
    }
}
