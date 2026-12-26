//! Mercy, downriver: its shops and houses, the wet street, the trees, and the
//! one picture of the sun's shadow over all of it.

use bevy::camera::visibility::NoFrustumCulling;
use bevy::image::{ImageAddressMode, ImageCompareFunction, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{MeshTag, MeshVertexBufferLayoutRef};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, RenderPipelineDescriptor, ShaderType, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::load;
use crate::look::{self, Env, Maps};

pub const TOWN: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a41");
const TOWN_DEPTH: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a43");
pub const RIVER: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a74");
const TREE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a42");

/// Both sides of Main Street, for what gives them back.
pub const STREET: &str = include_str!("shaders/street.wesl");

/// What still stands after the flood, for its shade.
const AFTER: &str = include_str!("shaders/after.wesl");

/// The pictures of the town the cars in it need too.
#[derive(Resource)]
pub struct Street {
    pub picture: Handle<Image>,
    pub shadow: Handle<Image>,
    pub from_sun: FromSun,
    pub cars: Handle<Image>,
    pub sides: Handle<Image>,
    /// The light in the air down it (probes.wesl).
    pub air: Handle<Image>,
}

/// How the shadow picture lies over the town (`FromSun` in sunmap.wesl).
#[derive(Clone, Copy, ShaderType, Debug)]
pub struct FromSun {
    right: Vec4,
    up: Vec4,
    toward: Vec4,
    over: Vec4,
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct TownMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1, dimension = "2d_array")]
    #[sampler(2)]
    scan_color: Handle<Image>,
    #[texture(3, dimension = "2d_array")]
    scan_shape: Handle<Image>,
    #[texture(4)]
    #[sampler(5)]
    sky: Handle<Image>,
    #[texture(6)]
    #[sampler(7)]
    street: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    /// Where each piece is, so the water can take it whole.
    #[texture(11, filterable = false)]
    pieces: Handle<Image>,
    /// The cars along the street and how they look from the side, for the
    /// road under them and its puddles.
    #[texture(12, filterable = false)]
    cars: Handle<Image>,
    #[texture(13)]
    sides: Handle<Image>,
    /// What's behind the windows (rooms.py).
    #[texture(14, dimension = "2d_array")]
    #[sampler(15)]
    rooms: Handle<Image>,
    /// The water, for what it carries (taken.wesl).
    #[texture(16, dimension = "3d")]
    #[sampler(17)]
    front: Handle<Image>,
    /// The valley from above after the flood.
    #[texture(18)]
    #[sampler(19)]
    after: Handle<Image>,
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct TreeMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    leaves: Handle<Image>,
    /// Its bark, from the tree that was scanned.
    #[texture(11)]
    #[sampler(12)]
    bark: Handle<Image>,
    #[texture(13)]
    bark_shape: Handle<Image>,
    #[texture(14)]
    twigs: Handle<Image>,
    #[texture(4)]
    #[sampler(5)]
    sky: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    /// The water, for what it carries (taken.wesl).
    #[texture(16, dimension = "3d")]
    #[sampler(17)]
    front: Handle<Image>,
}

/// The river, from the dam to past the town (river.wesl).
#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct RiverMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    sky: Handle<Image>,
    #[texture(3)]
    #[sampler(4)]
    above: Handle<Image>,
    #[texture(5, dimension = "3d")]
    sun: Handle<Image>,
    #[texture(6, dimension = "3d")]
    light: Handle<Image>,
    /// The valley from above: its look, and how high it is.
    #[texture(7)]
    valley: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    /// The same valley after the flood.
    #[texture(11)]
    #[sampler(12)]
    after: Handle<Image>,
}

impl Material for RiverMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        RIVER.into()
    }
    fn fragment_shader() -> ShaderRef {
        RIVER.into()
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        crate::surfaces::bare(d, layout)
    }
}

