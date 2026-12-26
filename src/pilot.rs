//! The pilot: how they look, how the jetpack flies, the camera that follows,
//! and the grout lance.

use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::NoFrustumCulling;
use bevy::image::ImageAddressMode;
use bevy::input::mouse::AccumulatedMouseMotion;
use bevy::light::{CascadeShadowConfigBuilder, DirectionalLightShadowMap, NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshVertexBufferLayoutRef, PrimitiveTopology};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, BlendComponent, BlendFactor, BlendOperation, BlendState, RenderPipelineDescriptor, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::breach::Breach;
use crate::cracks::{Wall, on_face};
use crate::load;
use crate::look::{Env, Maps, shader, sun};
use crate::pack::{self, Feel, Pack};
use crate::solid::Solid;

const SHADE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a08");
const FLAME: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a09");
/// The pilot's middle, in the model's own space.
const MIDDLE: Vec3 = Vec3::new(0.0, 1.25, 0.1);
/// How far the lance reaches.
const LANCE: f32 = 45.0;

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct PilotMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    color: Handle<Image>,
    #[texture(3)]
    shape: Handle<Image>,
    #[texture(4)]
    glow: Handle<Image>,
    #[texture(5)]
    #[sampler(6)]
    sky: Handle<Image>,
    #[texture(7, dimension = "3d")]
    #[sampler(8)]
    sun: Handle<Image>,
    #[texture(9, dimension = "3d")]
    light: Handle<Image>,
    #[texture(10)]
    above: Handle<Image>,
    #[uniform(11)]
    pose: Vec4,
    /// How wide the nozzles stand, how hot they are, and the beacon.
    #[uniform(12)]
    pack: Vec4,
}

impl Material for PilotMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        SHADE.into()
    }
    fn fragment_shader() -> ShaderRef {
        SHADE.into()
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        if !d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            d.primitive.cull_mode = None;
            d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0), Mesh::ATTRIBUTE_UV_0.at_shader_location(1), Mesh::ATTRIBUTE_NORMAL.at_shader_location(2)])?];
        }
        Ok(())
    }
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct FlameMaterial {
    #[uniform(0)]
    env: Env,
    #[uniform(1)]
    how: Vec4,
}

impl Material for FlameMaterial {
    fn vertex_shader() -> ShaderRef {
        FLAME.into()
    }
    fn fragment_shader() -> ShaderRef {
        FLAME.into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Premultiplied
    }
    fn enable_shadows() -> bool {
        false
    }
    fn enable_prepass() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0)])?];
        // light added on, and only as much hidden as it covers
        if let Some(t) = d.fragment.as_mut().and_then(|f| f.targets[0].as_mut()) {
            let c = BlendComponent { src_factor: BlendFactor::One, dst_factor: BlendFactor::OneMinusSrcAlpha, operation: BlendOperation::Add };
            t.blend = Some(BlendState { color: c, alpha: c });
        }
        Ok(())
    }
}

/// Where the pilot is and how they're flying.
#[derive(Resource)]
pub struct Pilot {
    pub at: Vec3,
    pub vel: Vec3,
    /// Which way the camera looks: round and up, in radians.
    pub look: Vec2,
    /// How the body leans: forward and to the side.
    lean: Vec2,
    legs: Vec2,
    pub thrust: f32,
    /// Grout left, 0 to 1, and whether the lance is on.
    pub tank: f32,
    pub firing: bool,
    /// Where the lance would hit, if it reaches.
    pub aim: Option<Vec3>,
    /// How much of its full distance the camera has room to keep.
    arm: f32,
    /// Holds everything where the first mockup has it.
    pub posed: bool,
    /// What the jetpack's parts are doing, and for a picture, what to pretend
    /// it feels.
    pub pack: Pack,
    pub pretend: Option<Feel>,
    /// Not in the picture at all.
    pub away: bool,
}

/// One of the pieces the pilot is made of, by its number in the pack.
#[derive(Component)]
pub struct Body(usize);
/// Where an engine's flame comes out and how wide, and which it is.
#[derive(Component)]
pub struct Nozzle(Vec3, f32, usize);
/// A side jet: where it is, which way it blows and which of the ways that is.
#[derive(Component)]
pub struct Puff(Vec3, Vec3, usize, usize);
/// Vapor off a fin's tip.
#[derive(Component)]
pub struct Vapor(Vec3, usize);

/// What each part turns about, and which way up the pack sits.
#[derive(Resource)]
pub struct Joints(Vec<Vec3>, Vec3);
#[derive(Component)]
pub struct Stream;

