//! The cars parked along Main Street: every one has its own paint, stands in
//! its own light, and goes with the water when it comes.

use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{MeshTag, MeshVertexBufferLayoutRef};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{
    AsBindGroup, BlendComponent, BlendFactor, BlendOperation, BlendState, Extent3d, RenderPipelineDescriptor, SpecializedMeshPipelineError, TextureDimension, TextureFormat, TextureViewDescriptor, TextureViewDimension,
};
use bevy::shader::ShaderRef;

use crate::load;
use crate::look::{Env, Maps, shader_with};
use crate::mayhem::{DENTS, Left, Mayhem};
use crate::town::{FromSun, Street, floats};

const CAR: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a51");

/// A car comes as four meshes: all of it, its glass, all of it with the
/// windows only dark, and hardly any of it.
const PARTS: usize = 4;
/// How far off the simpler ones take over.
pub const FAR: [f32; 2] = [38.0, 120.0];
/// How many stand along the street before anyone tries to leave; those being
/// driven come after them.
pub const PARKED: usize = 55;

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
#[bind_group_data(Glass)]
pub struct CarMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(1, filterable = false)]
    cars: Handle<Image>,
    #[texture(2, dimension = "2d_array", sample_type = "depth")]
    own_shadow: Handle<Image>,
    #[texture(3)]
    plates: Handle<Image>,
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
    #[uniform(11)]
    panes: Vec4,
    #[texture(13)]
    sides: Handle<Image>,
    #[texture(14, dimension = "3d")]
    #[sampler(15)]
    street_air: Handle<Image>,
    /// The water, for what it carries (taken.wesl).
    #[texture(16, dimension = "3d")]
    #[sampler(17)]
    front: Handle<Image>,
}

/// Whether it's the panes, which show what's behind them.
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
#[repr(C)]
pub struct Glass(bool);

impl From<&CarMaterial> for Glass {
    fn from(m: &CarMaterial) -> Glass {
        Glass(m.panes.x > 0.5)
    }
}

impl Material for CarMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        CAR.into()
    }
    fn fragment_shader() -> ShaderRef {
        CAR.into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        if self.panes.x > 0.5 { AlphaMode::Premultiplied } else { AlphaMode::Opaque }
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, key: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        d.vertex.buffers = vec![layout.0.get_layout(&[
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            load::FACING.at_shader_location(1),
            load::TINT.at_shader_location(2),
            load::LIGHT.at_shader_location(3),
            load::BENT.at_shader_location(4),
            load::MAKE.at_shader_location(5),
        ])?];
        if key.bind_group_data.0
            && let Some(f) = d.fragment.as_mut()
        {
            if let Some(t) = f.targets[0].as_mut() {
                // the alpha underneath is how much of it is moving water, and stays
                t.blend = Some(BlendState {
                    color: BlendComponent { src_factor: BlendFactor::One, dst_factor: BlendFactor::OneMinusSrcAlpha, operation: BlendOperation::Add },
                    alpha: BlendComponent { src_factor: BlendFactor::Zero, dst_factor: BlendFactor::One, operation: BlendOperation::Add },
                });
            }
        }
        Ok(())
    }
}

/// One of the cars, and which of its sizes is out.
#[derive(Component)]
struct Car {
    model: usize,
    size: usize,
}

/// A car's windows, up close.
#[derive(Component)]
struct Panes(Entity);

/// One that moves once the water's coming: which of the last minute's.
#[derive(Component)]
struct Moves {
    which: usize,
    /// Its line in the table.
    line: usize,
    /// Where it stands before that, if it's parked.
    stood: Transform,
}

/// Where whoever drives each model has their hips.
#[derive(Resource)]
pub struct Seats(pub Vec<Vec3>);

#[derive(Resource)]
struct Cars {
    body: Handle<CarMaterial>,
    glass: Handle<CarMaterial>,
    meshes: Vec<Handle<Mesh>>,
}

