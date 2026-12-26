//! Above Mercy: hold a failing dam together from a jetpack.

mod air;
mod breach;
mod cars;
mod cliffs;
mod cracks;
mod film;
mod hints;
mod hud;
mod load;
mod look;
mod mayhem;
mod mixer;
mod pack;
mod pause;
mod people;
mod pilot;
mod smooth;
mod solid;
mod sound;
mod story;
mod surfaces;
mod touch;
mod town;
mod water;

use bevy::app::ScheduleRunnerPlugin;
use bevy::camera::{Exposure, Hdr, RenderTarget};
use bevy::core_pipeline::tonemapping::{DebandDither, Tonemapping};
use bevy::post_process::bloom::{Bloom, BloomCompositeMode, BloomPrefilter};
use bevy::prelude::*;
use bevy::render::RenderPlugin;
use bevy::render::render_resource::{TextureFormat, TextureUsages};
use bevy::render::view::screenshot::{Screenshot, save_to_disk};
use bevy::render::settings::{MemoryHints, WgpuFeatures, WgpuSettings};
use bevy::window::{ExitCondition, PresentMode, WindowMode, WindowResolution};
use bevy::winit::WinitPlugin;
use std::time::Duration;

/// Which build this is (build.rs).
pub const VERSION: &str = env!("ABOVE_MERCY_VERSION");

/// Whether this is a phone or a tablet: smaller scans and less spray.
const PHONE: bool = cfg!(target_os = "android");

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

/// What the game was started with: the command line, or on Android, which has
/// none, what android/ read from `args.txt` (ABOVE_MERCY_ARGS).
fn launch_args() -> Vec<String> {
    let more = std::env::var("ABOVE_MERCY_ARGS").unwrap_or_default();
    std::env::args().skip(1).chain(more.split_whitespace().map(str::to_string)).collect()
}

