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
use crate::town::{FromSun, Street, floats};

const CAR: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a51");

/// A car comes as four meshes: all of it, its glass, all of it with the
/// windows only dark, and hardly any of it.
const PARTS: usize = 4;
/// How far off the simpler ones take over.
const FAR: [f32; 2] = [38.0, 120.0];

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

/// One of the parked cars, and which of its sizes is out.
#[derive(Component)]
struct Car {
    model: usize,
    size: usize,
}

/// A car's windows, up close.
#[derive(Component)]
struct Panes(Entity);

#[derive(Resource)]
struct Cars {
    body: Handle<CarMaterial>,
    glass: Handle<CarMaterial>,
    meshes: Vec<Handle<Mesh>>,
}

pub fn plugin(app: &mut App) {
    app.add_plugins(MaterialPlugin::<CarMaterial>::default());
    let parts = [("sunmap.wesl", include_str!("shaders/sunmap.wesl")), ("flood.wesl", crate::breach::FLOOD), ("street.wesl", crate::town::STREET)];
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&CAR, shader_with("car.wesl", include_str!("shaders/car.wesl"), &parts));
    app.add_systems(PostStartup, park).add_systems(PostUpdate, (tell, thin_out));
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

/// What the shaders are told of each car, eight rows of four numbers, and in
/// two rows more which car is in each spot down either side of the street.
pub fn table() -> Image {
    const WIDE: usize = 72;
    // half as long and half as wide as each model is
    let sizes = floats(&load::bytes("bake/cars_size.bin"));
    let mut rows = vec![[0f32; 4]; WIDE * 10];
    for (k, (model, piece, f)) in stand().into_iter().enumerate() {
        rows[k] = [f[4], f[5], f[6], f[7]];
        rows[WIDE + k] = [f[0], f[1], f[2], f[3]];
        let more = [piece as f32, model as f32, sizes[model * 2], sizes[model * 2 + 1], 0.0, 0.0];
        for (side, more) in more.into_iter().enumerate() {
            let l = &f[8 + side * 3..];
            rows[WIDE * (2 + side) + k] = [l[0], l[1], l[2], more];
        }
        let spot = ((f[0] - 905.0) / 6.4).round() as usize;
        rows[WIDE * (8 + (f[2] > -96.0) as usize) + spot][0] = k as f32 + 1.0;
    }
    let told = rows.iter().flatten().flat_map(|f| f.to_le_bytes()).collect();
    load::raw(told, WIDE as u32, 10, 1, TextureFormat::Rgba32Float, 1)
}

/// The models from the side, one above the other.
pub fn sides() -> Image {
    let im = load::picture("bake/cars_side.png").to_rgba8();
    let (w, h) = im.dimensions();
    load::raw(im.into_raw(), w, h, 1, TextureFormat::Rgba8Unorm, 1)
}

fn park(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut images: ResMut<Assets<Image>>, mut looks: ResMut<Assets<CarMaterial>>, maps: Res<Maps>, street: Res<Street>, env: Res<Env>) {
    // some have no panes you see through
    let (meshes, some): (Vec<_>, Vec<_>) = load::meshes("cars").into_iter().map(|m| (m.count_vertices() > 0, m)).map(|(some, m)| (if some { meshes.add(m) } else { default() }, some)).unzip();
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
    };
    let cars = Cars { glass: looks.add(CarMaterial { panes: Vec4::X, ..body.clone() }), body: looks.add(body), meshes };
    for (k, (model, _, f)) in stand().into_iter().enumerate() {
        let at = Transform::from_xyz(f[0], f[1], f[2]).with_rotation(Quat::from_rotation_y(f[3]));
        let still = || (NotShadowCaster, NotShadowReceiver, MeshTag::new(k as u32), at);
        let car = commands.spawn((Car { model, size: 2 }, Mesh3d(cars.meshes[model * PARTS + 3].clone()), MeshMaterial3d(cars.body.clone()), still())).id();
        if !some[model * PARTS + 1] {
            continue;
        }
        commands.spawn((Panes(car), Mesh3d(cars.meshes[model * PARTS + 1].clone()), MeshMaterial3d(cars.glass.clone()), still()));
    }
    commands.insert_resource(cars);
}

fn tell(env: Res<Env>, cars: Res<Cars>, mut looks: ResMut<Assets<CarMaterial>>) {
    for m in [&cars.body, &cars.glass] {
        if let Some(mut m) = looks.get_mut(m) {
            m.env = *env;
        }
    }
}

/// Cars further off are simpler, and their windows only dark.
fn thin_out(cars: Res<Cars>, cam: Query<(&Transform, &Projection), With<Camera3d>>, mut parked: Query<(&Transform, &mut Car, &mut Mesh3d), Without<Camera3d>>, mut panes: Query<(&Panes, &mut Visibility)>) {
    let Ok((cam, lens)) = cam.single() else { return };
    // a long lens brings them closer
    let zoom = if let Projection::Perspective(p) = lens { (p.fov * 0.5).tan() / 0.5 } else { 1.0 };
    let far = |t: &Transform| t.translation.distance(cam.translation) * zoom;
    for (at, mut car, mut mesh) in &mut parked {
        let d = far(at);
        let size = FAR.iter().enumerate().filter(|(i, f)| d > **f * if car.size > *i { 0.94 } else { 1.0 }).count();
        if size != car.size {
            car.size = size;
            mesh.0 = cars.meshes[car.model * PARTS + [0, 2, 3][size]].clone();
        }
    }
    for (of, mut seen) in &mut panes {
        let near = parked.get(of.0).is_ok_and(|(_, car, _)| car.size == 0);
        seen.set_if_neq(if near { Visibility::Inherited } else { Visibility::Hidden });
    }
}
