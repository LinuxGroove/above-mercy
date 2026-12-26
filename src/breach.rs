//! The dam giving way: when, on which side, how it comes apart, and the lake
//! that comes through. common.wesl has the same gap and the same timing, so
//! the wall, the blocks, the water and the spray all agree without talking.
//!
//! Places are metres round the wall as the third mockup has it (`w`; the
//! shaders turn it about when the other side goes) and up it.

use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::NoFrustumCulling;
use bevy::image::{ImageAddressMode, ImageSampler, ImageSamplerDescriptor};
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshVertexAttribute, MeshVertexBufferLayoutRef, PrimitiveTopology, VertexFormat};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::RenderApp;
use bevy::render::extract_resource::ExtractResource;
use bevy::render::render_resource::{AsBindGroup, RenderPipelineDescriptor, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::cracks::{Dice, Wall, thick};
use crate::load;
use crate::look::{Env, Maps, shader, shader_with};

const RUBBLE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a31");
const TORRENT: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a32");

/// Where the flood is and what it does to things, for every shader it touches.
pub const FLOOD: &str = include_str!("shaders/flood.wesl");
/// What it does to whatever isn't held down.
pub const TAKEN: &str = include_str!("shaders/taken.wesl");

const MIDDLE: MeshVertexAttribute = MeshVertexAttribute::new("Middle", 988_540_111, VertexFormat::Float32x4);
const MORE: MeshVertexAttribute = MeshVertexAttribute::new("More", 988_540_112, VertexFormat::Float32x4);

/// What's left standing in the end (`sill` in common.wesl).
const GAP: [(f32, f32); 12] = [
    (-49.0, 216.0),
    (-47.0, 198.0),
    (-39.0, 152.0),
    (-27.0, 120.0),
    (-10.0, 94.0),
    (8.0, 80.0),
    (24.0, 85.0),
    (38.0, 104.0),
    (50.0, 141.0),
    (60.0, 178.0),
    (67.0, 206.0),
    (69.0, 216.0),
];

pub fn sill(w: f32) -> f32 {
    let Some(i) = GAP.windows(2).position(|g| w > g[0].0 && w <= g[1].0) else { return 216.0 };
    let (a, b) = (GAP[i], GAP[i + 1]);
    a.1 + (b.1 - a.1) * (w - a.0) / (b.0 - a.0)
}

/// How long after it gives way a spot goes. It bursts through low in the
/// middle and tears outwards (`hole` in common.wesl).
pub fn goes(at: Vec2) -> f32 {
    ((at.x - 8.0) * 0.92).hypot((at.y - 125.0) / 1.3) / 25.0
}

/// The dam giving way.
#[derive(Resource, Clone, Copy, Default)]
pub struct Breach {
    /// Seconds since, once it has.
    pub since: Option<f32>,
    pub side: f32,
}

/// Starts with the dam already gone for this long (`--broken=`).
#[derive(Resource)]
pub struct Already(pub f32);

/// The map of what goes when covers this much of the wall.
const LO: Vec2 = Vec2::new(-54.0, 72.0);
const SIZE: Vec2 = Vec2::new(128.0, 144.0);
const MAP: (usize, usize) = (1024, 1152);
/// How long the map's times run to, and how big a block is.
const LAST: f32 = 8.0;
const BLOCK: f32 = 5.6;
const CELLS: (i32, i32) = (23, 26);

/// A time as the map can keep it. The wall opens by the map and the blocks fall
/// by their own times: a frame between the two and you see through the dam.
fn kept(t: f32) -> f32 {
    (t / LAST * 255.0).floor().min(254.0) / 255.0 * LAST
}

struct Cell {
    at: Vec2,
    /// When it goes; `None` stays.
    goes: Option<f32>,
    /// Whether it came apart from its neighbours, or is part of one of them:
    /// concrete breaks in every size, not one.
    own: bool,
}

/// The blocks the wall comes apart in, by rows.
fn cells() -> Vec<Cell> {
    let mut dice = Dice::new(8);
    let mut out = vec![];
    for y in 0..CELLS.1 {
        for x in 0..CELLS.0 {
            // laid like the pours, every other row half along
            let at = LO + Vec2::new((x as f32 + 0.5 + (y % 2) as f32 * 0.5 - 0.25) + (dice.f() - 0.5) * 0.95, (y as f32 + 0.5) + (dice.f() - 0.5) * 0.95) * BLOCK;
            let stays = at.y < sill(at.x) + dice.range(-5.0, 5.0) || sill(at.x) > 212.0;
            let late = dice.f() * 0.4;
            // whole slabs in some places, all small in others
            let own = dice.f() < 0.30 + 0.62 * (0.5 + 0.5 * (at.x * 0.13 + 1.9 * (at.y * 0.09).sin()).sin());
            out.push(Cell { at, goes: (!stays).then(|| kept(goes(at) + late)), own });
        }
    }
    out
}

fn near(cells: &[Cell], p: Vec2) -> impl Iterator<Item = &Cell> {
    let c = ((p - LO) / BLOCK).floor();
    (-2..=2).flat_map(move |dy| (-2..=2).map(move |dx| (c.x as i32 + dx, c.y as i32 + dy))).filter(|&(x, y)| x >= 0 && y >= 0 && x < CELLS.0 && y < CELLS.1).map(|(x, y)| &cells[(y * CELLS.0 + x) as usize]).filter(|c| c.own)
}

/// The map the shaders read: when each bit of the wall goes (255 for never),
/// and how far what stays is from what doesn't.
pub fn going() -> Image {
    let cells = cells();
    let (w, h) = MAP;
    let mut when = vec![255u8; w * h];
    let rows: Vec<&mut [u8]> = when.chunks_mut(w * 128).collect();
    std::thread::scope(|s| {
        for (k, part) in rows.into_iter().enumerate() {
            let cells = &cells;
            s.spawn(move || {
                for (i, v) in part.iter_mut().enumerate() {
                    let (x, y) = (i % w, i / w + k * 128);
                    let p = Vec2::new(LO.x + (x as f32 + 0.5) / w as f32 * SIZE.x, LO.y + SIZE.y - (y as f32 + 0.5) / h as f32 * SIZE.y);
                    let c = near(cells, p).min_by(|a, b| a.at.distance_squared(p).total_cmp(&b.at.distance_squared(p)));
                    if let Some(t) = c.and_then(|c| c.goes) {
                        *v = (t / LAST * 255.0).round() as u8;
                    }
                }
            });
        }
    });
    // how far to the gap, by walking the map both ways
    let step = SIZE.x / w as f32;
    let mut far: Vec<f32> = when.iter().map(|&v| if v < 255 { 0.0 } else { 99.0 }).collect();
    for back in [false, true] {
        for n in 0..w * h {
            let i = if back { w * h - 1 - n } else { n };
            let (x, y) = ((i % w) as i32, (i / w) as i32);
            let s = if back { 1 } else { -1 };
            for (dx, dy, d) in [(s, 0, 1.0), (0, s, 1.0), (s, s, 1.414), (-s, s, 1.414)] {
                let (nx, ny) = (x + dx, y + dy);
                if nx >= 0 && ny >= 0 && nx < w as i32 && ny < h as i32 {
                    far[i] = far[i].min(far[ny as usize * w + nx as usize] + d * step);
                }
            }
        }
    }
    let data = when.iter().zip(&far).flat_map(|(&t, &d)| [t, (d / 8.0 * 255.0).min(255.0) as u8]).collect();
    load::raw(data, w as u32, h as u32, 1, TextureFormat::Rg8Unorm, 1)
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
struct RubbleMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    sky: Handle<Image>,
    #[texture(3, dimension = "2d_array")]
    #[sampler(4)]
    panel_color: Handle<Image>,
    #[texture(5, dimension = "2d_array")]
    panel_shape: Handle<Image>,
    #[texture(6, dimension = "3d")]
    #[sampler(8)]
    sun: Handle<Image>,
    #[texture(7, dimension = "3d")]
    light: Handle<Image>,
    #[texture(9)]
    wall: Handle<Image>,
    #[texture(10)]
    wall_light: Handle<Image>,
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct TorrentMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1)]
    #[sampler(2)]
    sky: Handle<Image>,
    #[texture(3, dimension = "3d")]
    #[sampler(5)]
    sun: Handle<Image>,
    #[texture(4, dimension = "3d")]
    light: Handle<Image>,
    #[texture(6)]
    #[sampler(7)]
    foam: Handle<Image>,
    #[texture(8, dimension = "3d", visibility(vertex, fragment))]
    #[sampler(9, visibility(vertex, fragment))]
    shape: Handle<Image>,
    #[texture(10, dimension = "3d", visibility(vertex, fragment))]
    churn: Handle<Image>,
}

