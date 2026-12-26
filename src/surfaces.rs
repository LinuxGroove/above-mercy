//! The dam's face and the water either side of it.

use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::NoFrustumCulling;
use bevy::image::ImageAddressMode;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshVertexBufferLayoutRef, PrimitiveTopology};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::{AsBindGroup, Extent3d, Origin3d, RenderPipelineDescriptor, SpecializedMeshPipelineError, TexelCopyBufferLayout, TexelCopyTextureInfo, TextureAspect, TextureFormat};
use bevy::render::renderer::RenderQueue;
use bevy::render::texture::GpuImage;
use bevy::render::{Render, RenderApp, RenderSystems};
use bevy::shader::ShaderRef;
use std::sync::{Arc, Mutex};

use crate::cracks::{self, Wall, face};
use crate::load;
use crate::look::{Env, Maps, shader};

const DAM: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a04");
const LAKE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a05");

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct DamMaterial {
    #[uniform(0)]
    pub env: Env,
    #[texture(1)]
    #[sampler(2)]
    color: Handle<Image>,
    #[texture(3)]
    shape: Handle<Image>,
    #[texture(4)]
    sun: Handle<Image>,
    #[texture(5)]
    light: Handle<Image>,
    #[texture(6)]
    #[sampler(7)]
    sky: Handle<Image>,
    #[texture(8, dimension = "2d_array")]
    #[sampler(9)]
    scan_color: Handle<Image>,
    #[texture(10, dimension = "2d_array")]
    scan_shape: Handle<Image>,
    #[texture(11)]
    harm: Handle<Image>,
    #[texture(12)]
    soaked: Handle<Image>,
    #[texture(13)]
    going: Handle<Image>,
    #[texture(14, dimension = "2d_array")]
    #[sampler(15)]
    panel_color: Handle<Image>,
    #[texture(16, dimension = "2d_array")]
    panel_shape: Handle<Image>,
}

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct LakeMaterial {
    #[uniform(0)]
    pub env: Env,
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
}

fn bare(d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef) -> Result<(), SpecializedMeshPipelineError> {
    d.primitive.cull_mode = None;
    if !d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
        d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0)])?];
    }
    Ok(())
}

impl Material for DamMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        DAM.into()
    }
    fn fragment_shader() -> ShaderRef {
        DAM.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        bare(d, layout)
    }
}

impl Material for LakeMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        LAKE.into()
    }
    fn fragment_shader() -> ShaderRef {
        LAKE.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        bare(d, layout)
    }
}

/// One change to a picture on the graphics card.
struct Change {
    image: AssetId<Image>,
    patch: cracks::Patch,
    texel: u32,
}

/// Changes on their way to the graphics card.
#[derive(Resource, Clone, Default, ExtractResource)]
#[extract_app(RenderApp)]
struct Changes(Arc<Mutex<Vec<Change>>>);

#[derive(Resource)]
struct Face {
    dam: Handle<DamMaterial>,
    lake: Handle<LakeMaterial>,
    harm: Handle<Image>,
    soaked: Handle<Image>,
}

pub fn plugin(app: &mut App) {
    app.add_plugins((MaterialPlugin::<DamMaterial>::default(), MaterialPlugin::<LakeMaterial>::default(), ExtractResourcePlugin::<Changes>::default())).init_resource::<Changes>();
    {
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        let _ = shaders.insert(&DAM, shader("dam.wesl", include_str!("shaders/dam.wesl")));
        let _ = shaders.insert(&LAKE, shader("lake.wesl", include_str!("shaders/lake.wesl")));
    }
    app.add_systems(Startup, build).add_systems(PostUpdate, (tell, send));
    if let Some(render) = app.get_sub_app_mut(RenderApp) {
        render.add_systems(Render, write.in_set(RenderSystems::PrepareResources));
    }
}

pub fn photo(name: &str) -> Image {
    let im = load::picture(name).to_rgba8();
    let (w, h) = im.dimensions();
    let (data, n) = load::mips(im.into_raw(), w as usize, h as usize, false);
    let mut out = load::raw(data, w, h, 1, TextureFormat::Rgba8Unorm, n);
    out.sampler = load::sampler(ImageAddressMode::ClampToEdge, ImageAddressMode::ClampToEdge, 16);
    out
}

fn grid(at: impl Fn(usize, usize) -> Vec3, w: usize, h: usize) -> Mesh {
    let mut p = Vec::with_capacity((w + 1) * (h + 1));
    let mut i: Vec<u32> = Vec::with_capacity(w * h * 6);
    for y in 0..=h {
        for x in 0..=w {
            p.push(at(x, y).to_array());
            if x < w && y < h {
                let a = (y * (w + 1) + x) as u32;
                let b = a + w as u32 + 1;
                i.extend([a, b, a + 1, a + 1, b, b + 1]);
            }
        }
    }
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD).with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, p).with_inserted_indices(Indices::U32(i))
}

