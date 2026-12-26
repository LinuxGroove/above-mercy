//! The people of Mercy: made and moved by tools/bake/people.py, put on Main
//! Street by tools/bake/mayhem.py. Each is a mesh on 22 bones; where every
//! bone is at each moment of each motion is one picture the shader reads, so
//! a crowd costs the processor hardly anything.

use bevy::camera::primitives::Aabb;
use bevy::camera::visibility::NoAutoAabb;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshTag, MeshVertexAttribute, MeshVertexBufferLayoutRef, PrimitiveTopology, VertexAttributeValues, VertexFormat};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, BlendComponent, BlendFactor, BlendOperation, RenderPipelineDescriptor, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::load;
use crate::look::{Env, ScanSize, shader_with};
use crate::mayhem::{Left, Mayhem, PROBES, over};
use crate::town::{FromSun, Street, floats};

const PEOPLE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a71");
const SHADE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a72");

const UV: MeshVertexAttribute = MeshVertexAttribute::new("Spot", 988_540_121, VertexFormat::Unorm16x2);
const BONES: MeshVertexAttribute = MeshVertexAttribute::new("Bones", 988_540_122, VertexFormat::Uint8x4);
const WEIGHTS: MeshVertexAttribute = MeshVertexAttribute::new("Weights", 988_540_123, VertexFormat::Unorm8x4);
const KIND: MeshVertexAttribute = MeshVertexAttribute::new("Kind", 988_540_124, VertexFormat::Uint8x4);

/// How far off each smaller size takes over.
const FAR: [f32; 2] = [11.0, 34.0];
const SIZES: usize = 3;

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct PeopleMaterial {
    #[uniform(0)]
    env: Env,
    /// Every bone at every moment, and after those where the joints are.
    #[texture(1, filterable = false)]
    bones: Handle<Image>,
    /// Which moment each person is at, and their colors.
    #[texture(2, filterable = false)]
    who: Handle<Image>,
    #[texture(3, dimension = "2d_array")]
    #[sampler(4)]
    skin: Handle<Image>,
    #[texture(5, dimension = "2d_array")]
    cloth: Handle<Image>,
    #[texture(6, dimension = "2d_array")]
    weave: Handle<Image>,
    #[texture(7, dimension = "2d_array")]
    hair: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    #[texture(11)]
    bits: Handle<Image>,
    #[texture(14, dimension = "3d")]
    #[sampler(15)]
    street_air: Handle<Image>,
}

impl Material for PeopleMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        PEOPLE.into()
    }
    fn fragment_shader() -> ShaderRef {
        PEOPLE.into()
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        d.vertex.buffers = vec![layout.0.get_layout(&[
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            load::FACING.at_shader_location(1),
            UV.at_shader_location(2),
            BONES.at_shader_location(3),
            WEIGHTS.at_shader_location(4),
            KIND.at_shader_location(5),
        ])?];
        Ok(())
    }
}

/// The shade people and moving cars throw on the road: one square each, which
/// darkens what's under it.
#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct ShadeMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1, filterable = false)]
    bones: Handle<Image>,
    #[texture(2, filterable = false)]
    who: Handle<Image>,
    #[texture(3, filterable = false)]
    cars: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    #[texture(14, dimension = "3d")]
    #[sampler(15)]
    street_air: Handle<Image>,
}

impl Material for ShadeMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        SHADE.into()
    }
    fn fragment_shader() -> ShaderRef {
        SHADE.into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Premultiplied
    }
    /// Before anything else that's see-through.
    fn depth_bias(&self) -> f32 {
        -2000.0
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        if let Some(s) = d.depth_stencil.as_mut() {
            s.bias = default();
        }
        d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0)])?];
        over(d, BlendComponent { src_factor: BlendFactor::Dst, dst_factor: BlendFactor::Zero, operation: BlendOperation::Add });
        Ok(())
    }
}

/// Someone, and which size of them is out.
#[derive(Component)]
struct Person {
    /// Their place in `who`, and among those in the street.
    look: usize,
    size: usize,
    sort: Sort,
}

enum Sort {
    /// In the street: which of them, and how early they're left out when
    /// fewer stayed.
    Runs(usize, u32),
    /// Up on a roof.
    Watches,
    /// At the wheel of this car.
    Drives(usize),
}

