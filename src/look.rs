//! How surfaces look: the shaders, what they're told, and the canyon itself.

use bevy::camera::visibility::NoFrustumCulling;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::image::ImageAddressMode;
use bevy::mesh::MeshVertexBufferLayoutRef;
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, RenderPipelineDescriptor, ShaderType, SpecializedMeshPipelineError, TextureFormat};
use bevy::shader::ShaderRef;

use crate::load;

/// The sun's way in, as the bake has it: 62 degrees round, 31 up.
pub fn sun() -> Vec3 {
    let (az, el) = (62f32.to_radians(), 31f32.to_radians());
    // the bake's z is up; the game's y is
    Vec3::new(el.cos() * az.cos(), el.sin(), -el.cos() * az.sin())
}

/// The sun's strength and colour through this much air.
pub fn sun_color() -> Vec3 {
    let t = (-0.22 / sun().y * 0.55).exp();
    22.0 * Vec3::new(1.0, 0.84 * t.powf(0.35), 0.62 * t.powf(0.8) + 0.08)
}

/// What every shader is told (`Env` in common.wesl).
#[derive(Clone, Copy, ShaderType, Debug, Resource)]
pub struct Env {
    pub sun: Vec4,
    pub sun_color: Vec4,
    pub pilot: Vec4,
    pub grid: Vec4,
    pub cells: Vec4,
    pub flame: Vec4,
    pub broke: Vec4,
}

impl Default for Env {
    fn default() -> Self {
        Env {
            sun: sun().extend(0.0),
            sun_color: sun_color().extend(1.0),
            pilot: Vec4::ZERO,
            grid: Vec4::new(-120.0, -16.0, -384.0, 4.0),
            cells: Vec4::new(424.0, 112.0, 192.0, 0.05),
            flame: Vec4::ZERO,
            broke: Vec4::new(-1.0, 1.0, 0.0, 0.0),
        }
    }
}

/// The pictures of light everything shares.
#[derive(Resource, Clone)]
pub struct Maps {
    pub sky: Handle<Image>,
    pub air_sun: Handle<Image>,
    pub air_light: Handle<Image>,
    pub above: Handle<Image>,
    pub scan_color: Handle<Image>,
    pub scan_shape: Handle<Image>,
    /// The dam's concrete close up, and broken open.
    pub panel_color: Handle<Image>,
    pub panel_shape: Handle<Image>,
    pub grade: Handle<Image>,
    /// The wall's face, which its blocks take with them.
    pub wall: Handle<Image>,
    pub wall_light: Handle<Image>,
    /// When each bit of the wall goes, once it does.
    pub going: Handle<Image>,
}

/// Photo scans laid on from three sides.
pub const SCAN: &str = include_str!("shaders/scan.wesl");
const COMMON: &str = include_str!("shaders/common.wesl");

/// A shader with the shared part put in after its imports. Reads the source
/// again from disk when ABOVE_MERCY_SHADERS names the folder, for quick turns.
pub fn shader(name: &str, own: &'static str) -> Shader {
    shader_with(name, own, &[])
}

/// The same, with more parts some shaders share.
pub fn shader_with(name: &str, own: &'static str, parts: &[(&str, &'static str)]) -> Shader {
    let dir = std::env::var_os("ABOVE_MERCY_SHADERS").map(std::path::PathBuf::from);
    let read = |n: &str, built: &'static str| dir.as_ref().and_then(|d| std::fs::read_to_string(d.join(n)).ok()).unwrap_or_else(|| built.into());
    let (common, own) = (read("common.wesl", COMMON), read(name, own));
    let (imports, rest): (Vec<&str>, Vec<&str>) = own.lines().partition(|l| l.starts_with("import "));
    let parts: Vec<String> = parts.iter().map(|(n, built)| read(n, built)).collect();
    Shader::from_wesl(format!("{}\n{common}\n{}\n{}", imports.join("\n"), parts.join("\n"), rest.join("\n")), name.to_string())
}

pub const ROCK: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a01");

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct RockMaterial {
    #[uniform(0)]
    pub env: Env,
    #[texture(1, dimension = "2d_array")]
    #[sampler(2)]
    pub scan_color: Handle<Image>,
    #[texture(3, dimension = "2d_array")]
    pub scan_shape: Handle<Image>,
    #[texture(4)]
    #[sampler(5)]
    pub sky: Handle<Image>,
    #[texture(6)]
    pub going: Handle<Image>,
}