fn only(d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, with: &[MeshVertexAttribute]) -> Result<(), SpecializedMeshPipelineError> {
    d.primitive.cull_mode = None;
    if !d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
        let at: Vec<_> = with.iter().enumerate().map(|(i, a)| a.at_shader_location(i as u32)).collect();
        d.vertex.buffers = vec![layout.0.get_layout(&at)?];
    }
    Ok(())
}

impl Material for RubbleMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        RUBBLE.into()
    }
    fn fragment_shader() -> ShaderRef {
        RUBBLE.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        only(d, layout, &[Mesh::ATTRIBUTE_POSITION, MIDDLE, MORE])
    }
}

impl Material for TorrentMaterial {
    fn vertex_shader() -> ShaderRef {
        TORRENT.into()
    }
    fn fragment_shader() -> ShaderRef {
        TORRENT.into()
    }
    /// The front hides most of the canyon once it's in the town, and a good
    /// deal of itself, so its depth is laid down first too.
    fn prepass_vertex_shader() -> ShaderRef {
        TORRENT.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        if d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            d.vertex.entry_point = Some("depth".into());
            d.primitive.cull_mode = None;
            d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0)])?];
            return Ok(());
        }
        d.vertex.entry_point = Some("vertex".into());
        only(d, layout, &[Mesh::ATTRIBUTE_POSITION])
    }
}