/// The shade someone or a car throws.
#[derive(Component)]
struct Shade {
    of: Entity,
}

/// A car's own shade, by which car.
#[derive(Component)]
struct CarShade(usize);

#[derive(Resource)]
struct People {
    look: Handle<PeopleMaterial>,
    shade: Handle<ShadeMaterial>,
    meshes: Vec<Handle<Mesh>>,
    /// How many there are in the street, if they all stayed.
    many: u32,
}

pub fn plugin(app: &mut App) {
    app.add_plugins((MaterialPlugin::<PeopleMaterial>::default(), MaterialPlugin::<ShadeMaterial>::default()));
    let parts = [("sunmap.wesl", include_str!("shaders/sunmap.wesl")), ("flood.wesl", crate::breach::FLOOD), ("probes.wesl", PROBES), ("bones.wesl", include_str!("shaders/bones.wesl"))];
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&PEOPLE, shader_with("people.wesl", include_str!("shaders/people.wesl"), &parts));
    let _ = shaders.insert(&SHADE, shader_with("shade.wesl", include_str!("shaders/shade.wesl"), &parts));
    app.add_systems(PostStartup, gather).add_systems(PostUpdate, (step.before(TransformSystems::Propagate), tell));
}

/// Everyone's meshes, three sizes of each.
fn bodies() -> Vec<Mesh> {
    let raw = zstd::decode_all(&load::bytes("bake/people.z")[..]).expect("the people");
    let mut at = 0;
    let next = |at: &mut usize, n: usize| {
        *at += n;
        &raw[*at - n..*at]
    };
    let count = |at: &mut usize| u32::from_le_bytes(next(at, 4).try_into().unwrap()) as usize;
    (0..count(&mut at))
        .map(|_| {
            let (verts, tris) = (count(&mut at), count(&mut at));
            let v = next(&mut at, verts * 36);
            let index: Vec<u32> = next(&mut at, tris * 12).chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect();
            let (mut pos, mut facing, mut uv, mut bones, mut weights, mut kind) = (vec![], vec![], vec![], vec![], vec![], vec![]);
            for c in v.chunks_exact(36) {
                let f = |o: usize| f32::from_le_bytes(c[o..o + 4].try_into().unwrap());
                let s = |o: usize| i16::from_le_bytes(c[o..o + 2].try_into().unwrap());
                let u = |o: usize| u16::from_le_bytes(c[o..o + 2].try_into().unwrap());
                let q = |o: usize| [c[o], c[o + 1], c[o + 2], c[o + 3]];
                pos.push([f(0), f(4), f(8)]);
                facing.push([s(12), s(14), s(16), s(18)]);
                uv.push([u(20), u(22)]);
                bones.push(q(24));
                weights.push(q(28));
                kind.push(q(32));
            }
            Mesh::new(PrimitiveTopology::TriangleList, bevy::asset::RenderAssetUsages::RENDER_WORLD)
                .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, pos)
                .with_inserted_attribute(load::FACING, VertexAttributeValues::Snorm16x4(facing))
                .with_inserted_attribute(UV, VertexAttributeValues::Unorm16x2(uv))
                .with_inserted_attribute(BONES, VertexAttributeValues::Uint8x4(bones))
                .with_inserted_attribute(WEIGHTS, VertexAttributeValues::Unorm8x4(weights))
                .with_inserted_attribute(KIND, VertexAttributeValues::Uint8x4(kind))
                .with_inserted_indices(Indices::U32(index))
        })
        .collect()
}

/// What people.bin says of the moves.
struct Moves {
    looks: usize,
    clips: usize,
    /// First row and how many, by look and then by motion.
    table: Vec<(u32, u32)>,
    rows: usize,
    /// Every bone, two moments side by side, then the joints.
    picture: Image,
}

/// How wide one moment is: 22 bones of three rows.
const WIDE: usize = 66;