/// What the packed corners are to the shaders, and that both sides show.
fn packed(d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef) -> Result<(), SpecializedMeshPipelineError> {
    d.primitive.cull_mode = None;
    d.vertex.buffers = vec![layout.0.get_layout(&[
        Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
        load::FACING.at_shader_location(1),
        load::TINT.at_shader_location(2),
        load::LIGHT.at_shader_location(3),
        load::BENT.at_shader_location(4),
        load::MAKE.at_shader_location(5),
    ])?];
    Ok(())
}

impl Material for TownMaterial {
    fn vertex_shader() -> ShaderRef {
        TOWN.into()
    }
    fn fragment_shader() -> ShaderRef {
        TOWN.into()
    }
    fn prepass_vertex_shader() -> ShaderRef {
        TOWN_DEPTH.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        if d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            d.primitive.cull_mode = None;
            d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0), load::FACING.at_shader_location(1)])?];
            return Ok(());
        }
        packed(d, layout)
    }
}

impl Material for TreeMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        TREE.into()
    }
    fn fragment_shader() -> ShaderRef {
        TREE.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        packed(d, layout)
    }
}

/// One of the town's trees, and which of its sizes is out.
#[derive(Component)]
struct Tree {
    kind: usize,
    size: usize,
}

#[derive(Resource)]
struct Town {
    stone: Handle<TownMaterial>,
    leaf: Handle<TreeMaterial>,
    river: Handle<RiverMaterial>,
    trees: Vec<Handle<Mesh>>,
}

/// Trees come in this many sizes, whole first.
const SIZES: usize = 3;
/// How far off each smaller one takes over.
const FAR: [f32; 2] = [38.0, 150.0];

pub fn plugin(app: &mut App) {
    app.add_plugins((MaterialPlugin::<TownMaterial>::default(), MaterialPlugin::<TreeMaterial>::default(), MaterialPlugin::<RiverMaterial>::default()));
    let sun = include_str!("shaders/sunmap.wesl");
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&TOWN, look::shader_with("town.wesl", include_str!("shaders/town.wesl"), &[("after.wesl", AFTER), ("sunmap.wesl", sun), ("flood.wesl", crate::breach::FLOOD), ("taken.wesl", crate::breach::TAKEN), ("street.wesl", STREET)]));
    let _ = shaders.insert(&TOWN_DEPTH, look::shader_with("town_depth.wesl", include_str!("shaders/town_depth.wesl"), &[("flood.wesl", crate::breach::FLOOD)]));
    let _ = shaders.insert(&TREE, look::shader_with("tree.wesl", include_str!("shaders/tree.wesl"), &[("sunmap.wesl", sun), ("flood.wesl", crate::breach::FLOOD), ("taken.wesl", crate::breach::TAKEN)]));
    let _ = shaders.insert(&RIVER, look::shader_with("river.wesl", include_str!("shaders/river.wesl"), &[("after.wesl", AFTER), ("sunmap.wesl", sun), ("flood.wesl", crate::breach::FLOOD)]));
    app.add_systems(Startup, build).add_systems(PostUpdate, (tell, thin_out));
}

pub fn floats(b: &[u8]) -> Vec<f32> {
    b.chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect()
}

/// The shadow picture, unpacked: how far the sun's light gets.
fn shadow() -> (Image, FromSun) {
    const S: usize = 4096;
    let raw = zstd::decode_all(&load::bytes("bake/town_sun.z")[..]).expect("the town's shadow");
    let h = floats(&raw[..72]);
    let mut im = load::raw(load::from_steps(&raw[72..], S), S as u32, S as u32, 1, TextureFormat::Depth16Unorm, 1);
    im.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        compare: Some(ImageCompareFunction::LessEqual),
        ..default()
    });
    let from = FromSun {
        right: Vec4::new(h[0], h[1], h[2], h[3]),
        up: Vec4::new(h[6], h[7], h[8], h[9]),
        toward: look::sun().extend(h[13]),
        over: Vec4::new(1.0 / (h[4] - h[3]), 1.0 / (h[10] - h[9]), 1.0 / (h[13] - h[12]), 0.14),
    };
    (im, from)
}