pub fn plugin(app: &mut App) {
    app.add_plugins(MaterialPlugin::<CarMaterial>::default());
    let parts = [("sunmap.wesl", include_str!("shaders/sunmap.wesl")), ("flood.wesl", crate::breach::FLOOD), ("taken.wesl", crate::breach::TAKEN), ("street.wesl", crate::town::STREET), ("probes.wesl", crate::mayhem::PROBES)];
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&CAR, shader_with("car.wesl", include_str!("shaders/car.wesl"), &parts));
    app.insert_resource(Seats(vec![])).add_systems(Startup, park.after(crate::town::build)).add_systems(PostUpdate, (tell, (step, thin_out).chain().before(TransformSystems::Propagate)));
}

/// The shadow each car throws on itself, facing either way along the street.
fn own_shadows() -> Image {
    let raw = zstd::decode_all(&load::bytes("bake/cars_sun.z")[..]).expect("the cars' shadows");
    let n = |k: usize| u32::from_le_bytes(raw[k * 4..k * 4 + 4].try_into().unwrap());
    let (layers, w, h) = (n(0), n(1), n(2));
    let mut im = Image::new_uninit(Extent3d { width: w, height: h, depth_or_array_layers: layers }, TextureDimension::D2, TextureFormat::Depth16Unorm, bevy::asset::RenderAssetUsages::RENDER_WORLD);
    im.data = Some(load::from_steps(&raw[16..], w as usize));
    im.texture_view_descriptor = Some(TextureViewDescriptor { dimension: Some(TextureViewDimension::D2Array), ..default() });
    im
}

/// Every parked car as cars.bin has it: which model, which piece of town it
/// is to the water, and where it stands, its paint and the light on its sides.
fn stand() -> Vec<(usize, u32, Vec<f32>)> {
    let raw = load::bytes("bake/cars.bin");
    raw[4..]
        .chunks_exact(8 + 26 * 4)
        .map(|c| {
            let n = |k: usize| u32::from_le_bytes(c[k..k + 4].try_into().unwrap());
            (n(0) as usize, n(4), c[8..].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect())
        })
        .collect()
}

/// How many cars the table has room for, and spots along the street.
const WIDE: usize = 72;

/// What the shaders are told of each car, eight rows of four numbers; in two
/// rows more which car is in each spot down either side of the street and when
/// it's hit; and in the last where and how its body gives, two rows a dent.
pub fn table(mayhem: &Mayhem) -> Image {
    // half as long and half as wide as each model is
    let sizes = floats(&load::bytes("bake/cars_size.bin"));
    let mut rows = vec![[0f32; 4]; WIDE * (10 + DENTS * 2)];
    let stood = stand();
    assert!(stood.len() == PARKED && PARKED + mayhem.cars.len() <= WIDE + mayhem.cars.iter().filter(|c| c.parked.is_some()).count());
    let line = lines(mayhem);
    for (c, &k) in mayhem.cars.iter().zip(&line) {
        let many = c.dents.iter().filter(|d| d[0] < 90.0).count();
        rows[WIDE * 6 + k][3] = many as f32;
        for (i, d) in c.dents.iter().enumerate() {
            rows[WIDE * (10 + i * 2) + k] = [d[1], d[2], d[3], d[0]];
            rows[WIDE * (11 + i * 2) + k] = [d[5], d[6], d[7], d[4]];
        }
        if c.parked.is_none() {
            rows[k] = [c.paint.x, c.paint.y, c.paint.z, c.dice];
            // pieces of the town end long before these
            for (side, more) in [90_000.0 + k as f32, c.model as f32, sizes[c.model * 2], sizes[c.model * 2 + 1]].into_iter().enumerate() {
                rows[WIDE * (2 + side) + k][3] = more;
            }
            rows[WIDE * 7 + k][3] = 1.0;
        }
    }
    for (k, (model, piece, f)) in stood.into_iter().enumerate() {
        rows[k] = [f[4], f[5], f[6], f[7]];
        rows[WIDE + k] = [f[0], f[1], f[2], f[3]];
        let more = [piece as f32, model as f32, sizes[model * 2], sizes[model * 2 + 1], rows[WIDE * 6 + k][3], 0.0];
        for (side, more) in more.into_iter().enumerate() {
            let l = &f[8 + side * 3..];
            rows[WIDE * (2 + side) + k] = [l[0], l[1], l[2], more];
        }
        let spot = ((f[0] - 905.0) / 6.4).round() as usize;
        let hit = line.iter().position(|&l| l == k).map_or(0.0, |c| mayhem.cars[c].moves);
        rows[WIDE * (8 + (f[2] > -96.0) as usize) + spot] = [k as f32 + 1.0, hit, 0.0, 0.0];
    }
    let told = rows.iter().flatten().flat_map(|f| f.to_le_bytes()).collect();
    load::raw(told, WIDE as u32, 10 + DENTS as u32 * 2, 1, TextureFormat::Rgba32Float, 1)
}