/// Plays the game, or does what the command line asks instead.
pub fn run() {
    let args = launch_args();
    if args.iter().any(|a| a == "--version") {
        println!("{}", VERSION);
        return;
    }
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
    let seed = opt("seed").and_then(|v| v.parse().ok()).unwrap_or(57);
    let mut wall = cracks::Wall::new(seed);
    // skips ahead: the dam as it would be with nobody looking after it
    let ahead: f32 = opt("ahead").and_then(|v| v.parse().ok()).unwrap_or(0.0);
    while wall.time < ahead {
        wall.step(0.1);
    }
    // starts with the dam gone: --broken=how many seconds ago
    let broken = opt("broken").and_then(|v| v.parse::<f32>().ok());
    if broken.is_some() {
        wall.strength = 0.0;
    }
    wall.draw(usize::MAX);
    println!("Above Mercy {}", VERSION);
    println!("{:.0} s: {} cracks, {} leaks, strength {:.1}", wall.time, wall.cracks.len(), wall.leaks.len(), wall.strength);
    wall.patches.clear();
    let film = opt("film").map(|to| {
        std::fs::create_dir_all(&to).expect("somewhere to put the film");
        let num = |k: &str, or: f32| opt(k).and_then(|v| v.parse().ok()).unwrap_or(or);
        // 30 frames a second, or with --rate=60 every one the game steps
        let every = if num("rate", 30.0) > 45.0 { 1 } else { 2 };
        film::Film { to, frames: (num("seconds", 24.0) * 60.0) as u32 / every, every, from: num("from", 0.0), target: default() }
    });
    // only what there is to hear, as fast as it goes: --listen=sound.wav
    if let Some(to) = opt("listen") {
        let start = opt("scene").and_then(|s| story::named(&s)).unwrap_or((story::Scene::Flying, 0.0));
        let seconds = opt("seconds").and_then(|v| v.parse().ok()).unwrap_or(60.0);
        let from = opt("from").and_then(|v| v.parse().ok()).unwrap_or(0.0);
        let film = film::Film { to, frames: (seconds * 60.0) as u32, every: 1, from, target: default() };
        return sound::alone(film, asked, wall, broken, start, seed);
    }
    let plays = asked.shot.is_none() && bench.is_none();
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
            primary_window: Some(Window {
                title: "Above Mercy".into(),
                resolution: WindowResolution::new(size.x, size.y),
                present_mode: PresentMode::Fifo,
                mode: if PHONE || opt("size").is_none() && !args.iter().any(|a| a == "--windowed") { WindowMode::BorderlessFullscreen(MonitorSelection::Primary) } else { WindowMode::Windowed },
                ..default()
            }),
            ..default()
        });
        if PHONE {
            // some phones' drivers stop the game while they build Bevy's
            // shaders for culling on the graphics chip (bevyengine/bevy#25788);
            // without this feature it never makes them
            let wgpu = WgpuSettings { memory_hints: MemoryHints::MemoryUsage, disabled_features: Some(WgpuFeatures::INDIRECT_FIRST_INSTANCE), ..default() };
            plugins = plugins.set(RenderPlugin { render_creation: wgpu.into(), ..default() });
        }
    }
    app.insert_resource(ClearColor(Color::NONE))
        .add_systems(Update, play)
        .insert_resource(look::ScanSize(opt("scans").and_then(|v| v.parse().ok()).unwrap_or(if PHONE { 512 } else { 2048 })))
        .insert_resource(water::Spray { quads: opt("spray").and_then(|v| v.parse().ok()).unwrap_or(if PHONE { 120 } else { 600 }), warm: if ahead > 0.0 || broken.is_some() { 60 } else { 0 } })
        .insert_resource(wall)
        .insert_resource(if asked.shot.is_some() && film.is_none() {
            let v = asked.view;
            let mut p = pilot::Pilot::posed(turned(v[0], v[1], v[2]), turned(v[3], v[4], v[5]));
            // what the pack thinks it's doing: pushed right, up, ahead, how
            // fast ahead, turning, afterburners, and seconds since it started
            if let Some(f) = opt("flying") {
                let f: Vec<f32> = f.split(',').map(|n| n.parse().expect("--flying=right,up,ahead,speed,turning,boost,on")).collect();
                p.pretend = Some(pack::Feel { push: Vec3::new(f[0], f[1], f[2]), speed: Vec3::Z * f[3], turning: f[4], thrust: 0.55 + 0.35 * (f[1].max(0.0) + f[2].abs()) / 20.0, held: f[5] });
                let feel = p.pretend.unwrap();
                for _ in 0..240 {
                    p.pack.burning(f[5] > 0.5, 1.0 / 60.0);
                    p.pack.step(feel, 1.0 / 60.0);
                }
                p.pack.on = f[6];
                p.thrust = feel.thrust;
                // close by, in the middle of the picture
                p.at = turned(v[0], v[1], v[2]) + (turned(v[3], v[4], v[5]) - turned(v[0], v[1], v[2])).normalize() * 3.0;
            }
            p
        } else {
            if film.is_some() { pilot::Pilot::new(Vec3::new(342.0, 262.0, 76.0), Vec2::new(1.33, -0.3)) } else { pilot::Pilot::new(Vec3::new(150.0, 160.0, 20.0), Vec2::new(1.4, -0.1)) }
        })
        .insert_resource(asked)
        .add_plugins(plugins)
        .add_plugins((look::plugin, surfaces::plugin, breach::plugin, air::plugin, water::plugin, pilot::plugin, smooth::plugin, town::plugin, cars::plugin, cliffs::plugin, mayhem::plugin, people::plugin))
        .add_systems(Startup, camera)
        .add_systems(Update, shot.run_if(|a: Res<Asked>, f: Option<Res<film::Film>>| a.shot.is_some() && f.is_none()))
        .add_systems(Update, film::roll.run_if(resource_exists::<film::Film>));
    app.insert_resource(sound::Volume::read());
    if plays || film.is_some() {
        sound::plugin(&mut app, film.is_some());
    }
    if let Some(s) = broken {
        app.insert_resource(breach::Already(s));
    }
    if let Some(f) = film {
        app.insert_resource(f);
    }
    if bench.is_some() {
        app.add_plugins(bevy::render::diagnostic::RenderDiagnosticsPlugin).add_systems(Update, time_it);
    }
    // to find out what costs what: --without=town,trees,cars,cliffs,rock,flood,people
    if let Some(names) = opt("without") {
        let without = |n: &str| names.split(',').any(|m| m == n);
        let on = |yes: bool| move || yes;
        app.add_systems(
            Update,
            (
                leave_out::<town::TownMaterial>.run_if(on(without("town"))),
                leave_out::<town::TreeMaterial>.run_if(on(without("trees"))),
                leave_out::<cars::CarMaterial>.run_if(on(without("cars"))),
                leave_out::<cliffs::CliffMaterial>.run_if(on(without("cliffs"))),
                leave_out::<look::RockMaterial>.run_if(on(without("rock"))),
                leave_out::<breach::TorrentMaterial>.run_if(on(without("flood"))),
                leave_out::<people::PeopleMaterial>.run_if(on(without("people"))),
            ),
        );
    }
    if hud {
        app.add_plugins((hud::plugin, pause::plugin));
        // --paused, to take a picture of that page
        app.insert_resource(pause::Paused(args.iter().any(|a| a == "--paused")));
        // a film's pilot knows how
        if opt("film").is_none() {
            app.add_plugins(hints::plugin);
        }
        // a look at the town first, unless it starts part way; --scene= for one
        let scene = opt("scene").and_then(|s| story::named(&s));
        if plays || scene.is_some() {
            let start = scene.or((ahead > 0.0 || broken.is_some()).then_some((story::Scene::Flying, 0.0)));
            story::plugin(&mut app, start, seed);
        }
    }
    // sticks and buttons on the screen: --touch tries them with a mouse
    if PHONE || args.iter().any(|a| a == "--touch") {
        touch::add(&mut app);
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
    // a phone sorts out what hides what by itself
    if !PHONE {
        cam.insert(bevy::core_pipeline::prepass::DepthPrepass);
    }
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
fn play(time: Res<Time>, asked: Res<Asked>, film: Option<Res<film::Film>>, story: Option<Res<story::Story>>, mut wall: ResMut<cracks::Wall>, mut left: Local<f32>) {
    if (asked.shot.is_some() && asked.bench.is_none() && film.is_none()) || wall.over() || story.is_some_and(|s| matches!(s.scene, story::Scene::Morning | story::Scene::Opening)) {
        return;
    }
    *left = (*left + time.delta_secs()).min(0.1);
    while *left >= 1.0 / 60.0 {
        wall.step(1.0 / 60.0);
        *left -= 1.0 / 60.0;
    }
}

/// Takes away everything drawn with one material.
fn leave_out<M: Material>(mut commands: Commands, drawn: Query<Entity, (With<MeshMaterial3d<M>>, With<Mesh3d>)>) {
    for e in &drawn {
        commands.entity(e).remove::<Mesh3d>();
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