/// A picture with its smaller sizes.
pub fn picture(name: &str, u: ImageAddressMode, aniso: u16) -> Image {
    let im = load::picture(name).to_rgba8();
    let (w, h) = im.dimensions();
    let (data, n) = load::mips(im.into_raw(), w as usize, h as usize, false);
    let mut im = load::raw(data, w, h, 1, TextureFormat::Rgba8Unorm, n);
    im.sampler = load::sampler(u, ImageAddressMode::ClampToEdge, aniso);
    im
}

/// What each piece is and the box round it, two texels to a piece.
fn pieces() -> Image {
    let raw = load::bytes("bake/pieces.bin");
    let n = u32::from_le_bytes(raw[..4].try_into().unwrap());
    let (mut lo, mut hi) = (vec![], vec![]);
    for p in raw[4..].chunks_exact(28) {
        let sort = u32::from_le_bytes(p[..4].try_into().unwrap()) as f32;
        let b = floats(&p[4..]);
        for (to, v) in [(&mut lo, [b[0], b[1], b[2], sort]), (&mut hi, [b[3], b[4], b[5], 0.0])] {
            to.extend(v.iter().flat_map(|f| f.to_le_bytes()));
        }
    }
    lo.extend(hi);
    load::raw(lo, n, 2, 1, TextureFormat::Rgba32Float, 1)
}

/// The valley from above once the water has gone down: the same picture with
/// everything it took levelled, and what `stood` in flood.wesl still there; under
/// it, the shade and the wash of that.
fn after(valley: &[u8]) -> Vec<u8> {
    let raw = load::bytes("bake/pieces.bin");
    let pieces: Vec<(u32, [f32; 6])> = raw[4..].chunks_exact(28).map(|p| (u32::from_le_bytes(p[..4].try_into().unwrap()), floats(&p[4..])[..6].try_into().unwrap())).collect();
    let mut map: Vec<half::f16> = bytemuck::pod_collect_to_vec(valley);
    // a dot is this many metres, and the first is here
    const DOT: f32 = 1.25;
    let mut fill = |lo: [f32; 2], hi: [f32; 2], to: &dyn Fn(f32, &mut [half::f16])| {
        let at = |v: f32, from: f32, most: usize| (((v - from) / DOT).round().max(0.0) as usize).min(most);
        for z in at(lo[1], -400.0, 640)..at(hi[1], -400.0, 640) {
            for x in at(lo[0], 480.0, 1024)..at(hi[0], 480.0, 1024) {
                let k = (z * 1024 + x) * 4;
                to(480.0 + (x as f32 + 0.5) * DOT, &mut map[k..k + 4]);
            }
        }
    };
    let f = half::f16::from_f32;
    for (_, b) in &pieces {
        fill([b[0] - 2.0, b[2] - 2.0], [b[3] + 2.0, b[5] + 2.0], &|x, m| m.copy_from_slice(&[f(0.16), f(0.12), f(0.08), f(-0.004 * x - 0.6)]));
    }
    for (id, (sort, b)) in pieces.iter().enumerate() {
        let id = id as u32;
        if !stood(id, *sort) {
            continue;
        }
        // a house has floated a little way (the same dice as in town.wesl)
        let mut by = [0.0; 2];
        if *sort == 2 {
            let mut s = pcg(id * 7 + 77);
            let r: [f32; 6] = std::array::from_fn(|_| rnd(&mut s));
            by = [r[3] * 9.0, (r[5] - 0.5) * 6.0];
        }
        let top = f(b[4] - if *sort == 2 { 2.0 } else { 0.6 });
        fill([b[0] + by[0], b[2] + by[1]], [b[3] + by[0], b[5] + by[1]], &|_, m| m.copy_from_slice(&[f(0.30), f(0.24), f(0.18), top]));
    }
    let shade = shade(&map, DOT);
    map.extend(shade);
    bytemuck::cast_slice(&map).to_vec()
}

