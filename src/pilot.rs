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
}

impl Material for PilotMaterial {
    fn vertex_shader() -> ShaderRef {
        SHADE.into()
    }
    fn fragment_shader() -> ShaderRef {
        SHADE.into()
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        if !d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            d.primitive.cull_mode = None;
            d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0), Mesh::ATTRIBUTE_UV_0.at_shader_location(1)])?];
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
    /// Not in the picture at all.
    pub away: bool,
}

#[derive(Component)]
pub struct Body;
#[derive(Component)]
pub struct Nozzle(Vec3, f32);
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

fn model(name: &str) -> Mesh {
    let raw = zstd::decode_all(&load::bytes(name)[..]).expect("a packed model");
    let n = |o: usize| u32::from_le_bytes(raw[o..o + 4].try_into().unwrap()) as usize;
    let (v, i) = (n(0), n(4));
    let f: Vec<f32> = raw[8..8 + v * 20].chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect();
    let index: Vec<u32> = raw[8 + v * 20..8 + v * 20 + i * 4].chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect();
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, f.chunks_exact(5).map(|c| [c[0], c[1], c[2]]).collect::<Vec<_>>())
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, f.chunks_exact(5).map(|c| [c[3], c[4]]).collect::<Vec<_>>())
        .with_inserted_indices(Indices::U32(index))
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
    });
    commands.spawn((Body, Mesh3d(meshes.add(model("bake/pilot.pmesh"))), MeshMaterial3d(suit), Transform::default(), NoFrustumCulling));
    let strip = meshes.add(strip());
    let line = (NoFrustumCulling, NotShadowCaster, NotShadowReceiver);
    for (k, (x, y, z, r)) in [(0.275, 0.985, 0.28, 0.096), (-0.275, 0.985, 0.28, 0.096), (0.455, 0.985, 0.235, 0.066), (-0.455, 0.985, 0.235, 0.066)].into_iter().enumerate() {
        let m = flames.add(FlameMaterial { env: *env, how: Vec4::new(1.0, 0.0, k as f32 * 3.7, 1.0) });
        commands.spawn((Nozzle(Vec3::new(x, y, z), r), Mesh3d(strip.clone()), MeshMaterial3d(m), Transform::default(), line.clone()));
    }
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
        return;
    }
    let Sticks { go, turn, fire } = *sticks;
    pilot.look.x += turn.x;
    pilot.look.y = (pilot.look.y + turn.y).clamp(-1.35, 1.2);
    let flat = Vec3::new(-pilot.look.x.sin(), 0.0, -pilot.look.x.cos());
    let right = Vec3::new(-flat.z, 0.0, flat.x);
    let push = (right * go.x + flat * go.z).clamp_length_max(1.0);
    let want = push * 24.0 + Vec3::Y * go.y.clamp(-1.0, 1.0) * 15.0;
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
    let lean = Vec2::new(feel.dot(flat), feel.dot(right)).clamp_length_max(0.85);
    pilot.lean = pilot.lean.lerp(lean, 1.0 - (-5.0 * dt).exp());
    pilot.legs = pilot.legs.lerp(-lean * 0.7, 1.0 - (-2.6 * dt).exp());
    let thrust = (0.62 + force.length() * 0.012 + pilot.vel.y.max(0.0) * 0.02).min(1.25);
    pilot.thrust += (thrust - pilot.thrust) * (1.0 - (-9.0 * dt).exp());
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

fn follow(pilot: Res<Pilot>, time: Res<Time>, mut cams: Query<&mut Transform, With<Camera3d>>, mut soft: Local<Option<Vec3>>) {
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
    mut body: Query<(&mut Transform, &MeshMaterial3d<PilotMaterial>), With<Body>>,
    mut nozzles: Query<(&Nozzle, &mut Transform, &MeshMaterial3d<FlameMaterial>), (Without<Body>, Without<Stream>)>,
    mut parts: Query<&mut Visibility, (Or<(With<Body>, With<Nozzle>)>, Without<Stream>)>,
    mut stream: Query<(&mut Transform, &mut Visibility, &MeshMaterial3d<FlameMaterial>), (With<Stream>, Without<Body>)>,
) {
    let turn = turned(&pilot);
    for mut v in &mut parts {
        v.set_if_neq(if pilot.away { Visibility::Hidden } else { Visibility::Inherited });
    }
    if pilot.away {
        env.pilot = Vec4::ZERO;
        env.flame = Vec4::ZERO;
        return;
    }
    env.pilot = pilot.at.extend(1.0);
    env.flame = Vec4::new(0.42, 0.55, 1.0, 26.0 * pilot.thrust);
    let put = |p: Vec3| pilot.at + turn * (p - MIDDLE);
    for (mut t, m) in &mut body {
        *t = Transform::from_translation(put(Vec3::ZERO)).with_rotation(turn);
        if let Some(mut m) = suits.get_mut(&m.0) {
            m.env = *env;
            m.pose = Vec4::new(pilot.legs.y, pilot.legs.x, pilot.thrust, pilot.tank);
        }
    }
    for (n, mut t, m) in &mut nozzles {
        let long = n.1 * (9.0 + 9.0 * pilot.thrust);
        *t = Transform::from_translation(put(n.0)).with_rotation(turn).with_scale(Vec3::new(n.1 * 2.6, long, 1.0));
        if let Some(mut m) = flames.get_mut(&m.0) {
            m.env = *env;
            m.how.x = pilot.thrust;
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
        Pilot { at, vel: Vec3::ZERO, look, lean: Vec2::ZERO, legs: Vec2::ZERO, thrust: 0.7, tank: 1.0, firing: false, aim: None, arm: 1.0, posed: false, away: false }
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
        p
    }
}
