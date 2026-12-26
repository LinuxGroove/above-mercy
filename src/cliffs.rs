//! Photo-scanned cliffs and boulders, set into the canyon's walls by
//! `tools/bake/cliffs_place.py`. Each keeps its own light, traced where it
//! stands, at the corners of its middle size.

use bevy::asset::RenderAssetUsages;
use bevy::image::ImageAddressMode;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshTag, MeshVertexAttribute, MeshVertexBufferLayoutRef, PrimitiveTopology, VertexAttributeValues, VertexFormat};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, RenderPipelineDescriptor, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::load;
use crate::look::{Env, Maps, SCAN, ScanSize, shader, shader_with};

const CLIFF: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a61");

const CLIFF_DEPTH: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a62");

/// The scans in the order the bake numbers them, by name (the names are also
/// what `tools/pack-assets.sh` ships), and which are only boulders.
const ROCKS: [(&str, bool); 8] = [
    ("boulder_01", true),
    ("mountainside", false),
    ("namaqualand_boulder_02", true),
    ("namaqualand_boulder_03", true),
    ("namaqualand_boulder_04", true),
    ("namaqualand_boulder_06", true),
    ("namaqualand_cliff_01", false),
    ("namaqualand_cliff_02", false),
];
/// Sizes a scan comes in, and how many times its own radius off the lighter
/// ones take over. The last three are `cliffs_far.py`'s, for the walls seen
/// from the town. Past `GONE` a piece is a couple of dots across.
const SIZES: usize = 6;
const LIT: usize = 3;
const FAR: [f32; 5] = [2.4, 7.5, 18.0, 40.0, 90.0];
const GONE: f32 = 700.0;

const ALONG: MeshVertexAttribute = MeshVertexAttribute::new("Along", 988_540_106, VertexFormat::Snorm16x4);
/// Which lit corners are nearest, and how much of each.
const NEAREST: MeshVertexAttribute = MeshVertexAttribute::new("Nearest", 988_540_107, VertexFormat::Uint16x4);
const SHARES: MeshVertexAttribute = MeshVertexAttribute::new("Shares", 988_540_108, VertexFormat::Unorm8x4);

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct CliffMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    color: Handle<Image>,
    /// Which way it leans, how rough it is and how open.
    #[texture(3)]
    shape: Handle<Image>,
    #[texture(4)]
    #[sampler(5)]
    sky: Handle<Image>,
    #[texture(6, filterable = false)]
    pieces: Handle<Image>,
    #[texture(7)]
    light: Handle<Image>,
    #[texture(8)]
    sun: Handle<Image>,
    #[texture(9, dimension = "2d_array")]
    #[sampler(10)]
    scan_color: Handle<Image>,
    #[texture(11, dimension = "2d_array")]
    scan_shape: Handle<Image>,
    /// Its picture's middling colour, and how many metres it covers.
    #[uniform(12)]
    middling: Vec4,
}

impl Material for CliffMaterial {
    fn vertex_shader() -> ShaderRef {
        CLIFF.into()
    }
    fn fragment_shader() -> ShaderRef {
        CLIFF.into()
    }
    /// They hide much of the canyon's own rock, which is dear to draw, so
    /// their depth is laid down before anything is coloured.
    fn prepass_vertex_shader() -> ShaderRef {
        CLIFF_DEPTH.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        if d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0)])?];
            return Ok(());
        }
        d.vertex.buffers = vec![layout.0.get_layout(&[
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            Mesh::ATTRIBUTE_UV_0.at_shader_location(1),
            load::FACING.at_shader_location(2),
            ALONG.at_shader_location(3),
            NEAREST.at_shader_location(4),
            SHARES.at_shader_location(5),
        ])?];
        Ok(())
    }
}

#[derive(Component)]
struct Cliff {
    model: usize,
    size: usize,
    radius: f32,
}

#[derive(Resource)]
struct Cliffs {
    looks: Vec<Handle<CliffMaterial>>,
    meshes: Vec<Handle<Mesh>>,
}

pub fn plugin(app: &mut App) {
    app.add_plugins(MaterialPlugin::<CliffMaterial>::default());
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&CLIFF, shader_with("cliff.wesl", include_str!("shaders/cliff.wesl"), &[("scan.wesl", SCAN)]));
    let _ = shaders.insert(&CLIFF_DEPTH, shader("cliff_depth.wesl", include_str!("shaders/cliff_depth.wesl")));
    app.add_systems(Startup, build).add_systems(PostUpdate, (tell, thin_out));
}