/// A block mesh as it's put together.
#[derive(Default)]
struct Shape {
    at: Vec<[f32; 3]>,
    middle: Vec<[f32; 4]>,
    more: Vec<[f32; 4]>,
    index: Vec<u32>,
}

impl Shape {
    fn mesh(self) -> Mesh {
        Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, self.at)
            .with_inserted_attribute(MIDDLE, self.middle)
            .with_inserted_attribute(MORE, self.more)
            .with_inserted_indices(Indices::U32(self.index))
    }

    /// Adds a block: an outline on the wall, from one depth to another.
    fn block(&mut self, round: &[Vec2], c: Vec2, deep: (f32, f32), t: f32, seed: f32, size: f32) {
        let mid = [c.x, c.y, (deep.0 + deep.1) * 0.5, t];
        let base = self.at.len() as u32;
        let n = round.len() as u32;
        // rings: in the middle of the front, out over its edge, back, and in again
        let rings = [(0.0, 0.0), (0.5, 0.0), (0.92, 0.0), (1.0, 0.0), (1.0, 0.25), (1.0, 0.5), (1.0, 0.75), (1.0, 1.0), (0.75, 1.0), (0.4, 1.0), (0.0, 1.0)];
        for (r, d) in rings {
            for p in round {
                let q = c + (*p - c) * r;
                self.at.push([q.x, q.y, deep.0 + (deep.1 - deep.0) * d]);
                self.middle.push(mid);
                self.more.push([seed, size, if d == 0.0 && deep.0 == 0.0 { 1.0 } else { 0.0 }, r]);
            }
        }
        for k in 0..rings.len() as u32 - 1 {
            for i in 0..n {
                let (a, b) = (base + k * n + i, base + k * n + (i + 1) % n);
                self.index.extend([a, b, a + n, b, b + n, a + n]);
            }
        }
    }
}