pub fn plugin(app: &mut App) {
    {
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        let _ = shaders.insert(&SHADE, shader("pilot.wesl", include_str!("shaders/pilot.wesl")));
        let _ = shaders.insert(&FLAME, shader("flame.wesl", include_str!("shaders/flame.wesl")));
    }
    app.add_plugins((MaterialPlugin::<PilotMaterial>::default(), MaterialPlugin::<FlameMaterial>::default()))
        .insert_resource(DirectionalLightShadowMap { size: 2048 })
        .add_systems(Startup, build)
        .init_resource::<Sticks>()
        .insert_resource(Solid::read())
        .add_systems(Update, (read, crate::film::act, fly, follow, wear).chain());
}

fn picture(name: &str, size: u32) -> Image {
    let mut im = load::picture(name).to_rgba8();
    if im.width() > size {
        im = image::imageops::resize(&im, size, size, image::imageops::FilterType::Triangle);
    }
    let (w, h) = im.dimensions();
    let (data, n) = load::mips(im.into_raw(), w as usize, h as usize, false);
    let mut out = load::raw(data, w, h, 1, TextureFormat::Rgba8Unorm, n);
    out.sampler = load::sampler(ImageAddressMode::ClampToEdge, ImageAddressMode::ClampToEdge, 8);
    out
}

/// The pilot's pieces, and what they turn about.
fn model(name: &str) -> (Vec<Mesh>, Joints) {
    const CORNER: usize = 32;
    let raw = zstd::decode_all(&load::bytes(name)[..]).expect("a packed model");
    let n = |o: usize| u32::from_le_bytes(raw[o..o + 4].try_into().unwrap()) as usize;
    let f = |o: usize| f32::from_le_bytes(raw[o..o + 4].try_into().unwrap());
    let three = |o: usize| [f(o), f(o + 4), f(o + 8)];
    let (mut meshes, mut about, mut up, mut o) = (Vec::new(), Vec::new(), Vec3::Y, 4);
    for _ in 0..n(0) {
        about.push(Vec3::from(three(o)));
        up = Vec3::from(three(o + 12)).normalize();
        let (v, i) = (n(o + 24), n(o + 28));
        o += 32;
        let corner = |k: usize| o + k * CORNER;
        let mesh = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, (0..v).map(|k| three(corner(k))).collect::<Vec<_>>())
            .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, (0..v).map(|k| [f(corner(k) + 12), f(corner(k) + 16)]).collect::<Vec<_>>())
            // how it moves as the nozzles open
            .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, (0..v).map(|k| three(corner(k) + 20)).collect::<Vec<_>>())
            .with_inserted_indices(Indices::U32((0..i).map(|k| n(o + v * CORNER + k * 4) as u32).collect()));
        o += v * CORNER + i * 4;
        meshes.push(mesh);
    }
    assert_eq!(meshes.len(), pack::PARTS, "the bake has other parts");
    (meshes, Joints(about, up))
}

fn strip() -> Mesh {
    let n = 24u32;
    let p: Vec<[f32; 3]> = (0..=n).flat_map(|k| [[-1.0, k as f32 / n as f32, 0.0], [1.0, k as f32 / n as f32, 0.0]]).collect();
    let i: Vec<u32> = (0..n).flat_map(|k| [0, 1, 2, 2, 1, 3].map(|q| q + k * 2)).collect();
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD).with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, p).with_inserted_indices(Indices::U32(i))
}

