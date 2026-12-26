//! Water in the air: the spray from every leak, drawn from nothing but the
//! leaks' own numbers, and the mist it feeds.

use bevy::core_pipeline::{Core3d, Core3dSystems};
use bevy::prelude::*;
use bevy::render::diagnostic::RecordDiagnostics;
use bevy::render::extract_component::{ComponentUniforms, DynamicUniformIndex};
use bevy::render::extract_resource::{ExtractResource, ExtractResourcePlugin};
use bevy::render::render_asset::RenderAssets;
use bevy::render::render_resource::binding_types::{sampler, storage_buffer_read_only, texture_2d_array, texture_3d, texture_depth_2d, texture_storage_3d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice, RenderQueue, ViewQuery};
use bevy::render::texture::GpuImage;
use bevy::render::view::{ExtractedView, ViewDepthStencilTexture, ViewTarget};
use bevy::render::{Render, RenderApp, RenderStartup, RenderSystems};
use std::borrow::Cow;

use crate::air::{Air, AirMaps, EnvCopy, storage};
use crate::breach::Front;
use crate::cracks::{Wall, face};
use crate::look::{Env, shader};

/// The mist's grid.
const GRID: UVec3 = UVec3::new(160, 92, 152);
/// The most leaks drawn at once.
const LEAKS: usize = 32;
/// The most quads one of them draws.
const QUADS: u32 = 600_000;

const MIST: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a06");
const SPRAY: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a07");
const FLOW: &str = include_str!("shaders/flow.wesl");

#[derive(Clone, Copy, ShaderType, Default)]
struct Jet {
    at: Vec4,
    out: Vec4,
    more: Vec4,
    mouths: [Vec4; 12],
}

#[derive(Clone, Copy, ShaderType, Default)]
struct Now {
    step: Vec4,
}

/// The leaks as the shaders have them.
#[derive(Resource, Clone, Default, ExtractResource)]
#[extract_app(RenderApp)]
struct Jets {
    jets: Vec<Jet>,
    /// This frame's step of the mist, and how many of them to take.
    now: Now,
    steps: u32,
}

/// How much spray to draw, in thousands of quads at full flow.
#[derive(Resource, Clone, Copy)]
pub struct Spray {
    pub quads: u32,
    /// Mist steps to run at the start, so it doesn't begin empty.
    pub warm: u32,
}

#[derive(Resource, Clone, ExtractResource)]
#[extract_app(RenderApp)]
struct Own {
    /// Where the mist's next step is written.
    next: Handle<Image>,
    /// The pictures of torn water.
    drops: Handle<Image>,
}

pub fn plugin(app: &mut App) {
    {
        let flow = |name: &str, own: &'static str| {
            let dir = std::env::var_os("ABOVE_MERCY_SHADERS").map(std::path::PathBuf::from);
            let read = |n: &str, built: &str| dir.as_ref().and_then(|d| std::fs::read_to_string(d.join(n)).ok()).unwrap_or_else(|| built.to_string());
            shader(&format!("flow+{name}"), Box::leak(format!("{}\n{}\n{}", read("flow.wesl", FLOW), read("flood.wesl", crate::breach::FLOOD), read(name, own)).into_boxed_str()))
        };
        let (m, s) = (flow("mist.wesl", include_str!("shaders/mist.wesl")), flow("spray.wesl", include_str!("shaders/spray.wesl")));
        let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
        let _ = shaders.insert(&MIST, m);
        let _ = shaders.insert(&SPRAY, s);
    }
    app.init_resource::<Jets>()
        .add_plugins((ExtractResourcePlugin::<Jets>::default(), ExtractResourcePlugin::<Own>::default(), ExtractResourcePlugin::<Front>::default()))
        .add_systems(Startup, setup)
        .add_systems(PostUpdate, gather);
    let Some(render) = app.get_sub_app_mut(RenderApp) else { return };
    render
        .add_systems(RenderStartup, init)
        .add_systems(Render, (pipelines.in_set(RenderSystems::Prepare), bind.in_set(RenderSystems::PrepareBindGroups)))
        .add_systems(Core3d, (step.before(crate::air::march), draw.in_set(Core3dSystems::MainPass).after(crate::air::apply).before(bevy::core_pipeline::core_3d::main_transparent_pass_3d)));
}