/// The blocks that come out of the wall.
fn blocks() -> Mesh {
    let cells = cells();
    let mut out = Shape::default();
    let mut dice = Dice::new(21);
    for c in cells.iter().filter(|c| c.own) {
        let Some(t) = c.goes else { continue };
        // its outline: a square cut down by every neighbour
        let mut round = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)].map(|(x, y)| c.at + Vec2::new(x, y) * BLOCK * 2.0).to_vec();
        for o in near(&cells, c.at).filter(|o| o.at != c.at) {
            let (m, n) = ((c.at + o.at) * 0.5, o.at - c.at);
            let mut cut = vec![];
            for (i, &a) in round.iter().enumerate() {
                let b = round[(i + 1) % round.len()];
                let (da, db) = ((a - m).dot(n), (b - m).dot(n));
                if da <= 0.0 {
                    cut.push(a);
                }
                if da * db < 0.0 {
                    cut.push(a + (b - a) * da / (da - db));
                }
            }
            round = cut;
        }
        for p in &mut round {
            p.y = p.y.min(209.5);
        }
        // each side in two or three, so it can break up unevenly
        let fine: Vec<Vec2> = (0..round.len()).flat_map(|i| { let (a, b) = (round[i], round[(i + 1) % round.len()]); let k = ((a.distance(b) / 1.1).ceil() as usize).max(1); (0..k).map(move |j| a + (b - a) * j as f32 / k as f32) }).collect();
        let th = thick(c.at.y);
        let size = ((0..round.len()).map(|i| round[i].perp_dot(round[(i + 1) % round.len()])).sum::<f32>().abs() * 0.5).sqrt();
        for (k, d) in [(0.0, 5.5), (5.5, 13.0), (13.0, 23.0f32)].into_iter().enumerate() {
            if d.0 > th - 3.0 {
                break;
            }
            out.block(&fine, c.at, (d.0, d.1.min(th)), t + k as f32 * 0.16, (dice.f() * 1e6).floor(), size);
        }
    }
    out.mesh()
}

/// The torn section through what's left standing, under the water.
fn section() -> Mesh {
    let mut out = Shape::default();
    let mut dice = Dice::new(5);
    let (nw, nk) = (240u32, 90u32);
    let steps: Vec<f32> = (0..=nw / 8).map(|_| dice.range(-5.5, 5.5)).collect();
    for k in 0..=nk {
        for i in 0..=nw {
            let w: f32 = -49.5 + 119.0 * i as f32 / nw as f32;
            // stepped along the pours and the lifts
            let s: f32 = ((sill((w / 4.0).floor() * 4.0 + 2.0) + steps[(i / 8) as usize]) / 1.52).floor() * 1.52;
            let s = s.min(209.0);
            let f: f32 = k as f32 / nk as f32;
            let jag = (dice.f() - 0.5) * 2.2 * (f.min(1.0 - f) * 8.0).min(1.0);
            let y = s - 2.0 + jag;
            // from the face to the back, whatever the height does
            out.at.push([w, y, thick(y) - thick(s) * (1.0 - f)]);
            out.middle.push([w, s, 0.0, -2.0]);
            out.more.push([0.0, BLOCK, 0.0, 0.0]);
            if i < nw && k < nk {
                let a = k * (nw + 1) + i;
                out.index.extend([a, a + 1, a + nw + 1, a + 1, a + nw + 2, a + nw + 1]);
            }
        }
    }
    out.mesh()
}

fn sheet(nx: u32, ny: u32, at: impl Fn(f32, f32) -> [f32; 3]) -> Mesh {
    // narrow strips, so a corner is still at hand when its neighbours want it:
    // working each of them out is most of what the water costs
    const STRIP: u32 = 10;
    let mut p = vec![];
    let mut index = vec![];
    for y in 0..=ny {
        for x in 0..=nx {
            p.push(at(x as f32 / nx as f32, y as f32 / ny as f32));
        }
    }
    for left in (0..nx).step_by(STRIP as usize) {
        for y in 0..ny {
            for x in left..(left + STRIP).min(nx) {
                let a = y * (nx + 1) + x;
                index.extend([a, a + 1, a + nx + 1, a + 1, a + nx + 2, a + nx + 1]);
            }
        }
    }
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD).with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, p).with_inserted_indices(Indices::U32(index))
}

#[derive(Resource)]
struct Parts {
    rubble: Handle<RubbleMaterial>,
    torrent: Handle<TorrentMaterial>,
}

/// Everything here waits out of sight until it's needed. It's drawn for the
/// first frames, as nothing, so its shaders are ready when the wall goes.
#[derive(Component)]
struct Waits;

/// The fall and the canyon's floor, fine and coarse: from down in the town the
/// fine ones are closer together than the picture's own dots.
#[derive(Component)]
struct Sizes([Handle<Mesh>; 2]);