/// What stands does to the light and the water round it, which never changes
/// once the flood has settled, so it's worked out once: for each dot how low
/// is in shade and how soft that shade's edge is, then how hard the water is
/// thrown against something, and how much of a wake it leaves.
fn shade(map: &[half::f16], dot: f32) -> Vec<half::f16> {
    const W: usize = 1024;
    const H: usize = 640;
    let high: Vec<f32> = map.chunks_exact(4).map(|m| m[3].to_f32()).collect();
    // how high it is at a place, in dots
    let at = |x: f32, z: f32| {
        let (x, z) = (x.clamp(0.0, W as f32 - 1.001), z.clamp(0.0, H as f32 - 1.001));
        let (i, j, u, v) = (x as usize, z as usize, x.fract(), z.fract());
        let k = j * W + i;
        (high[k] * (1.0 - u) + high[k + 1] * u) * (1.0 - v) + (high[k + W] * (1.0 - u) + high[k + W + 1] * u) * v
    };
    let sun = look::sun();
    let row = |z: usize| {
        let mut out = Vec::with_capacity(W * 4);
        for x in 0..W {
            let (x, z) = (x as f32, z as f32);
            let (mut dark, mut soft) = (-1000.0f32, 0.5);
            let mut s = 1.6;
            while s * sun.y < 42.0 {
                let h = at(x + sun.x * s / dot, z + sun.z * s / dot) - sun.y * s;
                if h > dark {
                    (dark, soft) = (h, 0.5 + 0.012 * s);
                }
                s += dot * 0.8;
            }
            // the water by then, as `low` and `fallen` in flood.wesl have it
            let water = -0.004 * (480.0 + (x + 0.5) * dot) - 0.6 + 19.5 * 0.27;
            let over = |dx: f32, dz: f32| {
                let t = ((at(x + dx / dot, z + dz / dot) - water + 0.2) / 1.2).clamp(0.0, 1.0);
                t * t * (3.0 - 2.0 * t)
            };
            let wall = [(0.64, 0.64), (-0.64, 0.64), (-0.64, -0.64), (0.64, -0.64)].iter().fold(0.0f32, |m, d| m.max(over(d.0, d.1)));
            let mut wake = over(2.2, 0.0);
            for k in 0..20 {
                let back = 1.5 + k as f32 * 2.0;
                let rim = over(-back, 1.8).max(over(-back, -1.8)) * (1.0 - 0.65 * over(-back, 0.0));
                wake = wake.max(rim * (-back / 13.0).exp());
            }
            out.extend([dark, soft, wall, wake].map(half::f16::from_f32));
        }
        out
    };
    let mut out = vec![Vec::new(); H];
    let many = std::thread::available_parallelism().map_or(2, |n| n.get());
    std::thread::scope(|s| {
        for (k, rows) in out.chunks_mut(H.div_ceil(many)).enumerate() {
            let row = &row;
            s.spawn(move || rows.iter_mut().enumerate().for_each(|(j, r)| *r = row(k * H.div_ceil(many) + j)));
        }
    });
    out.concat()
}

/// The shaders' dice, and what flood.wesl says still stands.
fn pcg(v: u32) -> u32 {
    let s = v.wrapping_mul(747796405).wrapping_add(2891336453);
    let w = ((s >> ((s >> 28) + 4)) ^ s).wrapping_mul(277803737);
    (w >> 22) ^ w
}
fn rnd(s: &mut u32) -> f32 {
    *s = pcg(*s);
    *s as f32 / 4294967296.0
}
fn stood(id: u32, sort: u32) -> bool {
    let k = rnd(&mut pcg(id.wrapping_mul(48271).wrapping_add(3)));
    match sort {
        1 => matches!(id, 16 | 48 | 51 | 52 | 53 | 55) || (!matches!(id, 54 | 56) && k < 0.5),
        2 => k < 0.42,
        5 => true,
        _ => false,
    }
}