#[allow(clippy::too_many_arguments)]
fn build(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut images: ResMut<Assets<Image>>,
    mut dams: ResMut<Assets<DamMaterial>>,
    mut lakes: ResMut<Assets<LakeMaterial>>,
    maps: Res<Maps>,
    env: Res<Env>,
    wall: Res<Wall>,
    size: Res<crate::look::ScanSize>,
) {
    let (w, h) = cracks::MAP;
    let harm = images.add(load::raw(bytemuck::cast_slice(&wall.map).to_vec(), w as u32, h as u32, 1, TextureFormat::Rgba8Unorm, 1));
    let (w, h) = cracks::WET;
    let soaked = images.add(load::raw(wall.wet.clone(), w as u32, h as u32, 1, TextureFormat::R8Unorm, 1));
    let (panel_color, panel_shape) = load::panels(size.0);
    let dam = dams.add(DamMaterial {
        env: *env,
        color: maps.wall.clone(),
        shape: images.add(photo("bake/dam_shape.jpg")),
        sun: images.add(load::raw(load::bytes("bake/dam_sun.r8"), 4096, 2048, 1, TextureFormat::R8Unorm, 1)),
        light: maps.wall_light.clone(),
        sky: maps.sky.clone(),
        scan_color: maps.scan_color.clone(),
        scan_shape: maps.scan_shape.clone(),
        harm: harm.clone(),
        soaked: soaked.clone(),
        going: maps.going.clone(),
        panel_color: images.add(panel_color),
        panel_shape: images.add(panel_shape),
    });
    let lake = lakes.add(LakeMaterial { env: *env, sky: maps.sky.clone(), above: maps.above.clone(), sun: maps.air_sun.clone(), light: maps.air_light.clone() });
    let still = (NoFrustumCulling, NotShadowCaster, NotShadowReceiver);
    let wall_mesh = grid(|x, y| face(Vec2::new((x as f32 / 384.0 * 2.0 - 1.0) * cracks::HALF, cracks::TOP - 224.0 * y as f32 / 128.0)).0, 384, 128);
    commands.spawn((Mesh3d(meshes.add(wall_mesh)), MeshMaterial3d(dam.clone()), Transform::IDENTITY, still.clone()));
    // the lake, a fan out from the dam's back
    // close behind it fine enough to pour through a gap
    let mut far: Vec<f32> = (0..=70).map(|i| 259.0 + 90.0 * (i as f32 / 70.0).powf(1.3)).collect();
    far.extend([360.0, 380.0, 410.0, 450.0, 500.0, 600.0, 800.0, 1500.0, 3500.0, 9000.0, 20000.0, 55000.0]);
    let lake_mesh = grid(
        |x, y| {
            let a = (x as f32 / 480.0 * 2.0 - 1.0) * 88f32.to_radians();
            Vec3::new(260.0 - far[y] * a.cos(), 200.0, -far[y] * a.sin())
        },
        480,
        far.len() - 1,
    );
    commands.spawn((Mesh3d(meshes.add(lake_mesh)), MeshMaterial3d(lake.clone()), Transform::IDENTITY, still.clone()));
    let river = grid(|x, y| Vec3::new(90.0 + 2400.0 * (x as f32 / 48.0).powi(2), -7.5, -400.0 + 800.0 * y as f32 / 16.0), 48, 16);
    commands.spawn((Mesh3d(meshes.add(river)), MeshMaterial3d(lake.clone()), Transform::IDENTITY, still));
    commands.insert_resource(Face { dam, lake, harm, soaked });
}

fn tell(env: Res<Env>, face: Res<Face>, mut dams: ResMut<Assets<DamMaterial>>, mut lakes: ResMut<Assets<LakeMaterial>>) {
    if let Some(mut m) = dams.get_mut(&face.dam) {
        m.env = *env;
    }
    if let Some(mut m) = lakes.get_mut(&face.lake) {
        m.env = *env;
    }
}

/// Sends what changed on the wall.
fn send(mut wall: ResMut<Wall>, face: Res<Face>, changes: Res<Changes>) {
    wall.draw(6);
    let mut out = changes.0.lock().unwrap();
    out.extend(wall.patches.drain(..).map(|patch| Change { image: face.harm.id(), patch, texel: 4 }));
    if std::mem::take(&mut wall.wet_new) {
        let (w, h) = cracks::WET;
        out.push(Change { image: face.soaked.id(), patch: cracks::Patch { x: 0, y: 0, w: w as u32, h: h as u32, data: wall.wet.clone() }, texel: 1 });
    }
}

fn write(changes: Option<Res<Changes>>, images: Res<RenderAssets<GpuImage>>, queue: Res<RenderQueue>) {
    let Some(changes) = changes else { return };
    let mut all = changes.0.lock().unwrap();
    all.retain(|c| {
        let Some(im) = images.get(c.image) else { return true };
        let p = &c.patch;
        queue.write_texture(
            TexelCopyTextureInfo { texture: &im.texture, mip_level: 0, origin: Origin3d { x: p.x, y: p.y, z: 0 }, aspect: TextureAspect::All },
            &p.data,
            TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(p.w * c.texel), rows_per_image: Some(p.h) },
            Extent3d { width: p.w, height: p.h, depth_or_array_layers: 1 },
        );
        false
    });
}