#[allow(clippy::too_many_arguments)]
fn build(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut images: ResMut<Assets<Image>>,
    mut suits: ResMut<Assets<PilotMaterial>>,
    mut flames: ResMut<Assets<FlameMaterial>>,
    maps: Res<Maps>,
    env: Res<Env>,
    size: Res<crate::look::ScanSize>,
) {
    let big = size.0 * 2;
    let suit = suits.add(PilotMaterial {
        env: *env,
        color: images.add(picture("bake/pilot_color.png", big)),
        shape: images.add(picture("bake/pilot_shape.png", big)),
        glow: images.add(picture("bake/pilot_glow.png", big.min(2048))),
        sky: maps.sky.clone(),
        sun: maps.air_sun.clone(),
        light: maps.air_light.clone(),
        above: maps.above.clone(),
        pose: Vec4::ZERO,
        pack: Vec4::ZERO,
    });
    let (parts, joints) = model("bake/pilot.pmesh");
    for (k, mesh) in parts.into_iter().enumerate() {
        commands.spawn((Body(k), Mesh3d(meshes.add(mesh)), MeshMaterial3d(suit.clone()), Transform::default(), NoFrustumCulling));
    }
    let strip = meshes.add(strip());
    let line = (NoFrustumCulling, NotShadowCaster, NotShadowReceiver);
    for (k, (x, y, z, r)) in [(0.275, 0.985, 0.28, 0.096), (-0.275, 0.985, 0.28, 0.096), (0.455, 0.985, 0.235, 0.066), (-0.455, 0.985, 0.235, 0.066)].into_iter().enumerate() {
        let m = flames.add(FlameMaterial { env: *env, how: Vec4::new(1.0, 0.0, k as f32 * 3.7, 1.0) });
        commands.spawn((Nozzle(Vec3::new(x, y, z), r, k), Mesh3d(strip.clone()), MeshMaterial3d(m), Transform::default(), line.clone()));
    }
    // the side jets, two on each outer engine, and the fins' tips
    for k in 0..2 {
        let side = 1.0 - 2.0 * k as f32;
        let at = joints.0[pack::OUTER_FAN + k] + joints.1 * 0.075;
        for (out, way) in [(Vec3::X * side, k), (Vec3::Z, 2), (Vec3::NEG_Z, 3)] {
            let m = flames.add(FlameMaterial { env: *env, how: Vec4::new(0.0, 2.0, (k * 3 + way) as f32 * 5.1, 1.0) });
            commands.spawn((Puff(at + out * 0.08, out, way, pack::OUTER + k), Mesh3d(strip.clone()), MeshMaterial3d(m), Transform::default(), Visibility::Hidden, line.clone()));
        }
        let m = flames.add(FlameMaterial { env: *env, how: Vec4::new(0.0, 3.0, k as f32 * 3.3, 1.0) });
        let tip = joints.0[pack::FIN + k] + Vec3::X * side * 0.165 - joints.1 * 0.12;
        commands.spawn((Vapor(tip, pack::FIN + k), Mesh3d(strip.clone()), MeshMaterial3d(m), Transform::default(), Visibility::Hidden, line.clone()));
    }
    commands.insert_resource(joints);
    let m = flames.add(FlameMaterial { env: *env, how: Vec4::new(0.0, 1.0, 1.0, 1.0) });
    commands.spawn((Stream, Mesh3d(strip), MeshMaterial3d(m), Transform::default(), Visibility::Hidden, line));
    // only the pilot is lit by this; the canyon has its light baked
    commands.spawn((
        DirectionalLight { illuminance: 1.0, shadow_maps_enabled: true, shadow_depth_bias: 0.01, shadow_normal_bias: 0.8, ..default() },
        CascadeShadowConfigBuilder { num_cascades: 1, minimum_distance: 0.5, maximum_distance: 9.0, first_cascade_far_bound: 9.0, ..default() }.build(),
        Transform::from_translation(sun() * 10.0).looking_at(Vec3::ZERO, Vec3::Y),
    ));
}

/// Which way the camera looks.
pub fn ahead(look: Vec2) -> Vec3 {
    Vec3::new(-look.x.sin() * look.y.cos(), look.y.sin(), -look.x.cos() * look.y.cos())
}

/// What the player is asking for, whatever they're holding.
#[derive(Resource, Default, Clone, Copy)]
pub struct Sticks {
    /// Across, up and ahead, each -1 to 1.
    pub go: Vec3,
    /// How far to turn this frame, round and up, in radians.
    pub turn: Vec2,
    pub fire: bool,
}

/// Reads the keyboard, the mouse and pads.
pub fn read(time: Res<Time>, keys: Res<ButtonInput<KeyCode>>, mouse: Res<ButtonInput<MouseButton>>, moved: Res<AccumulatedMouseMotion>, pads: Query<&Gamepad>, mut sticks: ResMut<Sticks>, paused: Option<Res<crate::pause::Paused>>) {
    if paused.is_some_and(|p| p.0) {
        *sticks = Sticks::default();
        return;
    }
    let dt = time.delta_secs().min(0.05);
    let key = |a: KeyCode| keys.pressed(a) as i32 as f32;
    let mut go = Vec3::new(key(KeyCode::KeyD) - key(KeyCode::KeyA), key(KeyCode::Space) - [KeyCode::ControlLeft, KeyCode::ShiftLeft, KeyCode::KeyC].map(key).into_iter().fold(0.0, f32::max), key(KeyCode::KeyW) - key(KeyCode::KeyS));
    let mut turn = -moved.delta * 0.0022;
    let mut fire = mouse.pressed(MouseButton::Left);
    for pad in &pads {
        let l = pad.left_stick();
        let curve = |v: f32| v * v.abs().powf(0.6);
        let r = pad.right_stick();
        go += Vec3::new(l.x, 0.0, l.y);
        go.y += pad.pressed(GamepadButton::South) as i32 as f32 + pad.get(GamepadButton::LeftTrigger2).unwrap_or(0.0) - pad.any_pressed([GamepadButton::East, GamepadButton::LeftTrigger]) as i32 as f32;
        turn += Vec2::new(-curve(r.x) * 2.3, curve(r.y) * 1.6) * dt;
        fire |= pad.get(GamepadButton::RightTrigger2).unwrap_or(0.0) > 0.3;
    }
    *sticks = Sticks { go, turn, fire };
}