/// What the flood throws up as it goes through: boards, beams, bricks and bits
/// of roof, each broken off all round and with a place the shader finds for it.
fn wreckage(count: u32) -> Mesh {
    let mut dice = crate::cracks::Dice::new(31);
    // what it's made of: its kind in town.wesl, its colour, and its size
    let sorts: [(u8, [f32; 3], [f32; 2], [f32; 2], [f32; 2]); 7] = [
        (0, [0.38, 0.27, 0.17], [1.5, 5.0], [0.2, 0.26], [0.05, 0.08]),
        (0, [0.55, 0.52, 0.46], [1.0, 3.5], [0.16, 0.2], [0.04, 0.05]),
        (0, [0.20, 0.13, 0.08], [2.0, 6.0], [0.14, 0.18], [0.14, 0.18]),
        (1, [0.33, 0.12, 0.075], [0.4, 1.6], [0.3, 0.9], [0.24, 0.36]),
        (5, [0.10, 0.09, 0.085], [1.0, 3.0], [0.4, 1.3], [0.08, 0.14]),
        (4, [0.40, 0.385, 0.35], [0.9, 3.2], [0.6, 1.8], [0.04, 0.08]),
        (0, [0.16, 0.16, 0.17], [0.8, 3.0], [0.5, 1.5], [0.02, 0.05]),
    ];
    let (mut pos, mut facing, mut tint, mut light, mut bent, mut make, mut index) = (vec![], vec![], vec![], vec![], vec![], vec![], vec![]);
    for k in 0..count {
        let (kind, c, a, b, t) = sorts[(dice.f() * 6.999) as usize];
        let half = Vec3::new(dice.range(a[0], a[1]), dice.range(t[0], t[1]), dice.range(b[0], b[1])) * 0.5;
        // boards are splintered at both ends, sheets are broken all round
        let round: Vec<Vec2> = if half.z < 0.14 {
            let mut end = || dice.range(-1.0, 1.0) * half.z * 2.5;
            let (p, q) = ([end(), end(), end()], [end(), end(), end()]);
            vec![(-half.x + p[0], -half.z), (half.x + q[0], -half.z), (half.x + q[1], half.z * 0.2), (half.x + q[2], half.z), (-half.x + p[1], half.z), (-half.x + p[2], -half.z * 0.2)].into_iter().map(Vec2::from).collect()
        } else {
            let n = 5 + (dice.f() * 3.99) as usize;
            let from = dice.f() * std::f32::consts::TAU;
            (0..n)
                .map(|i| {
                    let a = from + (i as f32 + dice.range(-0.35, 0.35)) / n as f32 * std::f32::consts::TAU;
                    let (x, y) = (a.cos(), a.sin());
                    // out toward a sheet's own straight sides, and short of them
                    let far = (1.0 / x.abs().max(y.abs())).min(1.25) * dice.range(0.55, 1.0);
                    Vec2::new(x * far * half.x, y * far * half.z)
                })
                .collect()
        };
        let shade = dice.range(0.45, 1.1);
        let c = c.map(|c| ((c * shade).sqrt().min(1.0) * 255.0) as u8);
        let mut corner = |p: Vec3, n: Vec3| {
            pos.push(p.to_array());
            facing.push([(n.x * 32767.0) as i16, (n.y * 32767.0) as i16, (n.z * 32767.0) as i16, (4000 + k) as i16]);
            tint.push([c[0], c[1], c[2], 190]);
            light.push([60u8, 62, 66, 200]);
            bent.push([0i8, 127, 0, 0]);
            make.push([kind, 0, 0, (dice.f() * 255.0) as u8]);
            pos.len() as u32 - 1
        };
        for side in [-1.0f32, 1.0] {
            let up = Vec3::Y * side;
            let mid = corner(up * half.y, up);
            let ring: Vec<u32> = round.iter().map(|q| corner(Vec3::new(q.x, half.y * side, q.y), up)).collect();
            index.extend((0..ring.len()).flat_map(|i| [mid, ring[i], ring[(i + 1) % ring.len()]]));
        }
        for (i, &p) in round.iter().enumerate() {
            let q = round[(i + 1) % round.len()];
            let n = Vec3::new(q.y - p.y, 0.0, p.x - q.x).normalize_or_zero();
            let at = [(p, -1.0), (q, -1.0), (q, 1.0), (p, 1.0f32)].map(|(q, y)| corner(Vec3::new(q.x, half.y * y, q.y), n));
            index.extend([0, 1, 2, 0, 2, 3].map(|i: usize| at[i]));
        }
    }
    use bevy::mesh::VertexAttributeValues as V;
    Mesh::new(bevy::mesh::PrimitiveTopology::TriangleList, bevy::asset::RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, pos)
        .with_inserted_attribute(load::FACING, V::Snorm16x4(facing))
        .with_inserted_attribute(load::TINT, V::Unorm8x4(tint))
        .with_inserted_attribute(load::LIGHT, V::Unorm8x4(light))
        .with_inserted_attribute(load::BENT, V::Snorm8x4(bent))
        .with_inserted_attribute(load::MAKE, V::Unorm8x4(make))
        .with_inserted_indices(bevy::mesh::Indices::U32(index))
}

