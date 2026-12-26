//! The passes that aren't surfaces: the canyon's air worked out in a grid
//! each frame and laid over the picture, and the grade at the end.

use bevy::core_pipeline::tonemapping::tonemapping;
use bevy::core_pipeline::{Core3d, Core3dSystems, FullscreenShader};
use bevy::prelude::*;
use bevy::render::diagnostic::RecordDiagnostics;
use bevy::render::extract_component::{ComponentUniforms, DynamicUniformIndex, ExtractComponent, ExtractComponentPlugin, UniformComponentPlugin};
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::{sampler, texture_2d, texture_3d, texture_depth_2d, texture_storage_3d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::texture::GpuImage;
use bevy::render::view::{ExtractedView, ViewDepthStencilTexture, ViewTarget};
use bevy::render::{Render, RenderApp, RenderStartup, RenderSystems};
use std::borrow::Cow;

use crate::look::{Env, Maps, shader_with};

/// The air's grid: across, up and away.
pub const GRID: UVec3 = UVec3::new(160, 90, 96);

const AIR: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a02");
const GRADE: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a03");

/// The air as the camera sees it.
#[derive(Component, ExtractComponent, Clone, Copy, ShaderType, Default)]
#[extract_app(RenderApp)]
pub struct Air {
    pub clip_to_dir: Mat4,
    pub eye: Vec4,
    /// How thick the haze is, how fast it thins with height, how strong the mist is.
    pub haze: Vec4,
    /// The grid's far end, the near plane, the frame.
    pub far: Vec4,
    pub to_clip: Mat4,
    /// The frame's size, how long the shutter is open, and how big a pixel is
    /// a metre away.
    pub frame: Vec4,
}

/// The film: exposure, colour, vignette and grain.
#[derive(Component, ExtractComponent, Clone, Copy, ShaderType)]
#[extract_app(RenderApp)]
pub struct Grade {
    pub gain: Vec4,
    pub look: Vec4,
}

impl Grade {
    /// As the first mockup was graded.
    pub fn film(exposure: f32) -> Grade {
        let g = Vec3::new(1.06, 1.0, 0.93) * exposure.exp2();
        Grade { gain: g.extend(0.012), look: Vec4::new(0.22, 0.0, 16.0 / 9.0, 0.0) }
    }
}

/// The pictures these passes read and write.
#[derive(Resource, ExtractResource, Clone)]
#[extract_app(RenderApp)]
pub struct AirMaps {
    pub fog: Handle<Image>,
    pub mist: Handle<Image>,
    pub sky: Handle<Image>,
    pub sun: Handle<Image>,
    pub light: Handle<Image>,
    pub grade: Handle<Image>,
}

#[derive(Resource, Clone, Copy, ShaderType, ExtractResource)]
#[extract_app(RenderApp)]
pub struct EnvCopy {
    pub env: Env,
}

pub fn storage(size: UVec3, format: TextureFormat) -> Image {
    let mut im = Image::new_uninit(
        Extent3d { width: size.x, height: size.y, depth_or_array_layers: size.z },
        TextureDimension::D3,
        format,
        bevy::asset::RenderAssetUsages::RENDER_WORLD,
    );
    im.texture_descriptor.usage = TextureUsages::STORAGE_BINDING | TextureUsages::TEXTURE_BINDING | TextureUsages::COPY_DST;
    im.sampler = crate::load::sampler(bevy::image::ImageAddressMode::ClampToEdge, bevy::image::ImageAddressMode::ClampToEdge, 1);
    im
}

pub fn plugin(app: &mut App) {
    {
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        let _ = shaders.insert(&AIR, shader_with("air.wesl", include_str!("shaders/air.wesl"), &[("flood.wesl", crate::breach::FLOOD)]));
        let _ = shaders.insert(&GRADE, Shader::from_wesl(include_str!("shaders/grade.wesl"), "grade.wesl"));
    }
    app.insert_resource(EnvCopy { env: Env::default() })
        .add_plugins((
            ExtractComponentPlugin::<Air>::default(),
            UniformComponentPlugin::<Air>::default(),
            ExtractComponentPlugin::<Grade>::default(),
            UniformComponentPlugin::<Grade>::default(),
            ExtractResourcePlugin::<AirMaps>::default(),
            ExtractResourcePlugin::<EnvCopy>::default(),
        ))
        .add_systems(Startup, setup)
        .add_systems(PostUpdate, follow.after(bevy::transform::TransformSystems::Propagate));
    let Some(render) = app.get_sub_app_mut(RenderApp) else { return };
    render
        .add_systems(RenderStartup, init)
        .add_systems(Render, (pipelines.in_set(RenderSystems::Prepare), bind.in_set(RenderSystems::PrepareBindGroups)))
        .add_systems(Core3d, (march.before(Core3dSystems::MainPass), apply.in_set(Core3dSystems::MainPass).after(bevy::core_pipeline::core_3d::main_opaque_pass_3d).before(bevy::core_pipeline::core_3d::main_transparent_pass_3d)))
        .add_systems(Core3d, grade.in_set(Core3dSystems::PostProcess).after(tonemapping));
}

fn setup(mut commands: Commands, mut images: ResMut<Assets<Image>>, maps: Res<Maps>) {
    commands.insert_resource(AirMaps {
        fog: images.add(storage(GRID, TextureFormat::Rgba16Float)),
        mist: images.add(crate::water::mist()),
        sky: maps.sky.clone(),
        sun: maps.air_sun.clone(),
        light: maps.air_light.clone(),
        grade: maps.grade.clone(),
    });
}

pub fn follow(env: Res<Env>, mut copy: ResMut<EnvCopy>, mut cams: Query<(&GlobalTransform, &Projection, &Camera, &mut Air, &mut Grade, &bevy::render::camera::TemporalJitter)>, mut frame: Local<u32>) {
    copy.env = *env;
    *frame = frame.wrapping_add(1);
    for (t, p, cam, mut air, mut grade, jitter) in &mut cams {
        let Projection::Perspective(p) = p else { continue };
        let h = (p.fov * 0.5).tan();
        air.clip_to_dir = Mat4::from_cols((t.right() * h * p.aspect_ratio).extend(0.0), (t.up() * h).extend(0.0), t.forward().extend(0.0), Vec4::ZERO);
        air.eye = t.translation().extend(1.0);
        air.far = Vec4::new(9000.0, p.near, (*frame % 64) as f32, 0.0);
        let size = cam.physical_target_size().unwrap_or(UVec2::new(1920, 1080)).as_vec2();
        let mut clip = cam.clip_from_view();
        jitter.jitter_projection(&mut clip, size);
        air.to_clip = clip * t.to_matrix().inverse();
        // a slow shutter is what makes falling water read as water
        air.frame = Vec4::new(size.x, size.y, 1.0 / 26.0, 2.0 * h / size.y);
        grade.look.y = env.sun.w;
        grade.look.z = p.aspect_ratio;
        // the camera's opened up in town, down in the canyon's shade
        // (and not so far with all that bright mist about)
        let most = 1.0 - 0.35 * ((env.broke.x - 28.0) / 5.0).clamp(0.0, 1.0);
        grade.look.w = most * ((t.translation().x - 560.0) / 340.0).clamp(0.0, 1.0);
    }
}

#[derive(Resource)]
pub struct Pipes {
    march_layout: BindGroupLayoutDescriptor,
    apply_layout: BindGroupLayoutDescriptor,
    grade_layout: BindGroupLayoutDescriptor,
    march: CachedComputePipelineId,
    apply: Option<(TextureFormat, CachedRenderPipelineId)>,
    grade: Option<(TextureFormat, CachedRenderPipelineId)>,
    smp: Sampler,
}

fn init(mut commands: Commands, cache: Res<PipelineCache>, device: Res<RenderDevice>) {
    let f = TextureSampleType::Float { filterable: true };
    let march_layout = BindGroupLayoutDescriptor::new(
        "air_march",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::COMPUTE,
            (
                uniform_buffer::<Env>(false),
                uniform_buffer::<Air>(true),
                texture_3d(f),
                sampler(SamplerBindingType::Filtering),
                texture_3d(f),
                texture_3d(f),
                texture_storage_3d(TextureFormat::Rgba16Float, StorageTextureAccess::WriteOnly),
            ),
        ),
    );
    let apply_layout = BindGroupLayoutDescriptor::new(
        "air_apply",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::FRAGMENT,
            (
                uniform_buffer::<Env>(false),
                uniform_buffer::<Air>(true),
                texture_3d(f),
                sampler(SamplerBindingType::Filtering),
                texture_3d(f),
                texture_3d(f),
                texture_3d(f),
                texture_depth_2d(),
                texture_2d(f),
                sampler(SamplerBindingType::Filtering),
            ),
        ),
    );
    let grade_layout = BindGroupLayoutDescriptor::new(
        "grade",
        &BindGroupLayoutEntries::sequential(ShaderStages::FRAGMENT, (texture_2d(f), sampler(SamplerBindingType::Filtering), uniform_buffer::<Grade>(true), texture_3d(f))),
    );
    let march = cache.queue_compute_pipeline(ComputePipelineDescriptor {
        label: Some("air_march".into()),
        layout: vec![march_layout.clone()],
        shader: AIR,
        shader_defs: vec!["MARCH".into()],
        entry_point: Some(Cow::from("march")),
        ..default()
    });
    let smp = device.create_sampler(&SamplerDescriptor { mag_filter: FilterMode::Linear, min_filter: FilterMode::Linear, ..default() });
    commands.insert_resource(Pipes { march_layout, apply_layout, grade_layout, march, apply: None, grade: None, smp });
}