pub fn fly(time: Res<Time>, sticks: Res<Sticks>, solid: Res<Solid>, breach: Res<Breach>, mut pilot: ResMut<Pilot>, mut wall: ResMut<Wall>) {
    let dt = time.delta_secs().min(0.05);
    if pilot.posed {
        if let Some(f) = pilot.pretend {
            pilot.pack.burning(f.held > 0.5, dt);
            pilot.pack.step(f, dt);
        }
        return;
    }
    let Sticks { go, turn, fire } = *sticks;
    pilot.look.x += turn.x;
    pilot.look.y = (pilot.look.y + turn.y).clamp(-1.35, 1.2);
    let flat = Vec3::new(-pilot.look.x.sin(), 0.0, -pilot.look.x.cos());
    let right = Vec3::new(-flat.z, 0.0, flat.x);
    let push = (right * go.x + flat * go.z).clamp_length_max(1.0);
    // hold it hard over and the afterburners light
    let boost = pilot.pack.burning(push.length() > 0.93, dt);
    let want = push * (24.0 + 10.0 * boost) + Vec3::Y * go.y.clamp(-1.0, 1.0) * 15.0;
    // quick to push off, slower to coast to a stop
    let grip = if go.length_squared() > 0.01 { 2.4 } else { 1.5 };
    let was = pilot.vel;
    let step = (want - was) * (1.0 - (-grip * dt).exp());
    pilot.vel += step;
    let (mut at, mut vel) = (pilot.at, pilot.vel);
    solid.go(&mut at, &mut vel, dt, &breach);
    (pilot.at, pilot.vel) = (at, vel);
    // the camera comes in close rather than go into something
    let room = solid.clear(at, reach(&pilot, 1.0), &breach);
    let quick = if room < pilot.arm { 40.0 } else { 2.5 };
    pilot.arm += (room - pilot.arm) * (1.0 - (-quick * dt).exp());
    let force = if dt > 0.0 { step / dt } else { Vec3::ZERO };
    let feel = pilot.vel * 0.020 + force * 0.010;
    let mut lean = Vec2::new(feel.dot(flat), feel.dot(right)).clamp_length_max(0.85);
    // looking down, the pilot tips over to look too: less to the side, which
    // from up there is lying flat on the back
    let down = (-pilot.look.y - 0.25).clamp(0.0, 0.8);
    lean = Vec2::new((lean.x + down * 0.75).min(1.0), lean.y * (1.0 - 0.6 * down).min(1.0)).clamp(Vec2::new(-0.85, -0.6), Vec2::new(1.0, 0.6));
    pilot.lean = pilot.lean.lerp(lean, 1.0 - (-5.0 * dt).exp());
    pilot.legs = pilot.legs.lerp(-lean * 0.7, 1.0 - (-2.6 * dt).exp());
    let thrust = (0.62 + force.length() * 0.012 + pilot.vel.y.max(0.0) * 0.02).min(1.25);
    pilot.thrust += (thrust - pilot.thrust) * (1.0 - (-9.0 * dt).exp());
    let own = |v: Vec3| Vec3::new(v.dot(right), v.y, v.dot(flat));
    let turning = if dt > 0.0 { turn.x / dt } else { 0.0 };
    let feel = Feel { push: own(force).clamp_length_max(60.0), speed: own(pilot.vel), turning: turning.clamp(-2.5, 2.5), thrust: pilot.thrust, held: boost };
    pilot.pack.step(feel, dt);
    // where the lance points: from the eye, onto the wall
    let (eye, dir) = (eye(&pilot), ahead(pilot.look));
    pilot.aim = None;
    let mut s = (4.1 * pilot.arm - 2.1).max(0.3);
    while s < LANCE + 5.0 {
        let p = eye + dir * s;
        if p.y < 210.0 && on_face(p).1 < 0.05 {
            pilot.aim = Some(p);
            break;
        }
        s += (on_face(p).1 * 0.7).clamp(0.05, 2.0);
    }
    pilot.firing = fire && pilot.tank > 0.0 && !wall.over();
    if pilot.firing {
        pilot.tank = (pilot.tank - dt / 14.0).max(0.0);
        if let Some(p) = pilot.aim {
            wall.pack(on_face(p).0, 1.1, 3.2 * dt);
        }
    } else if !fire {
        pilot.tank = (pilot.tank + dt / 5.0).min(1.0);
    }
}