/// A scan's two pictures: its colour, and its shape with how rough and how
/// open it is beside. And the colour's average.
fn pictures(name: &str, size: u32) -> ([Image; 2], Vec3) {
    let open = |what: &str| {
        let im = load::picture(&format!("cliffs/{name}_{what}.jpg"));
        if im.width() == size { im } else { im.resize_exact(size, size, image::imageops::FilterType::Triangle) }.to_rgba8()
    };
    let color = open("col");
    let mut shape = open("nor");
    for (n, a) in shape.pixels_mut().zip(open("arm").pixels()) {
        (n.0[2], n.0[3]) = (a.0[1], a.0[0]);
    }
    let small = image::imageops::thumbnail(&color, 64, 64);
    let average = small.pixels().map(|p| Vec3::from([0, 1, 2].map(|k| (p.0[k] as f32 / 255.0).powf(2.2)))).sum::<Vec3>() / small.len() as f32 * 4.0;
    let made = [(color, TextureFormat::Rgba8UnormSrgb), (shape, TextureFormat::Rgba8Unorm)].map(|(im, format)| {
        let (data, n) = load::mips(im.into_raw(), size as usize, size as usize, false);
        let mut im = load::raw(data, size, size, 1, format, n);
        im.sampler = load::sampler(ImageAddressMode::Repeat, ImageAddressMode::Repeat, 8);
        im
    });
    (made, average)
}

/// Reads its way along the packed file.
struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> &'a [u8] {
        let (a, b) = self.0.split_at(n);
        self.0 = b;
        a
    }
    fn count(&mut self) -> usize {
        u32::from_le_bytes(self.take(4).try_into().unwrap()) as usize
    }
    fn floats<const N: usize>(&mut self) -> [f32; N] {
        let b = self.take(N * 4);
        std::array::from_fn(|k| f32::from_le_bytes(b[k * 4..k * 4 + 4].try_into().unwrap()))
    }
    /// A mesh, how far its furthest corner is, and how many metres its
    /// picture covers.
    fn mesh(&mut self) -> (Mesh, f32, f32) {
        const CORNER: usize = 48;
        let (n, k) = (self.count(), self.count());
        let raw = self.take(n * CORNER);
        let f = |c: &[u8], o: usize| f32::from_le_bytes(c[o..o + 4].try_into().unwrap());
        let s = |c: &[u8], o: usize| [0, 2, 4, 6].map(|d| i16::from_le_bytes([c[o + d], c[o + d + 1]]));
        let corners = || raw.chunks_exact(CORNER);
        let pos: Vec<[f32; 3]> = corners().map(|c| [f(c, 0), f(c, 4), f(c, 8)]).collect();
        let uv: Vec<[f32; 2]> = corners().map(|c| [f(c, 12), f(c, 16)]).collect();
        let i: Vec<u32> = self.take(k * 4).chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect();
        let radius = pos.iter().map(|p| Vec3::from(*p).length()).fold(0.0, f32::max);
        let (mut real, mut drawn) = (0.0, 0.0);
        for t in i.chunks_exact(3) {
            let [a, b, c] = [t[0], t[1], t[2]].map(|k| Vec3::from(pos[k as usize]));
            real += (b - a).cross(c - a).length();
            let [a, b, c] = [t[0], t[1], t[2]].map(|k| Vec2::from(uv[k as usize]));
            drawn += (b - a).perp_dot(c - a).abs();
        }
        let mesh = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, pos)
            .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uv)
            .with_inserted_attribute(load::FACING, VertexAttributeValues::Snorm16x4(corners().map(|c| s(c, 20)).collect()))
            .with_inserted_attribute(ALONG, VertexAttributeValues::Snorm16x4(corners().map(|c| s(c, 28)).collect()))
            .with_inserted_attribute(NEAREST, VertexAttributeValues::Uint16x4(corners().map(|c| s(c, 36).map(|v| v as u16)).collect()))
            .with_inserted_attribute(SHARES, VertexAttributeValues::Unorm8x4(corners().map(|c| [c[44], c[45], c[46], c[47]]).collect()))
            .with_inserted_indices(Indices::U32(i));
        (mesh, radius, (real / drawn.max(1e-6)).sqrt())
    }
}