impl Material for RockMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        ROCK.into()
    }
    fn fragment_shader() -> ShaderRef {
        ROCK.into()
    }
    fn enable_shadows() -> bool {
        false
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        if d.label.as_ref().is_some_and(|l| l.contains("prepass")) {
            return Ok(());
        }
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
}

/// Marks the one rock material, so its numbers can be kept up to date.
#[derive(Resource)]
pub struct Looks {
    pub rock: Handle<RockMaterial>,
}

pub fn plugin(app: &mut App) {
    app.init_resource::<Env>().add_plugins(MaterialPlugin::<RockMaterial>::default());
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&ROCK, shader_with("rock.wesl", include_str!("shaders/rock.wesl"), &[("scan.wesl", SCAN)]));
    app.add_systems(PreStartup, maps).add_systems(Startup, canyon).add_systems(PostUpdate, tell);
}

/// How big the scans are kept: whole on a real graphics card.
#[derive(Resource)]
pub struct ScanSize(pub u32);

fn maps(mut commands: Commands, mut images: ResMut<Assets<Image>>, size: Res<ScanSize>) {
    let mut sky = load::raw(load::bytes("bake/sky.rgb9e5"), 6144, 1536, 1, TextureFormat::Rgb9e5Ufloat, 9);
    sky.sampler = load::sampler(ImageAddressMode::Repeat, ImageAddressMode::ClampToEdge, 1);
    let (c, s) = load::scans(size.0);
    let (panel_color, panel_shape) = load::panels(size.0);
    commands.insert_resource(Maps {
        sky: images.add(sky),
        air_sun: images.add(load::raw(load::bytes("bake/air_sun.r8"), 424, 112, 192, TextureFormat::R8Unorm, 1)),
        air_light: images.add(load::raw(load::bytes("bake/air_light.rgba16f"), 106, 28, 48, TextureFormat::Rgba16Float, 1)),
        above: images.add(load::raw(load::bytes("bake/above.rgba16f"), 1024, 1024, 1, TextureFormat::Rgba16Float, 1)),
        scan_color: images.add(c),
        scan_shape: images.add(s),
        panel_color: images.add(panel_color),
        panel_shape: images.add(panel_shape),
        grade: images.add(load::raw(load::bytes("bake/grade.lut"), 48, 48, 48, TextureFormat::Rgba16Float, 1)),
        wall: images.add(crate::surfaces::photo("bake/dam_col.jpg")),
        wall_light: images.add(load::raw(load::bytes("bake/dam_light.rgba"), 512, 256, 1, TextureFormat::Rgba8Unorm, 1)),
        going: images.add(crate::breach::going()),
    });
}

fn canyon(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut rock: ResMut<Assets<RockMaterial>>, maps: Res<Maps>, env: Res<Env>) {
    let mat = rock.add(RockMaterial { env: *env, scan_color: maps.scan_color.clone(), scan_shape: maps.scan_shape.clone(), sky: maps.sky.clone(), going: maps.going.clone() });
    for name in ["near", "mid", "far", "built", "valley"] {
        for mesh in load::meshes(name) {
            // the valley floor under the town has its own shape
            if name == "far" && under_town(&mesh) {
                continue;
            }
            let mut e = commands.spawn((Mesh3d(meshes.add(mesh)), MeshMaterial3d(mat.clone()), Transform::IDENTITY, NotShadowCaster, NotShadowReceiver));
            if name == "built" {
                e.insert(NoFrustumCulling);
            }
        }
    }
    commands.insert_resource(Looks { rock: mat });
}

/// Whether a stretch of the canyon is one `town_light.py` made again.
fn under_town(mesh: &Mesh) -> bool {
    let Some(bevy::mesh::VertexAttributeValues::Float32x3(p)) = mesh.attribute(Mesh::ATTRIBUTE_POSITION) else { return false };
    let mid = |k: usize| {
        let (lo, hi) = p.iter().fold((f32::MAX, f32::MIN), |(lo, hi), q| (lo.min(q[k]), hi.max(q[k])));
        (lo + hi) / 2.0
    };
    (768.0..1536.0).contains(&mid(0)) && (-384.0..384.0).contains(&mid(2))
}

/// Keeps the shaders' numbers up to date.
fn tell(time: Res<Time>, mut env: ResMut<Env>, looks: Option<Res<Looks>>, mut rock: ResMut<Assets<RockMaterial>>) {
    env.sun.w = (time.elapsed_secs_f64() % 3600.0) as f32;
    let Some(looks) = looks else { return };
    if let Some(mut m) = rock.get_mut(&looks.rock) {
        m.env = *env;
    }
}