pub fn eye(p: &Pilot) -> Vec3 {
    reach(p, p.arm)
}

/// Where the camera is with this much of its distance.
fn reach(p: &Pilot, arm: f32) -> Vec3 {
    let f = ahead(p.look);
    let right = Vec3::new(p.look.x.cos(), 0.0, -p.look.x.sin());
    let up = right.cross(f);
    p.at + (right * 1.5 + up * 0.55 - f * 4.1) * arm
}

fn turned(p: &Pilot) -> Quat {
    // the body faces the way the camera does, leaning into where it's going
    Quat::from_rotation_y(p.look.x - 4f32.to_radians()) * Quat::from_rotation_x(-p.lean.x) * Quat::from_rotation_z(-p.lean.y)
}

pub fn follow(pilot: Res<Pilot>, time: Res<Time>, mut cams: Query<&mut Transform, With<Camera3d>>, mut soft: Local<Option<Vec3>>) {
    if pilot.posed {
        return;
    }
    for mut t in &mut cams {
        // the camera trails a touch behind, never rolls and never shakes
        let back = soft.get_or_insert(pilot.vel);
        *back = back.lerp(pilot.vel, 1.0 - (-3.0 * time.delta_secs()).exp());
        let lag = (*back * 0.035).clamp_length_max(1.0);
        *t = Transform::from_translation(eye(&pilot) - lag).looking_to(ahead(pilot.look), Vec3::Y);
    }
}