fn build(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut images: ResMut<Assets<Image>>, mut looks: ResMut<Assets<CliffMaterial>>, maps: Res<Maps>, env: Res<Env>, size: Res<ScanSize>) {
    const WIDE: usize = 4096;
    let size = size.0;
    let raw = zstd::decode_all(&load::bytes("bake/cliffs.z")[..]).expect("the cliffs");
    let mut r = Reader(&raw);
    let (kinds, count) = (r.count(), r.count());
    assert_eq!(kinds, ROCKS.len(), "the bake has other rocks");
    let more = zstd::decode_all(&load::bytes("bake/cliffs_far.z")[..]).expect("the cliffs far off");
    let mut m = Reader(&more);
    let models: Vec<(Mesh, f32, f32)> = (0..kinds * SIZES).map(|k| if k % SIZES < LIT { r.mesh() } else { m.mesh() }).collect();
    let (mut told, mut stand) = (vec![[0f32; 4]; count], Vec::with_capacity(count));
    for told in &mut told {
        let (model, first) = (r.count(), r.count());
        let f: [f32; 16] = r.floats();
        let turn = Quat::from_mat3(&Mat3::from_cols_slice(&f[4..13]));
        *told = [f[13], f[14], f[15], first as f32];
        stand.push((model, Transform { translation: Vec3::new(f[0], f[1], f[2]), rotation: turn, scale: Vec3::splat(f[3]) }));
    }
    let n = r.count();
    let lit = r.take(n * 8);
    let high = n.div_ceil(WIDE);
    let mut table = |from: usize| {
        let mut out = vec![0u8; WIDE * high * 4];
        for (k, c) in out.chunks_exact_mut(4).take(n).enumerate() {
            (0..4).for_each(|j| c[j] = lit[(from + j) * n + k]);
        }
        images.add(load::raw(out, WIDE as u32, high as u32, 1, TextureFormat::Rgba8Unorm, 1))
    };
    let (light, sun) = (table(0), table(4));
    let pieces = images.add(load::raw(told.iter().flatten().flat_map(|f| f.to_le_bytes()).collect(), count as u32, 1, 1, TextureFormat::Rgba32Float, 1));
    let read: Vec<([Image; 2], Vec3)> = std::thread::scope(|s| {
        let jobs = ROCKS.map(|(name, small)| s.spawn(move || pictures(name, if small { size / 2 } else { size })));
        jobs.into_iter().map(|j| j.join().unwrap()).collect()
    });
    let looks: Vec<_> = read
        .into_iter()
        .enumerate()
        .map(|(k, ([color, shape], middling))| {
            looks.add(CliffMaterial {
                env: *env,
                color: images.add(color),
                shape: images.add(shape),
                sky: maps.sky.clone(),
                pieces: pieces.clone(),
                light: light.clone(),
                sun: sun.clone(),
                scan_color: maps.scan_color.clone(),
                scan_shape: maps.scan_shape.clone(),
                middling: middling.extend(models[k * SIZES].2),
            })
        })
        .collect();
    let radii: Vec<f32> = models.iter().step_by(SIZES).map(|m| m.1).collect();
    let cliffs = Cliffs { looks, meshes: models.into_iter().map(|m| meshes.add(m.0)).collect() };
    for (k, (model, at)) in stand.into_iter().enumerate() {
        commands.spawn((
            Cliff { model, size: SIZES - 1, radius: radii[model] * at.scale.x },
            Mesh3d(cliffs.meshes[model * SIZES + SIZES - 1].clone()),
            MeshMaterial3d(cliffs.looks[model].clone()),
            at,
            MeshTag::new(k as u32),
            NotShadowCaster,
            NotShadowReceiver,
        ));
    }
    commands.insert_resource(cliffs);
}

fn tell(env: Res<Env>, cliffs: Res<Cliffs>, mut looks: ResMut<Assets<CliffMaterial>>) {
    for m in &cliffs.looks {
        if let Some(mut m) = looks.get_mut(m) {
            m.env = *env;
        }
    }
}

/// The further off a piece is, the lighter the one that's drawn.
fn thin_out(cliffs: Res<Cliffs>, cam: Query<(&Transform, &Projection), With<Camera3d>>, mut pieces: Query<(&Transform, &mut Cliff, &mut Mesh3d, &mut Visibility), Without<Camera3d>>) {
    let Ok((cam, lens)) = cam.single() else { return };
    let zoom = if let Projection::Perspective(p) = lens { (p.fov * 0.5).tan() / 0.5 } else { 1.0 };
    for (at, mut cliff, mut mesh, mut seen) in &mut pieces {
        let d = at.translation.distance(cam.translation) * zoom / cliff.radius;
        seen.set_if_neq(if d > GONE { Visibility::Hidden } else { Visibility::Inherited });
        let size = FAR.iter().enumerate().filter(|(i, f)| d > **f * if cliff.size > *i { 0.94 } else { 1.0 }).count();
        if size != cliff.size {
            cliff.size = size;
            mesh.0 = cliffs.meshes[cliff.model * SIZES + size].clone();
        }
    }
}