fn moves() -> Moves {
    let raw = zstd::decode_all(&load::bytes("bake/people.bin")[..]).expect("the people's moves");
    let n = |k: usize| u32::from_le_bytes(raw[k * 4..k * 4 + 4].try_into().unwrap()) as usize;
    let (looks, clips, bones, rows) = (n(0), n(1), n(2), n(3));
    assert!(bones * 3 == WIDE, "the shader knows how many bones there are");
    let table = (0..looks * clips).map(|k| (n(5 + k * 2) as u32, n(6 + k * 2) as u32)).collect();
    let from = 20 + looks * clips * 8 + looks * 4 + clips * 8;
    let long = rows * WIDE * 8;
    let joints = floats(&raw[from + long..]);
    let lines = (rows + looks).div_ceil(2);
    let mut told = raw[from..from + long].to_vec();
    for j in joints.chunks_exact(3) {
        for v in [[j[0], j[1], j[2], 1.0], [0.0; 4], [0.0; 4]].concat() {
            told.extend_from_slice(&half::f16::from_f32(v).to_le_bytes());
        }
    }
    told.resize(lines * WIDE * 2 * 8, 0);
    Moves { looks, clips, table, rows, picture: load::raw(told, WIDE as u32 * 2, lines as u32, 1, TextureFormat::Rgba16Float, 1) }
}

/// What people have on comes in these, and hair in the second lot (the last
/// two for the old), as light and not as a screen has them.
const DYES: [[f32; 3]; 12] = [
    [0.36, 0.05, 0.04],
    [0.05, 0.10, 0.26],
    [0.62, 0.60, 0.54],
    [0.10, 0.14, 0.06],
    [0.21, 0.21, 0.23],
    [0.48, 0.28, 0.07],
    [0.04, 0.04, 0.045],
    [0.18, 0.32, 0.46],
    [0.22, 0.05, 0.10],
    [0.05, 0.20, 0.20],
    [0.42, 0.33, 0.22],
    [0.50, 0.20, 0.10],
];
const HAIR: [[f32; 3]; 7] = [[0.030, 0.021, 0.015], [0.060, 0.034, 0.018], [0.13, 0.075, 0.035], [0.34, 0.22, 0.10], [0.105, 0.045, 0.020], [0.215, 0.205, 0.19], [0.115, 0.11, 0.105]];
/// Whose hair is dark, gray, or could be any of the rest.
const DARK: [usize; 4] = [1, 2, 9, 10];
const GRAY: [usize; 3] = [3, 5, 13];

/// Numbers that look like dice, always the same for the same one.
fn dice(k: u32) -> u32 {
    let s = k.wrapping_mul(747_796_405).wrapping_add(2_891_336_453);
    let w = ((s >> ((s >> 28) + 4)) ^ s).wrapping_mul(277_803_737);
    (w >> 22) ^ w
}