#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn wear(
    pilot: Res<Pilot>,
    mut env: ResMut<Env>,
    mut suits: ResMut<Assets<PilotMaterial>>,
    mut flames: ResMut<Assets<FlameMaterial>>,
    joints: Res<Joints>,
    time: Res<Time>,
    mut body: Query<(&Body, &mut Transform, &MeshMaterial3d<PilotMaterial>)>,
    mut nozzles: Query<(&Nozzle, &mut Transform, &MeshMaterial3d<FlameMaterial>), (Without<Body>, Without<Stream>)>,
    mut wisps: Query<(Option<&Puff>, Option<&Vapor>, &mut Transform, &mut Visibility, &MeshMaterial3d<FlameMaterial>), (Or<(With<Puff>, With<Vapor>)>, Without<Body>, Without<Nozzle>, Without<Stream>)>,
    mut parts: Query<&mut Visibility, (Or<(With<Body>, With<Nozzle>)>, Without<Stream>, Without<Puff>, Without<Vapor>)>,
    mut stream: Query<(&mut Transform, &mut Visibility, &MeshMaterial3d<FlameMaterial>), (With<Stream>, Without<Body>, Without<Puff>, Without<Vapor>)>,
) {
    let turn = turned(&pilot);
    for mut v in &mut parts {
        v.set_if_neq(if pilot.away { Visibility::Hidden } else { Visibility::Inherited });
    }
    if pilot.away {
        env.pilot = Vec4::ZERO;
        env.flame = Vec4::ZERO;
        for (_, _, _, mut v, _) in &mut wisps {
            v.set_if_neq(Visibility::Hidden);
        }
        return;
    }
    env.pilot = pilot.at.extend(1.0);
    let pack = &pilot.pack;
    let (open, heat) = pack.nozzles(pilot.thrust);
    let burn = pilot.thrust * (1.0 + 0.55 * pack.boost);
    let inner = (pack.lit(0).0 + pack.lit(1).0) * 0.5;
    env.flame = Vec4::new(0.42, 0.55, 1.0, 26.0 * burn * inner);
    let put = |p: Vec3| pilot.at + turn * (p - MIDDLE);
    let whole = Transform::from_translation(put(Vec3::ZERO)).with_rotation(turn);
    let moved: Vec<Transform> = (0..pack::PARTS).map(|k| pack.place(k, &joints.0, joints.1)).collect();
    let blink = (time.elapsed_secs() * 0.8).fract();
    let beacon = 0.25 + 1.3 * (-(blink * 7.0 - 1.0).powi(2)).exp();
    for (part, mut t, m) in &mut body {
        *t = whole * moved[part.0];
        if part.0 == 0
            && let Some(mut m) = suits.get_mut(&m.0)
        {
            m.env = *env;
            m.pose = Vec4::new(pilot.legs.y, pilot.legs.x, pilot.thrust, pilot.tank);
            m.pack = Vec4::new(open, heat, beacon, 0.0);
        }
    }
    for (n, mut t, m) in &mut nozzles {
        let (much, cold) = pack.lit(n.2);
        let hard = burn * much;
        let part = [pack::NOZZLE, pack::NOZZLE + 1, pack::OUTER_NOZZLE, pack::OUTER_NOZZLE + 1][n.2];
        let long = n.1 * (9.0 + 9.0 * hard + 14.0 * pack.boost);
        *t = (whole * moved[part] * Transform::from_translation(n.0)).with_scale(Vec3::new(n.1 * (2.6 + 0.35 * open), long, 1.0));
        if let Some(mut m) = flames.get_mut(&m.0) {
            m.env = *env;
            m.how = Vec4::new(hard, 0.0, m.how.z, cold.max(0.85 * pack.boost));
        }
    }
    for (puff, vapor, mut t, mut seen, m) in &mut wisps {
        let (much, at, way, size) = if let Some(p) = puff {
            let much = pack.puffs[p.2];
            let part = whole * moved[p.3];
            (much, part.transform_point(p.0), part.rotation * p.1, Vec2::new(0.16, 0.35 + 0.75 * much))
        } else if let Some(v) = vapor {
            let speed = pilot.pretend.map_or(pilot.vel, |f| turn * Vec3::new(f.speed.x, f.speed.y, -f.speed.z));
            (pack.vapor(speed.length()), (whole * moved[v.1]).transform_point(v.0), -speed.normalize_or(Vec3::Z), Vec2::new(0.07, 3.4))
        } else {
            continue;
        };
        seen.set_if_neq(if much > 0.01 { Visibility::Inherited } else { Visibility::Hidden });
        *t = Transform::from_translation(at).with_rotation(Quat::from_rotation_arc(Vec3::NEG_Y, way)).with_scale(size.extend(1.0));
        if let Some(mut m) = flames.get_mut(&m.0) {
            m.env = *env;
            m.how.x = much;
        }
    }
    for (mut t, mut seen, m) in &mut stream {
        *seen = if pilot.firing { Visibility::Visible } else { Visibility::Hidden };
        let from = put(Vec3::new(0.33, 1.08, -0.42));
        let to = pilot.aim.unwrap_or(from + ahead(pilot.look) * LANCE);
        let long = from.distance(to).max(0.1);
        *t = Transform::from_translation(from).with_rotation(Quat::from_rotation_arc(Vec3::NEG_Y, (to - from) / long)).with_scale(Vec3::new(0.26 + long * 0.022, long, 1.0));
        if let Some(mut m) = flames.get_mut(&m.0) {
            m.env = *env;
            m.how = Vec4::new(1.0, 1.0, 1.0, long);
        }
    }
}

impl Pilot {
    pub fn new(at: Vec3, look: Vec2) -> Pilot {
        Pilot { at, vel: Vec3::ZERO, look, lean: Vec2::ZERO, legs: Vec2::ZERO, thrust: 0.7, tank: 1.0, firing: false, aim: None, arm: 1.0, posed: false, pack: Pack::default(), pretend: None, away: false }
    }
    /// Just as the first mockup has them, for a camera looking from `eye` to `to`.
    pub fn posed(eye: Vec3, to: Vec3) -> Pilot {
        let f = (to - eye).normalize();
        let right = f.cross(Vec3::Y).normalize();
        let up = right.cross(f);
        let mut p = Pilot::new(eye + f * 4.1 - right * 1.5 - up * 0.55, Vec2::new((-f.x).atan2(-f.z), f.y.asin()));
        p.lean = Vec2::new(20f32.to_radians(), 14f32.to_radians());
        p.legs = Vec2::new(-0.12, -0.08);
        p.thrust = 0.85;
        p.posed = true;
        p.pack = Pack::running();
        p.pretend = Some(Feel { thrust: 0.85, ..default() });
        p
    }
}