fn pipelines(mut pipes: ResMut<Pipes>, cache: Res<PipelineCache>, full: Res<FullscreenShader>, views: Query<&ExtractedView, With<Air>>) {
    for v in &views {
        let format = v.target_format;
        if pipes.apply.is_none_or(|a| a.0 != format) {
            let make = |label: &'static str, layout: &BindGroupLayoutDescriptor, shader: Handle<Shader>, defs: Vec<_>, blend| {
                cache.queue_render_pipeline(RenderPipelineDescriptor {
                    label: Some(label.into()),
                    layout: vec![layout.clone()],
                    vertex: full.to_vertex_state(),
                    fragment: Some(FragmentState { shader, shader_defs: defs, targets: vec![Some(ColorTargetState { format, blend, write_mask: ColorWrites::ALL })], ..default() }),
                    ..default()
                })
            };
            let over = BlendState {
                color: BlendComponent { src_factor: BlendFactor::One, dst_factor: BlendFactor::SrcAlpha, operation: BlendOperation::Add },
                // how much what's there moves by itself, which `smooth` asks
                alpha: BlendComponent { src_factor: BlendFactor::Zero, dst_factor: BlendFactor::One, operation: BlendOperation::Add },
            };
            let a = make("air_apply", &pipes.apply_layout, AIR, vec!["APPLY".into()], Some(over));
            let g = make("grade", &pipes.grade_layout, GRADE, vec![], None);
            pipes.apply = Some((format, a));
            pipes.grade = Some((format, g));
        }
    }
}