/// How far down the valley the coarse ones do.
const TOWNWARD: f32 = 620.0;

/// The front of the flood as pictures of real water, from front_look.py: one
/// for each moment, going round and round.
#[derive(Resource, Clone, ExtractResource)]
#[extract_app(RenderApp)]
pub struct Front {
    /// How far each spot stands off a slanted plane.
    pub shape: Handle<Image>,
    /// How torn it is, how fast it goes, and whether it's there.
    pub churn: Handle<Image>,
}
const FRONT: [u32; 3] = [320, 160, 96];

impl FromWorld for Front {
    fn from_world(world: &mut World) -> Self {
        let mut images = world.resource_mut::<Assets<Image>>();
        let mut open = |name: &str, format| {
            let raw = zstd::decode_all(&load::bytes(name)[..]).expect("the front of the flood");
            let mut im = load::raw(raw, FRONT[0], FRONT[1], FRONT[2], format, 1);
            im.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
                address_mode_u: ImageAddressMode::Repeat,
                address_mode_v: ImageAddressMode::ClampToEdge,
                address_mode_w: ImageAddressMode::Repeat,
                ..ImageSamplerDescriptor::linear()
            });
            images.add(im)
        };
        Self { shape: open("bake/front_shape.z", TextureFormat::R16Float), churn: open("bake/front_foam.z", TextureFormat::Rgba8Unorm) }
    }
}

pub fn plugin(app: &mut App) {
    app.add_plugins((MaterialPlugin::<RubbleMaterial>::default(), MaterialPlugin::<TorrentMaterial>::default())).init_resource::<Breach>().init_resource::<Front>();
    {
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        let _ = shaders.insert(&RUBBLE, shader("rubble.wesl", include_str!("shaders/rubble.wesl")));
        let _ = shaders.insert(&TORRENT, shader_with("torrent.wesl", include_str!("shaders/torrent.wesl"), &[("flood.wesl", FLOOD)]));
    }
    app.add_systems(Startup, build).add_systems(Update, (go_on, watch, sizes).chain());
}

fn build(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut rubble: ResMut<Assets<RubbleMaterial>>, mut torrent: ResMut<Assets<TorrentMaterial>>, mut images: ResMut<Assets<Image>>, maps: Res<Maps>, env: Res<Env>, front: Res<Front>) {
    let (sky, sun, light) = (maps.sky.clone(), maps.air_sun.clone(), maps.air_light.clone());
    let r = rubble.add(RubbleMaterial { env: *env, sky: sky.clone(), sun: sun.clone(), light: light.clone(), wall: maps.wall.clone(), wall_light: maps.wall_light.clone(), panel_color: maps.panel_color.clone(), panel_shape: maps.panel_shape.clone() });
    // froth, from tools/bake/foam.py
    const FOAM: usize = 1024;
    let (froth, n) = load::mips(load::bytes("bake/foam.rgba8"), FOAM, FOAM, false);
    let mut foam = load::raw(froth, FOAM as u32, FOAM as u32, 1, TextureFormat::Rgba8Unorm, n);
    foam.sampler = load::sampler(ImageAddressMode::Repeat, ImageAddressMode::Repeat, 8);
    let t = torrent.add(TorrentMaterial { env: *env, sky, sun, light, foam: images.add(foam), shape: front.shape.clone(), churn: front.churn.clone() });
    let still = || (NoFrustumCulling, NotShadowCaster, NotShadowReceiver, Waits, Visibility::Inherited);
    for m in [blocks(), section()] {
        commands.spawn((Mesh3d(meshes.add(m)), MeshMaterial3d(r.clone()), still()));
    }
    let fall = |k: u32| sheet(260 / k, 380 / k, |x, y| [-47.5 + 113.5 * x, -0.1 + 6.5 * y, 0.0]);
    let floor = |k: u32| sheet(400 / k, 220 / k, |x, y| [40.0 + 430.0 * x, -130.0 + 260.0 * y, 1.0]);
    for sizes in [[fall(1), fall(2)], [floor(1), floor(2)]] {
        let sizes = sizes.map(|m| meshes.add(m));
        commands.spawn((Mesh3d(sizes[0].clone()), Sizes(sizes), MeshMaterial3d(t.clone()), still()));
    }
    // the front: as fine as it was worked out over its face, and drawn out
    // further and further back up the valley
    let long = |f: f32| if f < 0.70 { -8.0 + f / 0.70 * 64.0 } else { 56.0 + 14.0 * ((f - 0.70) / 0.30) + 420.0 * ((f - 0.70f32) / 0.30).powi(3) };
    let (across, along) = if crate::PHONE { (420, 130) } else { (1240, 230) };
    let front = sheet(across, along, |x, y| [-300.0 + 600.0 * x, long(y), 2.0]);
    commands.spawn((Mesh3d(meshes.add(front)), MeshMaterial3d(t.clone()), still()));
    commands.insert_resource(Parts { rubble: r, torrent: t });
}