/// The bits the flood throws, out of sight until it gets here.
#[derive(Component)]
struct Wreckage;

pub fn build(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut images: ResMut<Assets<Image>>,
    mut stones: ResMut<Assets<TownMaterial>>,
    mut leaves: ResMut<Assets<TreeMaterial>>,
    mut rivers: ResMut<Assets<RiverMaterial>>,
    maps: Res<Maps>,
    env: Res<Env>,
    mayhem: Res<crate::mayhem::Mayhem>,
    front: Res<crate::breach::Front>,
) {
    let (shadow, from_sun) = shadow();
    let shadow = images.add(shadow);
    let street = images.add(picture("bake/street.png", ImageAddressMode::ClampToEdge, 4));
    let (cars, sides) = (images.add(crate::cars::table(&mayhem)), images.add(crate::cars::sides()));
    let air = images.add(load::raw(load::bytes("bake/street_air.rgba16f"), 117, 12, 9, TextureFormat::Rgba16Float, 1));
    commands.insert_resource(Street { picture: street.clone(), shadow: shadow.clone(), from_sun, cars: cars.clone(), sides: sides.clone(), air });
    let valley = load::bytes("bake/valley_above.rgba16f");
    let after = images.add(load::raw(after(&valley), 1024, 1280, 1, TextureFormat::Rgba16Float, 1));
    let stone = stones.add(TownMaterial {
        after: after.clone(),
        env: *env,
        scan_color: maps.scan_color.clone(),
        scan_shape: maps.scan_shape.clone(),
        sky: maps.sky.clone(),
        street,
        shadow: shadow.clone(),
        from_sun,
        pieces: images.add(pieces()),
        cars,
        sides,
        rooms: images.add(load::rooms(crate::PHONE)),
        front: front.shape.clone(),
    });
    let mut tiled = |name: &str| {
        let mut im = picture(&format!("bake/tree_{name}.jpg"), ImageAddressMode::Repeat, 4);
        im.sampler = load::sampler(ImageAddressMode::Repeat, ImageAddressMode::Repeat, 4);
        images.add(im)
    };
    let (bark, bark_shape, twigs) = (tiled("trunk"), tiled("trunk_shape"), tiled("twigs"));
    let river = rivers.add(RiverMaterial {
        after: after.clone(),
        env: *env,
        sky: maps.sky.clone(),
        above: maps.above.clone(),
        sun: maps.air_sun.clone(),
        light: maps.air_light.clone(),
        valley: images.add(load::raw(valley, 1024, 640, 1, TextureFormat::Rgba16Float, 1)),
        shadow: shadow.clone(),
        from_sun,
    });
    let water = crate::surfaces::grid(|x, y| Vec3::new(90.0 + 2400.0 * (x as f32 / 48.0).powi(2), -7.5, -400.0 + 800.0 * y as f32 / 16.0), 48, 16);
    commands.spawn((Mesh3d(meshes.add(water)), MeshMaterial3d(river.clone()), Transform::IDENTITY, NoFrustumCulling, NotShadowCaster, NotShadowReceiver));
    let leaf = leaves.add(TreeMaterial { env: *env, leaves: images.add(picture("bake/leaves.png", ImageAddressMode::ClampToEdge, 4)), bark, bark_shape, twigs, sky: maps.sky.clone(), shadow, from_sun, front: front.shape.clone() });
    let still = || (NotShadowCaster, NotShadowReceiver);
    for mesh in load::meshes("town") {
        commands.spawn((Mesh3d(meshes.add(mesh)), MeshMaterial3d(stone.clone()), Transform::IDENTITY, still()));
    }
    commands.spawn((Mesh3d(meshes.add(wreckage(if crate::PHONE { 400 } else { 4400 }))), MeshMaterial3d(stone.clone()), Transform::IDENTITY, NoFrustumCulling, Wreckage, Visibility::Hidden, still()));
    let trees: Vec<_> = load::meshes("trees").into_iter().map(|m| meshes.add(m)).collect();
    let stand = load::bytes("bake/trees.bin");
    for t in stand[4..].chunks_exact(36) {
        let kind = u32::from_le_bytes(t[..4].try_into().unwrap()) as usize;
        let f = floats(&t[4..]);
        // the light where it stands, as one number
        let [r, g, b] = [f[5], f[6], f[7]].map(|c| ((c / 32.0).clamp(0.0, 1.0).sqrt() * 255.0) as u32);
        commands.spawn((
            Tree { kind, size: SIZES - 1 },
            Mesh3d(trees[kind * SIZES + SIZES - 1].clone()),
            MeshMaterial3d(leaf.clone()),
            Transform::from_xyz(f[0], f[1], f[2]).with_rotation(Quat::from_rotation_y(f[3])).with_scale(Vec3::splat(f[4])),
            MeshTag::new(r | g << 8 | b << 16),
            still(),
        ));
    }
    commands.insert_resource(Town { stone, leaf, river, trees });
}

