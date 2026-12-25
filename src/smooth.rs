//! Smooth edges: every frame is drawn from a slightly different spot in its
//! pixels, and gathered into the ones before it.

use bevy::camera::CameraUpdateSystems;
use bevy::core_pipeline::{Core3d, Core3dSystems, FullscreenShader};
use bevy::prelude::*;
use bevy::render::camera::TemporalJitter;
use bevy::render::diagnostic::RecordDiagnostics;
use bevy::render::extract_component::{ComponentUniforms, DynamicUniformIndex, ExtractComponent, ExtractComponentPlugin, UniformComponentPlugin};
use bevy::render::render_resource::binding_types::{sampler, texture_2d, texture_depth_2d, uniform_buffer};
use bevy::render::render_resource::*;
use bevy::render::renderer::{RenderContext, RenderDevice, ViewQuery};
use bevy::render::view::{ExtractedView, ViewDepthStencilTexture, ViewTarget};
use bevy::render::{Render, RenderApp, RenderStartup, RenderSystems};

use crate::air::Air;
use crate::pilot::Pilot;

const SMOOTH: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a21");

/// Set when the camera jumps, so nothing of the last picture is kept.
#[derive(Resource, Default)]
pub struct Cut(pub bool);

#[derive(Component, ExtractComponent, Clone, Copy, ShaderType, Default)]
#[extract_app(RenderApp)]
#[require(TemporalJitter)]
pub struct Smooth {
    before: Mat4,
    clip_to_dir: Mat4,
    eye: Vec4,
    pilot: Vec4,
    moved: Vec4,
    now: Vec4,
}

pub fn plugin(app: &mut App) {
    let _ = app.world_mut().resource_mut::<Assets<Shader>>().insert(&SMOOTH, Shader::from_wesl(include_str!("shaders/smooth.wesl"), "smooth.wesl"));
    app.init_resource::<Cut>().add_plugins((ExtractComponentPlugin::<Smooth>::default(), UniformComponentPlugin::<Smooth>::default()))
        .add_systems(PostUpdate, nudge.after(CameraUpdateSystems).after(bevy::transform::TransformSystems::Propagate).before(crate::air::follow));
    let Some(render) = app.get_sub_app_mut(RenderApp) else { return };
    render
        .add_systems(RenderStartup, init)
        .add_systems(Render, prepare.in_set(RenderSystems::PrepareResources))
        .add_systems(Core3d, gather.in_set(Core3dSystems::EarlyPostProcess));
}

/// A low discrepancy sequence, so a few frames cover a pixel evenly.
fn halton(mut i: u32, base: u32) -> f32 {
    let (mut f, mut r) = (1.0, 0.0);
    while i > 0 {
        f /= base as f32;
        r += f * (i % base) as f32;
        i /= base;
    }
    r
}

type Eye<'a> = (&'a GlobalTransform, &'a Projection, &'a Camera, &'a mut TemporalJitter, &'a mut Smooth);

fn nudge(pilot: Res<Pilot>, mut cut: ResMut<Cut>, mut frame: Local<u32>, mut last: Local<Option<(Mat4, Vec3)>>, mut cams: Query<Eye>) {
    if std::mem::take(&mut cut.0) {
        (*frame, *last) = (0, None);
    }
    let n = *frame;
    *frame += 1;
    for (t, p, cam, mut jitter, mut s) in &mut cams {
        let Projection::Perspective(p) = p else { continue };
        jitter.offset = Vec2::new(halton(n % 16 + 1, 2), halton(n % 16 + 1, 3)) - 0.5;
        let clip = cam.clip_from_view() * t.to_matrix().inverse();
        let h = (p.fov * 0.5).tan();
        s.clip_to_dir = Mat4::from_cols((t.right() * h * p.aspect_ratio).extend(0.0), (t.up() * h).extend(0.0), t.forward().extend(0.0), Vec4::ZERO);
        s.eye = t.translation().extend(1.0);
        s.pilot = pilot.at.extend(1.0);
        // the first few count evenly, then each new one a little
        let share = if last.is_none() { 1.0 } else { (1.0 / (n as f32 + 1.0)).max(0.07) };
        let (before, at) = last.unwrap_or((clip, pilot.at));
        s.before = before;
        s.moved = (pilot.at - at).extend(0.0);
        s.now = Vec4::new(jitter.offset.x, jitter.offset.y, p.near, share);
        *last = Some((clip, pilot.at));
    }
}