#[allow(clippy::too_many_arguments)]
fn gather(
    mut commands: Commands,
    mayhem: Res<Mayhem>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut images: ResMut<Assets<Image>>,
    mut looks: ResMut<Assets<PeopleMaterial>>,
    mut shades: ResMut<Assets<ShadeMaterial>>,
    street: Res<Street>,
    env: Res<Env>,
    scans: Res<ScanSize>,
    seats: Res<crate::cars::Seats>,
) {
    let moves = moves();
    // a row each: the moments, then the dye and the look, then the hair and
    // which row their joints are in
    let wide = mayhem.steps + 2;
    let drivers: Vec<usize> = (0..mayhem.cars.len()).filter(|&k| mayhem.cars[k].parked.is_none()).collect();
    let many = mayhem.people.len();
    let mut told: Vec<[f32; 4]> = vec![];
    let mut put = |look: usize, k: u32, row: Vec<[f32; 4]>| {
        let mut row = row;
        row.resize(mayhem.steps, [0.0; 4]);
        let d = DYES[dice(k * 3 + 5) as usize % DYES.len()];
        let h = if GRAY.contains(&look) {
            HAIR[5 + dice(k) as usize % 2]
        } else if DARK.contains(&look) {
            HAIR[(dice(k) % 3 == 0) as usize]
        } else {
            HAIR[1 + dice(k) as usize % 4]
        };
        row.push([d[0], d[1], d[2], look as f32]);
        row.push([h[0], h[1], h[2], (moves.rows + look) as f32]);
        told.extend(row);
    };
    for (k, p) in mayhem.people.iter().enumerate() {
        put(p.look, k as u32, mayhem.tracks[k * mayhem.steps..(k + 1) * mayhem.steps].iter().map(|t| [t[4], t[5], t[6], 0.0]).collect());
    }
    // the rest go back and forth through one motion
    for (k, w) in mayhem.watchers.iter().enumerate() {
        put(w.look, 2000 + k as u32, vec![[w.first, w.frames, dice(k as u32) as f32 / u32::MAX as f32 * 9.0, 1.0], [w.slope.x, w.slope.y, 0.0, 0.0]]);
    }
    for &c in &drivers {
        let look = c * 5 % moves.looks;
        // being at the wheel is the last of the motions
        let (first, n) = moves.table[(look + 1) * moves.clips - 1];
        put(look, 3000 + c as u32, vec![[first as f32, n as f32, 0.0, 1.0]]);
    }
    let tall = told.len() / wide;
    let told = told.iter().flatten().flat_map(|f| f.to_le_bytes()).collect();
    let who = images.add(load::raw(told, wide as u32, tall as u32, 1, TextureFormat::Rgba32Float, 1));
    let bones = images.add(moves.picture);
    let size = if scans.0 >= 2048 { 1024 } else { 512 };
    let [skin, cloth, weave, hair] = [("skin", 13, "jpg", size), ("cloth", 13, "jpg", size), ("weave", 13, "jpg", size), ("hair", 9, "png", size)].map(|(n, k, ext, size)| {
        let names: Vec<String> = (0..k).map(|i| format!("bake/people/{n}_{i:02}.{ext}")).collect();
        images.add(load::sheets(&names, size))
    });
    let look = looks.add(PeopleMaterial {
        env: *env,
        bones: bones.clone(),
        who: who.clone(),
        skin,
        cloth,
        weave,
        hair,
        shadow: street.shadow.clone(),
        from_sun: street.from_sun,
        bits: images.add(crate::town::picture("bake/people/bits.png", bevy::image::ImageAddressMode::ClampToEdge, 8)),
        street_air: street.air.clone(),
    });
    let shade = shades.add(ShadeMaterial { env: *env, bones, who, cars: street.cars.clone(), shadow: street.shadow.clone(), from_sun: street.from_sun, street_air: street.air.clone() });
    let meshes_: Vec<Handle<Mesh>> = bodies().into_iter().map(|m| meshes.add(m)).collect();
    let square = meshes.add(
        Mesh::new(PrimitiveTopology::TriangleList, bevy::asset::RenderAssetUsages::RENDER_WORLD)
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, vec![[-1.0f32, 0.0, -1.0], [1.0, 0.0, -1.0], [1.0, 0.0, 1.0], [-1.0, 0.0, 1.0]])
            .with_inserted_indices(Indices::U32(vec![0, 1, 2, 0, 2, 3])),
    );
    let still = || (NotShadowCaster, NotShadowReceiver, NoAutoAabb, Aabb { center: Vec3A::new(0.0, 0.8, 0.0), half_extents: Vec3A::new(2.2, 1.6, 2.2) });
    let flat = || (Mesh3d(square.clone()), MeshMaterial3d(shade.clone()), Visibility::Hidden, NotShadowCaster, NotShadowReceiver, NoAutoAabb, Aabb { center: Vec3A::ZERO, half_extents: Vec3A::new(6.5, 1.0, 6.5) });
    // those who go first when fewer stayed are spread all down the street
    let mut turn: Vec<usize> = (0..many).collect();
    turn.sort_by_key(|&k| dice(k as u32 + 77));
    let mut rank = vec![0; many];
    turn.iter().enumerate().for_each(|(r, &k)| rank[k] = r as u32);
    let mut tag = 0;
    let mut one = |look_: usize, sort: Sort, at: Transform| {
        let casts = !matches!(sort, Sort::Drives(_));
        let e = commands.spawn((Person { look: look_, size: SIZES - 1, sort }, Mesh3d(meshes_[look_ * SIZES + SIZES - 1].clone()), MeshMaterial3d(look.clone()), MeshTag::new(tag), at, Visibility::Hidden, still())).id();
        if casts {
            commands.spawn((Shade { of: e }, MeshTag::new(tag), at, flat()));
        }
        tag += 1;
    };
    for (k, p) in mayhem.people.iter().enumerate() {
        one(p.look, Sort::Runs(k, rank[k]), mayhem.person(k, 0.0));
    }
    for w in &mayhem.watchers {
        one(w.look, Sort::Watches, w.at);
    }
    for &c in &drivers {
        one(c * 5 % moves.looks, Sort::Drives(c), Transform::from_translation(seats.0[mayhem.cars[c].model]).with_rotation(Quat::from_rotation_y(std::f32::consts::FRAC_PI_2)));
    }
    for (k, row) in crate::cars::lines(&mayhem).into_iter().enumerate() {
        commands.spawn((CarShade(k), MeshTag::new(1 << 31 | row as u32), Transform::default(), flat()));
    }
    commands.insert_resource(People { look, shade, meshes: meshes_, many: many as u32 });
}