fn tell(env: Res<Env>, town: Res<Town>, mut bits: Query<&mut Visibility, With<Wreckage>>, mut stones: ResMut<Assets<TownMaterial>>, mut leaves: ResMut<Assets<TreeMaterial>>, mut rivers: ResMut<Assets<RiverMaterial>>) {
    if let Some(mut m) = rivers.get_mut(&town.river) {
        m.env = *env;
    }
    for mut v in &mut bits {
        v.set_if_neq(if env.broke.x > 20.0 { Visibility::Inherited } else { Visibility::Hidden });
    }
    if let Some(mut m) = stones.get_mut(&town.stone) {
        m.env = *env;
    }
    if let Some(mut m) = leaves.get_mut(&town.leaf) {
        m.env = *env;
    }
}

/// Trees further off have fewer, bigger sprays.
fn thin_out(town: Res<Town>, cam: Query<&Transform, With<Camera3d>>, mut trees: Query<(&Transform, &mut Tree, &mut Mesh3d), Without<Camera3d>>) {
    let Ok(cam) = cam.single() else { return };
    for (at, mut tree, mut mesh) in &mut trees {
        let d = at.translation.distance(cam.translation) / at.scale.x;
        // a little further to change back, so none flickers between two
        let size = FAR.iter().enumerate().filter(|(i, f)| d > **f * if tree.size > *i { 0.94 } else { 1.0 }).count();
        if size != tree.size {
            tree.size = size;
            mesh.0 = town.trees[tree.kind * SIZES + size].clone();
        }
    }
}