fn setup(mut commands: Commands, mut images: ResMut<Assets<Image>>) {
    let mut im = storage(GRID, TextureFormat::Rgba16Float);
    im.texture_descriptor.usage |= TextureUsages::COPY_SRC;
    // torn water, from tools/bake/water_look.py: how much covers, then how
    // bright it is under the sky and in the sun
    let raw = crate::load::bytes("bake/drops.rgba8");
    let (w, h) = (256usize, 512usize);
    let mut data = vec![];
    let mut mips = 0;
    for layer in raw.chunks_exact(w * h * 4) {
        // the smaller ones only count light where there's water
        let mut four = layer.to_vec();
        for c in four.chunks_exact_mut(4) {
            (1..3).for_each(|k| c[k] = (c[k] as u32 * c[0] as u32 / 255) as u8);
        }
        let (d, n) = crate::load::mips(four, w, h, false);
        data.extend(d);
        mips = n;
    }
    let layers = (raw.len() / (w * h * 4)) as u32;
    let mut drops = crate::load::raw(data, w as u32, h as u32, 1, TextureFormat::Rgba8Unorm, mips);
    drops.texture_descriptor.size.depth_or_array_layers = layers;
    drops.texture_view_descriptor = Some(TextureViewDescriptor { dimension: Some(TextureViewDimension::D2Array), ..default() });
    drops.sampler = crate::load::sampler(bevy::image::ImageAddressMode::ClampToEdge, bevy::image::ImageAddressMode::ClampToEdge, 8);
    commands.insert_resource(Own { next: images.add(im), drops: images.add(drops) });
}

/// The mist's own picture, made here so its size is kept in one place.
pub fn mist() -> Image {
    storage(GRID, TextureFormat::Rgba16Float)
}

fn gather(cam: Query<&GlobalTransform, With<Camera3d>>, wall: Res<Wall>, spray: Res<Spray>, time: Res<Time>, env: Res<Env>, mut jets: ResMut<Jets>, mut begun: Local<bool>, mut fell: Local<bool>) {
    let mut order: Vec<_> = wall.leaks.iter().filter(|l| l.power > 0.02).collect();
    order.sort_by(|a, b| b.power.total_cmp(&a.power));
    order.truncate(LEAKS);
    // the lake itself, once the wall's gone, takes most of what can be drawn
    let through = env.broke.x >= 0.0;
    let left = spray.quads as f32 * 1000.0 * if through { 0.12 } else { 1.0 };
    let total: f32 = order.iter().map(|l| l.power.powf(0.8)).sum::<f32>().max(3.0);
    jets.jets = order
        .iter()
        .map(|l| {
            let c = &wall.cracks[l.crack];
            let (p, n) = face(l.at);
            // faster the more lake there is over it
            let speed = (2.0 * 9.81 * (200.0 - l.at.y).max(3.0)).sqrt() * 0.5;
            let spread = (2.2 * l.power + 0.3) as f64;
            let mut mouths = [p.extend(0.0); 12];
            for (k, m) in mouths.iter_mut().enumerate() {
                // spread along the crack, most of them close
                let f = (k as f64 + 0.5) / 12.0 * 2.0 - 1.0;
                let want = c.along[l.point] + (f * f.abs().sqrt() * 1.6 * spread) as f32;
                let i = c.along.partition_point(|&s| s < want.min(c.reach)).min(c.path.len() - 1);
                *m = if c.grout[i] < 0.6 { face(c.path[i]).0.extend(0.0) } else { p.extend(0.0) };
            }
            let quads = (left * l.power.powf(0.8) / total) as u32;
            Jet { at: p.extend(l.power), out: n.extend(speed), more: Vec4::new(l.age, (l.seed % 100_000) as f32, quads as f32, 0.0), mouths }
        })
        .collect();
    if through {
        // most of it where it's being watched: at the dam, or down in the valley
        let at = cam.single().map_or(0.0, |t| t.translation().x);
        let down = if env.broke.x < 7.0 { 0.0 } else { ((at - 350.0) / 300.0).clamp(0.0, 1.0) };
        for (kind, near, far) in [(1.0, 0.42, 0.10), (2.0, 0.14, 0.03), (3.0, 0.32, 0.07), (4.0, 0.0, 0.50), (5.0, 0.0, 0.22)] {
            let share = near + (far - near) * down;
            if share <= 0.0 {
                continue;
            }
            let quads = (spray.quads as f32 * 1000.0 * share).min(QUADS as f32);
            // power 0 for the mist, which knows about the gap by itself
            jets.jets.push(Jet { at: Vec4::ZERO, out: Vec4::new(1.0, 0.0, 0.0, 1.0), more: Vec4::new(1e6, kind * 77.0, quads, kind), mouths: default() });
        }
    }
    let n = order.len() as f32;
    // a picture that starts with the dam long gone needs its mist there already
    if through && !*fell {
        *fell = true;
        *begun = env.broke.x < 1.0;
    }
    if *begun || jets.jets.is_empty() || spray.warm == 0 {
        jets.steps = 1;
        jets.now.step = Vec4::new(time.delta_secs().min(0.1), env.sun.w, n, 0.0);
    } else {
        // as long as it has really been falling
        jets.steps = if through { ((env.broke.x / 0.2) as u32).clamp(1, spray.warm) } else { spray.warm };
        jets.now.step = Vec4::new(if through { 0.2 } else { 0.4 }, env.sun.w, n, 0.0);
    }
    *begun = true;
}