/// Which line of the table each car of the last minute has.
pub fn lines(mayhem: &Mayhem) -> Vec<usize> {
    let mut next = PARKED;
    mayhem
        .cars
        .iter()
        .map(|c| {
            c.parked.unwrap_or_else(|| {
                next += 1;
                next - 1
            })
        })
        .collect()
}

/// The models from the side, one above the other.
pub fn sides() -> Image {
    let im = load::picture("bake/cars_side.png").to_rgba8();
    let (w, h) = im.dimensions();
    load::raw(im.into_raw(), w, h, 1, TextureFormat::Rgba8Unorm, 1)
}

fn park(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut images: ResMut<Assets<Image>>,
    mut looks: ResMut<Assets<CarMaterial>>,
    maps: Res<Maps>,
    street: Res<Street>,
    env: Res<Env>,
    mayhem: Res<Mayhem>,
    mut seats: ResMut<Seats>,
    front: Res<crate::breach::Front>,
) {
    // some have no panes you see through
    let models = load::meshes("cars");
    // heads just under the roof, and on the left
    seats.0 = models.iter().step_by(PARTS).map(|m| Vec3::new(-0.10, roof(m) - 0.93, -0.36)).collect();
    let (meshes, some): (Vec<_>, Vec<_>) = models.into_iter().map(|m| (m.count_vertices() > 0, m)).map(|(some, m)| (if some { meshes.add(m) } else { default() }, some)).unzip();
    let body = CarMaterial {
        env: *env,
        cars: street.cars.clone(),
        own_shadow: images.add(own_shadows()),
        plates: images.add(crate::town::picture("bake/plates.png", bevy::image::ImageAddressMode::ClampToEdge, 8)),
        sky: maps.sky.clone(),
        street: street.picture.clone(),
        shadow: street.shadow.clone(),
        from_sun: street.from_sun,
        panes: Vec4::ZERO,
        sides: street.sides.clone(),
        street_air: street.air.clone(),
        front: front.shape.clone(),
    };
    let cars = Cars { glass: looks.add(CarMaterial { panes: Vec4::X, ..body.clone() }), body: looks.add(body), meshes };
    let lines = lines(&mayhem);
    let mut put = |k: usize, model: usize, at: Transform, moves: Option<usize>| {
        let still = || (NotShadowCaster, NotShadowReceiver, MeshTag::new(k as u32), at);
        let moves = || moves.map(|which| Moves { which, line: k, stood: at });
        let mut car = commands.spawn((Car { model, size: 2 }, Mesh3d(cars.meshes[model * PARTS + 3].clone()), MeshMaterial3d(cars.body.clone()), still()));
        if let Some(m) = moves() {
            car.insert(m);
        }
        let car = car.id();
        if !some[model * PARTS + 1] {
            return;
        }
        let mut panes = commands.spawn((Panes(car), Mesh3d(cars.meshes[model * PARTS + 1].clone()), MeshMaterial3d(cars.glass.clone()), still()));
        if let Some(m) = moves() {
            panes.insert(m);
        }
    };
    for (k, (model, _, f)) in stand().into_iter().enumerate() {
        put(k, model, Transform::from_xyz(f[0], f[1], f[2]).with_rotation(Quat::from_rotation_y(f[3])), lines.iter().position(|&l| l == k));
    }
    for (which, c) in mayhem.cars.iter().enumerate().filter(|(_, c)| c.parked.is_none()) {
        put(lines[which], c.model, mayhem.car(which, 0.0).at, Some(which));
    }
    commands.insert_resource(cars);
}