fn sizes(cam: Query<&Transform, With<Camera3d>>, mut sheets: Query<(&mut Mesh3d, &Sizes)>) {
    let Some(cam) = cam.iter().next() else { return };
    for (mut mesh, Sizes(sizes)) in &mut sheets {
        mesh.set_if_neq(Mesh3d(sizes[(cam.translation.x > TOWNWARD) as usize].clone()));
    }
}

/// Runs the break on once the wall has nothing left.
pub fn go_on(time: Res<Time>, already: Option<Res<Already>>, mut wall: ResMut<Wall>, mut breach: ResMut<Breach>) {
    if wall.over() {
        match &mut breach.since {
            Some(s) => *s += time.delta_secs(),
            None => {
                // the side with the worst of it
                let lean: f32 = wall.leaks.iter().map(|l| l.at.x.clamp(-60.0, 60.0) * l.power).sum();
                *breach = Breach { since: Some(already.map_or(0.0, |a| a.0)), side: if lean < 0.0 { -1.0 } else { 1.0 } };
            }
        }
    }
    let Some(since) = breach.since else { return };
    // a leak goes with the wall it came through
    let side = breach.side;
    wall.leaks.retain(|l| {
        let at = Vec2::new(l.at.x * side, l.at.y);
        at.y < sill(at.x) || goes(at) > since
    });
}

/// Shows it.
#[allow(clippy::too_many_arguments)]
fn watch(
    breach: Res<Breach>,
    mut env: ResMut<Env>,
    parts: Res<Parts>,
    mut rubble: ResMut<Assets<RubbleMaterial>>,
    mut torrent: ResMut<Assets<TorrentMaterial>>,
    mut waits: Query<&mut Visibility, With<Waits>>,
    mut frames: Local<u32>,
) {
    *frames += 1;
    let Some(since) = breach.since else {
        if env.broke.x >= 0.0 || *frames == 90 {
            env.broke = Vec4::new(-1.0, 1.0, 0.0, 0.0);
            for mut v in &mut waits {
                *v = Visibility::Hidden;
            }
        }
        return;
    };
    if env.broke.x < 0.0 {
        for mut v in &mut waits {
            *v = Visibility::Inherited;
        }
    }
    env.broke = Vec4::new(since, breach.side, 0.0, 0.0);
    if let Some(mut m) = rubble.get_mut(&parts.rubble) {
        m.env = *env;
    }
    if let Some(mut m) = torrent.get_mut(&parts.torrent) {
        m.env = *env;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_gap_opens_from_the_middle_and_leaves_the_ends() {
        let cells = cells();
        assert_eq!(cells.len(), (CELLS.0 * CELLS.1) as usize);
        let first = cells.iter().filter_map(|c| c.goes).fold(f32::MAX, f32::min);
        let last = cells.iter().filter_map(|c| c.goes).fold(0.0, f32::max);
        assert!(first < 0.5 && last > 2.5 && last < LAST - 0.5, "from {first} to {last}");
        // the blocks and the map say the same
        assert!(cells.iter().filter_map(|c| c.goes).all(|t| (kept(t + 1e-4) - t).abs() < 1e-5 && t <= 254.0 / 255.0 * LAST));
        assert!(cells.iter().filter(|c| c.at.x < -50.0 || c.at.x > 70.0 || c.at.y < 74.0).all(|c| c.goes.is_none()));
    }
}