#[derive(Component)]
pub struct AirBinds {
    march: BindGroup,
    apply: BindGroup,
}

#[allow(clippy::too_many_arguments)]
fn bind(
    mut commands: Commands,
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    images: Res<RenderAssets<GpuImage>>,
    maps: Option<Res<AirMaps>>,
    env: Option<Res<EnvCopy>>,
    air: Res<ComponentUniforms<Air>>,
    views: Query<(Entity, &ViewDepthStencilTexture), With<Air>>,
) {
    let (Some(maps), Some(env), Some(air)) = (maps, env, air.uniforms().binding()) else { return };
    let get = |h: &Handle<Image>| images.get(h);
    let (Some(fog), Some(mist), Some(sky), Some(sun), Some(light)) = (get(&maps.fog), get(&maps.mist), get(&maps.sky), get(&maps.sun), get(&maps.light)) else { return };
    let mut e = UniformBuffer::from(env.env);
    e.write_buffer(&device, &queue);
    for (entity, depth) in &views {
        let Some(depth) = depth.attachment.depth_stencil_views().depth_only_view() else { continue };
        let march = device.create_bind_group(
            "air_march",
            &cache.get_bind_group_layout(&pipes.march_layout),
            &BindGroupEntries::sequential((&e, air.clone(), &sun.texture_view, &pipes.smp, &light.texture_view, &mist.texture_view, &fog.texture_view)),
        );
        let apply = device.create_bind_group(
            "air_apply",
            &cache.get_bind_group_layout(&pipes.apply_layout),
            &BindGroupEntries::sequential((
                &e,
                air.clone(),
                &sun.texture_view,
                &pipes.smp,
                &light.texture_view,
                &mist.texture_view,
                &fog.texture_view,
                depth,
                &sky.texture_view,
                &sky.sampler,
            )),
        );
        commands.entity(entity).insert(AirBinds { march, apply });
    }
}