/// Puts everyone where they are at the moment, in the size they need.
#[allow(clippy::type_complexity)]
fn step(
    env: Res<Env>,
    left: Res<Left>,
    mayhem: Res<Mayhem>,
    people: Res<People>,
    seats: Res<crate::cars::Seats>,
    cam: Query<(&Transform, &Projection), (With<Camera3d>, Without<Person>, Without<Shade>, Without<CarShade>)>,
    mut everyone: Query<(&mut Person, &mut Transform, &mut Visibility, &mut Mesh3d), (Without<Shade>, Without<CarShade>)>,
    mut shades: Query<(&Shade, &mut Transform, &mut Visibility), Without<CarShade>>,
    mut cars: Query<(&CarShade, &mut Transform, &mut Visibility)>,
    mut frames: Local<u32>,
) {
    let t = env.broke.x;
    let Ok((cam, lens)) = cam.single() else {
        return;
    };
    let zoom = if let Projection::Perspective(p) = lens { (p.fov * 0.5).tan() / 0.5 } else { 1.0 };
    let on = left.0 > 0 && mayhem.on(t);
    *frames += 1;
    let seen = |yes: bool| {
        if yes { Visibility::Inherited } else { Visibility::Hidden }
    };
    for (mut p, mut at, mut v, mut mesh) in &mut everyone {
        let here = match p.sort {
            Sort::Runs(k, rank) => {
                let yes = on && rank < left.0.min(people.many) && t < mayhem.people[k].gone + 0.7;
                if yes {
                    *at = mayhem.person(k, t);
                }
                yes
            }
            Sort::Watches => t > 45.8,
            Sort::Drives(c) => {
                let yes = on && t > mayhem.cars[c].since;
                if yes {
                    let seat = Transform::from_translation(seats.0[mayhem.cars[c].model]).with_rotation(Quat::from_rotation_y(std::f32::consts::FRAC_PI_2));
                    *at = mayhem.car(c, t).at * seat;
                }
                yes && cam.translation.distance(at.translation) * zoom < crate::cars::FAR[0]
            }
        };
        // one of them is drawn at the start, so the shaders are ready
        v.set_if_neq(seen(here || *frames < 90 && matches!(p.sort, Sort::Runs(0, _))));
        if !here {
            continue;
        }
        let d = cam.translation.distance(at.translation) * zoom;
        let size = FAR.iter().enumerate().filter(|(i, f)| d > **f * if p.size > *i { 0.93 } else { 1.0 }).count();
        if size != p.size {
            p.size = size;
            mesh.0 = people.meshes[p.look * SIZES + size].clone();
        }
    }
    for (s, mut at, mut v) in &mut shades {
        if let Ok((_, there, there_seen, _)) = everyone.get(s.of) {
            v.set_if_neq(*there_seen);
            at.set_if_neq(*there);
        }
    }
    for (c, mut at, mut v) in &mut cars {
        let d = &mayhem.cars[c.0];
        let yes = on && t > if d.parked.is_some() { d.moves } else { d.since };
        v.set_if_neq(seen(yes));
        if yes {
            at.set_if_neq(mayhem.car(c.0, t).at);
        }
    }
}

fn tell(env: Res<Env>, people: Res<People>, mut looks: ResMut<Assets<PeopleMaterial>>, mut shades: ResMut<Assets<ShadeMaterial>>) {
    if let Some(mut m) = looks.get_mut(&people.look) {
        m.env = *env;
    }
    if let Some(mut m) = shades.get_mut(&people.shade) {
        m.env = *env;
    }
}