#[derive(Resource)]
struct Pipes {
    mist_layout: BindGroupLayoutDescriptor,
    spray_layout: BindGroupLayoutDescriptor,
    mist: CachedComputePipelineId,
    spray: Option<(TextureFormat, CachedRenderPipelineId)>,
    smp: Sampler,
    index: Buffer,
    quads: u32,
}

fn init(mut commands: Commands, cache: Res<PipelineCache>, device: Res<RenderDevice>) {
    let f = TextureSampleType::Float { filterable: true };
    let mist_layout = BindGroupLayoutDescriptor::new(
        "mist",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::COMPUTE,
            (
                uniform_buffer::<Env>(false),
                uniform_buffer::<Now>(false),
                storage_buffer_read_only::<Vec<Jet>>(false),
                texture_3d(f),
                sampler(SamplerBindingType::Filtering),
                texture_storage_3d(TextureFormat::Rgba16Float, StorageTextureAccess::WriteOnly),
            ),
        ),
    );
    let spray_layout = BindGroupLayoutDescriptor::new(
        "spray",
        &BindGroupLayoutEntries::sequential(
            ShaderStages::VERTEX_FRAGMENT,
            (
                uniform_buffer::<Env>(false),
                uniform_buffer::<Air>(true),
                storage_buffer_read_only::<Vec<Jet>>(false),
                sampler(SamplerBindingType::Filtering),
                texture_3d(f),
                texture_3d(f),
                texture_3d(f),
                texture_3d(f),
                texture_depth_2d(),
                texture_2d_array(f),
                sampler(SamplerBindingType::Filtering),
                texture_3d(f),
                texture_3d(f),
                sampler(SamplerBindingType::Filtering),
            ),
        ),
    );
    let mist = cache.queue_compute_pipeline(ComputePipelineDescriptor {
        label: Some("mist".into()),
        layout: vec![mist_layout.clone()],
        shader: MIST,
        entry_point: Some(Cow::from("step")),
        ..default()
    });
    let smp = device.create_sampler(&SamplerDescriptor { mag_filter: FilterMode::Linear, min_filter: FilterMode::Linear, ..default() });
    let quads = QUADS;
    let mut index = Vec::with_capacity(quads as usize * 6);
    for q in 0..quads {
        index.extend([0u32, 1, 2, 2, 1, 3].map(|i| i + q * 4));
    }
    let index = device.create_buffer_with_data(&BufferInitDescriptor { label: Some("spray"), contents: bytemuck::cast_slice(&index), usage: BufferUsages::INDEX });
    commands.insert_resource(Pipes { mist_layout, spray_layout, mist, spray: None, smp, index, quads });
}

fn pipelines(mut pipes: ResMut<Pipes>, cache: Res<PipelineCache>, views: Query<&ExtractedView, With<Air>>) {
    for v in &views {
        let format = v.target_format;
        if pipes.spray.is_some_and(|a| a.0 == format) {
            continue;
        }
        let over = BlendComponent { src_factor: BlendFactor::One, dst_factor: BlendFactor::OneMinusSrcAlpha, operation: BlendOperation::Add };
        let id = cache.queue_render_pipeline(RenderPipelineDescriptor {
            label: Some("spray".into()),
            layout: vec![pipes.spray_layout.clone()],
            vertex: VertexState { shader: SPRAY, entry_point: Some("vertex".into()), ..default() },
            fragment: Some(FragmentState { shader: SPRAY, targets: vec![Some(ColorTargetState { format, blend: Some(BlendState { color: over, alpha: over }), write_mask: ColorWrites::ALL })], ..default() }),
            depth_stencil: Some(DepthStencilState { format: TextureFormat::Depth32Float, depth_write_enabled: Some(false), depth_compare: Some(CompareFunction::GreaterEqual), stencil: default(), bias: default() }),
            ..default()
        });
        pipes.spray = Some((format, id));
    }
}

#[derive(Resource)]
struct MistBind(BindGroup);
#[derive(Component)]
struct SprayBind(BindGroup);