/// How high a model is.
fn roof(m: &Mesh) -> f32 {
    let Some(bevy::mesh::VertexAttributeValues::Float32x3(p)) = m.attribute(Mesh::ATTRIBUTE_POSITION) else {
        return 1.4;
    };
    p.iter().map(|p| p[1]).fold(0.0, f32::max)
}

/// Puts those being driven, and those they hit, where they are at the moment.
#[allow(clippy::type_complexity)]
fn step(env: Res<Env>, mayhem: Res<Mayhem>, left: Res<Left>, mut cars: Query<(&Moves, &mut Transform, &mut MeshTag, Option<&mut Visibility>, Has<Panes>)>) {
    let t = env.broke.x;
    let on = left.0 > 0 && mayhem.on(t);
    for (m, mut at, mut tag, seen, panes) in &mut cars {
        let c = &mayhem.cars[m.which];
        let here = on && t > if c.parked.is_some() { c.moves - 0.1 } else { c.since };
        let (to, told) = if here {
            let p = mayhem.car(m.which, t);
            let spin = (p.spin / std::f32::consts::TAU).rem_euclid(1.0) * 1023.0;
            let steer = (p.steer / 0.75 * 128.0 + 128.0).clamp(1.0, 255.0);
            (p.at, m.line as u32 | (spin as u32) << 7 | (steer as u32) << 17 | ((p.brake > 0.1) as u32) << 25)
        } else {
            (m.stood, m.line as u32)
        };
        at.set_if_neq(to);
        tag.set_if_neq(MeshTag::new(told));
        // the panes follow their car (`thin_out`)
        if let (Some(mut v), None, false) = (seen, c.parked, panes) {
            v.set_if_neq(if here { Visibility::Inherited } else { Visibility::Hidden });
        }
    }
}

fn tell(env: Res<Env>, cars: Res<Cars>, mut looks: ResMut<Assets<CarMaterial>>) {
    for m in [&cars.body, &cars.glass] {
        if let Some(mut m) = looks.get_mut(m) {
            m.env = *env;
        }
    }
}

/// Cars further off are simpler, and their windows only dark.
fn thin_out(
    cars: Res<Cars>,
    cam: Query<(&Transform, &Projection), With<Camera3d>>,
    mut parked: Query<(&Transform, &mut Car, &mut Mesh3d, &Visibility), (Without<Camera3d>, Without<Panes>)>,
    mut panes: Query<(&Panes, &mut Visibility)>,
) {
    let Ok((cam, lens)) = cam.single() else {
        return;
    };
    // a long lens brings them closer
    let zoom = if let Projection::Perspective(p) = lens { (p.fov * 0.5).tan() / 0.5 } else { 1.0 };
    let far = |t: &Transform| t.translation.distance(cam.translation) * zoom;
    for (at, mut car, mut mesh, _) in &mut parked {
        let d = far(at);
        let size = FAR.iter().enumerate().filter(|(i, f)| d > **f * if car.size > *i { 0.94 } else { 1.0 }).count();
        if size != car.size {
            car.size = size;
            mesh.0 = cars.meshes[car.model * PARTS + [0, 2, 3][size]].clone();
        }
    }
    for (of, mut seen) in &mut panes {
        let near = parked.get(of.0).is_ok_and(|(_, car, _, v)| car.size == 0 && *v != Visibility::Hidden);
        seen.set_if_neq(if near { Visibility::Inherited } else { Visibility::Hidden });
    }
}