#[derive(Resource)]
struct Pipes {
    layout: BindGroupLayoutDescriptor,
    gather: Option<(TextureFormat, CachedRenderPipelineId)>,
    smp: Sampler,
}

/// The gathered picture, this one and the last, turn about.
#[derive(Component)]
struct Kept {
    size: Extent3d,
    pair: [TextureView; 2],
    turn: usize,
}

const KEPT: TextureFormat = TextureFormat::Rgba16Float;

fn init(mut commands: Commands, device: Res<RenderDevice>) {
    let f = TextureSampleType::Float { filterable: true };
    let layout = BindGroupLayoutDescriptor::new(
        "smooth",
        &BindGroupLayoutEntries::sequential(ShaderStages::FRAGMENT, (texture_2d(f), texture_2d(f), sampler(SamplerBindingType::Filtering), texture_depth_2d(), uniform_buffer::<Smooth>(true))),
    );
    let smp = device.create_sampler(&SamplerDescriptor { mag_filter: FilterMode::Linear, min_filter: FilterMode::Linear, ..default() });
    commands.insert_resource(Pipes { layout, gather: None, smp });
}

fn prepare(mut commands: Commands, mut pipes: ResMut<Pipes>, cache: Res<PipelineCache>, device: Res<RenderDevice>, full: Res<FullscreenShader>, mut views: Query<(Entity, &ExtractedView, Option<&mut Kept>), With<Smooth>>) {
    for (e, v, kept) in &mut views {
        let format = v.target_format;
        if pipes.gather.is_none_or(|g| g.0 != format) {
            let target = |format| Some(ColorTargetState { format, blend: None, write_mask: ColorWrites::ALL });
            let id = cache.queue_render_pipeline(RenderPipelineDescriptor {
                label: Some("smooth".into()),
                layout: vec![pipes.layout.clone()],
                vertex: full.to_vertex_state(),
                fragment: Some(FragmentState { shader: SMOOTH, targets: vec![target(format), target(KEPT)], ..default() }),
                ..default()
            });
            pipes.gather = Some((format, id));
        }
        let size = Extent3d { width: v.viewport.z.max(1), height: v.viewport.w.max(1), depth_or_array_layers: 1 };
        match kept {
            Some(mut k) if k.size == size => k.turn ^= 1,
            _ => {
                let make = || {
                    device
                        .create_texture(&TextureDescriptor {
                            label: Some("kept"),
                            size,
                            mip_level_count: 1,
                            sample_count: 1,
                            dimension: TextureDimension::D2,
                            format: KEPT,
                            usage: TextureUsages::RENDER_ATTACHMENT | TextureUsages::TEXTURE_BINDING,
                            view_formats: &[],
                        })
                        .create_view(&default())
                };
                commands.entity(e).insert(Kept { size, pair: [make(), make()], turn: 0 });
            }
        }
    }
}

fn gather(
    view: ViewQuery<(&ViewTarget, &ViewDepthStencilTexture, &Kept, &DynamicUniformIndex<Smooth>), With<Air>>,
    pipes: Res<Pipes>,
    cache: Res<PipelineCache>,
    device: Res<RenderDevice>,
    uniforms: Res<ComponentUniforms<Smooth>>,
    mut ctx: RenderContext,
) {
    let (target, depth, kept, index) = view.into_inner();
    let (Some(p), Some(u), Some(z)) = (pipes.gather.and_then(|(_, id)| cache.get_render_pipeline(id)), uniforms.uniforms().binding(), depth.attachment.depth_stencil_views().depth_only_view()) else { return };
    let post = target.post_process_write();
    let group = device.create_bind_group("smooth", &cache.get_bind_group_layout(&pipes.layout), &BindGroupEntries::sequential((post.source, &kept.pair[kept.turn ^ 1], &pipes.smp, z, u)));
    let rec = ctx.diagnostic_recorder();
    let rec = rec.as_deref();
    let to = |view| Some(RenderPassColorAttachment { view, depth_slice: None, resolve_target: None, ops: Operations { load: LoadOp::Clear(default()), store: StoreOp::Store } });
    let mut pass = ctx.command_encoder().begin_render_pass(&RenderPassDescriptor { label: Some("smooth"), color_attachments: &[to(post.destination), to(&kept.pair[kept.turn])], ..default() });
    let span = rec.pass_span(&mut pass, "smooth");
    pass.set_pipeline(p);
    pass.set_bind_group(0, &group, &[index.index()]);
    pass.draw(0..3, 0..1);
    span.end(&mut pass);
}