#[allow(clippy::too_many_arguments)]
fn bind(
    mut commands: Commands,
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    queue: Res<RenderQueue>,
    images: Res<RenderAssets<GpuImage>>,
    (maps, next, env, jets, front): (Option<Res<AirMaps>>, Option<Res<Own>>, Option<Res<EnvCopy>>, Option<Res<Jets>>, Option<Res<Front>>),
    air: Res<ComponentUniforms<Air>>,
    views: Query<(Entity, &ViewDepthStencilTexture), With<Air>>,
) {
    let (Some(maps), Some(next), Some(env), Some(jets), Some(front), Some(air)) = (maps, next, env, jets, front, air.uniforms().binding()) else { return };
    let get = |h: &Handle<Image>| images.get(h).map(|g| &g.texture_view);
    let (Some(fog), Some(mist), Some(sun), Some(light), Some(next_view), Some(drops)) = (get(&maps.fog), get(&maps.mist), get(&maps.sun), get(&maps.light), get(&next.next), images.get(&next.drops)) else { return };
    let (Some(shape), Some(churn)) = (images.get(&front.shape), images.get(&front.churn)) else { return };
    let mut e = UniformBuffer::from(env.env);
    e.write_buffer(&device, &queue);
    let mut now = UniformBuffer::from(jets.now);
    now.write_buffer(&device, &queue);
    let mut list = jets.jets.clone();
    if list.is_empty() {
        list.push(default());
    }
    let mut leaks = StorageBuffer::from(list);
    leaks.write_buffer(&device, &queue);
    let g = device.create_bind_group("mist", &cache.get_bind_group_layout(&pipes.mist_layout), &BindGroupEntries::sequential((&e, &now, &leaks, mist, &pipes.smp, next_view)));
    commands.insert_resource(MistBind(g));
    for (entity, depth) in &views {
        let Some(depth) = depth.attachment.depth_stencil_views().depth_only_view() else { continue };
        let g = device.create_bind_group(
            "spray",
            &cache.get_bind_group_layout(&pipes.spray_layout),
            &BindGroupEntries::sequential((&e, air.clone(), &leaks, &pipes.smp, sun, light, mist, fog, depth, &drops.texture_view, &drops.sampler, &shape.texture_view, &churn.texture_view, &shape.sampler)),
        );
        commands.entity(entity).insert(SprayBind(g));
    }
}

#[allow(clippy::too_many_arguments)]
fn step(
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    group: Option<Res<MistBind>>,
    maps: Option<Res<AirMaps>>,
    next: Option<Res<Own>>,
    jets: Option<Res<Jets>>,
    images: Res<RenderAssets<GpuImage>>,
    mut ctx: RenderContext,
) {
    let (Some(group), Some(maps), Some(next), Some(jets)) = (group, maps, next, jets) else { return };
    let (Some(p), Some(a), Some(b)) = (cache.get_compute_pipeline(pipes.mist), images.get(&maps.mist), images.get(&next.next)) else { return };
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    for _ in 0..jets.steps {
        {
            let mut pass = ctx.command_encoder().begin_compute_pass(&ComputePassDescriptor { label: Some("mist"), ..default() });
            let span = rec.pass_span(&mut pass, "mist");
            pass.set_pipeline(p);
            pass.set_bind_group(0, &group.0, &[]);
            pass.dispatch_workgroups(GRID.x.div_ceil(4), GRID.y.div_ceil(4), GRID.z.div_ceil(4));
            span.end(&mut pass);
        }
        ctx.command_encoder().copy_texture_to_texture(b.texture.as_image_copy(), a.texture.as_image_copy(), Extent3d { width: GRID.x, height: GRID.y, depth_or_array_layers: GRID.z });
    }
}

fn draw(
    view: ViewQuery<(&ViewTarget, &ViewDepthStencilTexture, &DynamicUniformIndex<Air>, &SprayBind)>,
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    jets: Option<Res<Jets>>,
    mut ctx: RenderContext,
) {
    let (target, depth, index, group) = view.into_inner();
    let Some(jets) = jets else { return };
    let (Some(p), Some(z)) = (pipes.spray.and_then(|(_, id)| cache.get_render_pipeline(id)), depth.attachment.depth_stencil_views().depth_only_view()) else { return };
    if jets.jets.is_empty() {
        return;
    }
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    let mut pass = ctx.command_encoder().begin_render_pass(&RenderPassDescriptor {
        label: Some("spray"),
        color_attachments: &[Some(RenderPassColorAttachment { view: target.main_texture_view(), depth_slice: None, resolve_target: None, ops: Operations { load: LoadOp::Load, store: StoreOp::Store } })],
        // only read, so the shader can look at it too
        depth_stencil_attachment: Some(RenderPassDepthStencilAttachment { view: z, depth_ops: None, stencil_ops: None }),
        ..default()
    });
    let span = rec.pass_span(&mut pass, "spray");
    pass.set_pipeline(p);
    pass.set_bind_group(0, &group.0, &[index.index()]);
    pass.set_index_buffer(*pipes.index.slice(..), IndexFormat::Uint32);
    for (i, j) in jets.jets.iter().enumerate() {
        let n = (j.more.z as u32).min(pipes.quads);
        pass.draw_indexed(0..n * 6, 0, i as u32..i as u32 + 1);
    }
    span.end(&mut pass);
}