pub fn march(view: ViewQuery<(&DynamicUniformIndex<Air>, &AirBinds)>, pipes: Res<Pipes>, cache: Res<PipelineCache>, mut ctx: RenderContext) {
    let (index, binds) = view.into_inner();
    let Some(p) = cache.get_compute_pipeline(pipes.march) else { return };
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    let mut pass = ctx.command_encoder().begin_compute_pass(&ComputePassDescriptor { label: Some("air_march"), ..default() });
    let span = rec.pass_span(&mut pass, "air_march");
    pass.set_pipeline(p);
    pass.set_bind_group(0, &binds.march, &[index.index()]);
    pass.dispatch_workgroups(GRID.x.div_ceil(8), GRID.y.div_ceil(8), 1);
    span.end(&mut pass);
}

fn full_pass<'a>(ctx: &'a mut RenderContext, view: &'a TextureView, label: &'static str, load: bool) -> wgpu::RenderPass<'a> {
    let ops = Operations { load: if load { LoadOp::Load } else { LoadOp::Clear(default()) }, store: StoreOp::Store };
    ctx.command_encoder()
        .begin_render_pass(&RenderPassDescriptor {
            label: Some(label),
            color_attachments: &[Some(RenderPassColorAttachment { view, depth_slice: None, resolve_target: None, ops })],
            ..default()
        })
}

pub fn apply(view: ViewQuery<(&ViewTarget, &DynamicUniformIndex<Air>, &AirBinds)>, pipes: Res<Pipes>, cache: Res<PipelineCache>, mut ctx: RenderContext) {
    let (target, index, binds) = view.into_inner();
    let Some(p) = pipes.apply.and_then(|(_, id)| cache.get_render_pipeline(id)) else { return };
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    let mut pass = full_pass(&mut ctx, target.main_texture_view(), "air_apply", true);
    let span = rec.pass_span(&mut pass, "air_apply");
    pass.set_pipeline(p);
    pass.set_bind_group(0, &binds.apply, &[index.index()]);
    pass.draw(0..3, 0..1);
    span.end(&mut pass);
}

#[allow(clippy::too_many_arguments)]
fn grade(
    view: ViewQuery<(&ViewTarget, &DynamicUniformIndex<Grade>)>,
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    uniforms: Res<ComponentUniforms<Grade>>,
    images: Res<RenderAssets<GpuImage>>,
    maps: Option<Res<AirMaps>>,
    mut ctx: RenderContext,
) {
    let (target, index) = view.into_inner();
    let (Some(maps), Some(u)) = (maps, uniforms.uniforms().binding()) else { return };
    let (Some(p), Some(cube)) = (pipes.grade.and_then(|(_, id)| cache.get_render_pipeline(id)), images.get(&maps.grade)) else { return };
    let post = target.post_process_write();
    let group = device.create_bind_group("grade", &cache.get_bind_group_layout(&pipes.grade_layout), &BindGroupEntries::sequential((post.source, &pipes.smp, u, &cube.texture_view)));
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    let mut pass = full_pass(&mut ctx, post.destination, "grade", false);
    let span = rec.pass_span(&mut pass, "grade");
    pass.set_pipeline(p);
    pass.set_bind_group(0, &group, &[index.index()]);
    pass.draw(0..3, 0..1);
    span.end(&mut pass);
}
