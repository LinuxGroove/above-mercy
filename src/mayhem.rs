//! The last minute of Main Street, as tools/bake/mayhem.py worked it out: who
//! runs, who drives, who hits whom, and everything that flies off it. All of
//! it is on the flood's own clock, so the water, the cars, the crowd and the
//! smoke agree about when, wherever a scene starts.

use bevy::camera::visibility::NoFrustumCulling;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, MeshVertexAttribute, MeshVertexBufferLayoutRef, PrimitiveTopology, VertexFormat};
use bevy::pbr::{MaterialPipeline, MaterialPipelineKey};
use bevy::prelude::*;
use bevy::render::render_resource::{AsBindGroup, BlendComponent, BlendFactor, BlendOperation, BlendState, RenderPipelineDescriptor, SpecializedMeshPipelineError};
use bevy::shader::ShaderRef;

use crate::load;
use crate::look::{Env, Maps, shader_with};
use crate::town::{FromSun, Street};

const FLUNG: Handle<Shader> = bevy::asset::uuid_handle!("6e0a1f0e-3a43-4c0a-9a0f-0d5d1f0c7a73");

/// The light in the air down Main Street, for whatever moves through it.
pub const PROBES: &str = include_str!("shaders/probes.wesl");

/// How many places in each body gave way, at most.
pub const DENTS: usize = 6;

/// Someone trying to drive out, or a parked car they hit.
pub struct Drive {
    /// Which of the parked cars it is, if it's one.
    pub parked: Option<usize>,
    pub model: usize,
    pub paint: Vec3,
    pub dice: f32,
    /// When it turns into the street.
    pub since: f32,
    /// When (99 for never), where, how deep and which way in.
    pub dents: [[f32; 8]; DENTS],
    /// When it first moves, for the parked ones.
    pub moves: f32,
}

pub struct Runner {
    pub look: usize,
    /// When the water has them.
    pub gone: f32,
}

/// Someone who got up on a roof: how they stand there, from which row of the
/// moves and for how many.
pub struct Watcher {
    pub look: usize,
    pub first: f32,
    pub frames: f32,
    pub at: Transform,
    /// How the ground rises there, along x and along z.
    pub slope: Vec2,
}

/// How a car is at one moment.
#[derive(Clone, Copy)]
pub struct Pose {
    pub at: Transform,
    pub spin: f32,
    pub steer: f32,
    pub brake: f32,
}

#[derive(Resource)]
pub struct Mayhem {
    pub steps: usize,
    pub begins: f32,
    pub rate: f32,
    pub cars: Vec<Drive>,
    poses: Vec<[f32; 10]>,
    pub people: Vec<Runner>,
    /// Where each of them is, which way they face, and two rows of the moves
    /// with how much of the second.
    pub tracks: Vec<[f32; 7]>,
    pub watchers: Vec<Watcher>,
    flung: Vec<[f32; 12]>,
}

fn rows<const N: usize>(b: &[f32]) -> Vec<[f32; N]> {
    b.chunks_exact(N).map(|c| c.try_into().unwrap()).collect()
}

impl Mayhem {
    pub fn read() -> Mayhem {
        let raw = zstd::decode_all(&load::bytes("bake/mayhem.z")[..]).expect("the last minute");
        let mut at = 0;
        let word = |at: &mut usize| {
            *at += 4;
            u32::from_le_bytes(raw[*at - 4..*at].try_into().unwrap())
        };
        let some = |at: &mut usize, n: usize| {
            *at += n * 4;
            crate::town::floats(&raw[*at - n * 4..*at])
        };
        let (steps, cars, people) = (word(&mut at) as usize, word(&mut at) as usize, word(&mut at) as usize);
        let head = some(&mut at, 2);
        let mut cars: Vec<Drive> = (0..cars)
            .map(|_| {
                let parked = word(&mut at) as i32;
                let model = word(&mut at) as usize;
                let f = some(&mut at, 5);
                let dents = rows::<8>(&some(&mut at, 8 * DENTS)).try_into().unwrap();
                Drive { parked: usize::try_from(parked).ok(), model, paint: Vec3::new(f[0], f[1], f[2]), since: f[3], dice: f[4], dents, moves: 0.0 }
            })
            .collect();
        let poses = rows::<10>(&some(&mut at, cars.len() * steps * 10));
        for (k, c) in cars.iter_mut().enumerate() {
            let p = &poses[k * steps..(k + 1) * steps];
            let still = p.iter().position(|q| (q[0] - p[0][0]).hypot(q[2] - p[0][2]) > 0.03).unwrap_or(steps - 1);
            c.moves = head[0] + still as f32 / head[1];
        }
        let people: Vec<Runner> = (0..people).map(|_| Runner { look: word(&mut at) as usize, gone: some(&mut at, 1)[0] }).collect();
        let tracks = rows::<7>(&some(&mut at, people.len() * steps * 7));
        let n = word(&mut at) as usize;
        let watchers = rows::<9>(&some(&mut at, n * 9))
            .into_iter()
            .map(|w| Watcher { look: w[0] as usize, first: w[1], frames: w[2], at: Transform::from_xyz(w[3], w[4], w[5]).with_rotation(Quat::from_rotation_y(w[6])), slope: Vec2::new(w[7], w[8]) })
            .collect();
        let n = word(&mut at) as usize;
        Mayhem { steps, begins: head[0], rate: head[1], cars, poses, people, tracks, watchers, flung: rows::<12>(&some(&mut at, n * 12)) }
    }

    /// Which step a time is in, and how far towards the next.
    fn step(&self, t: f32) -> (usize, usize, f32) {
        let f = ((t - self.begins) * self.rate).clamp(0.0, (self.steps - 1) as f32);
        let a = f as usize;
        (a, (a + 1).min(self.steps - 1), f.fract())
    }

    pub fn car(&self, k: usize, t: f32) -> Pose {
        let (a, b, f) = self.step(t);
        let (p, q) = (self.poses[k * self.steps + a], self.poses[k * self.steps + b]);
        let place = |p: &[f32; 10]| Vec3::new(p[0], p[1], p[2]);
        let turn = |p: &[f32; 10]| Quat::from_xyzw(p[3], p[4], p[5], p[6]).normalize();
        let mix = |k: usize| p[k] + (q[k] - p[k]) * f;
        Pose { at: Transform { translation: place(&p).lerp(place(&q), f), rotation: turn(&p).slerp(turn(&q), f), scale: Vec3::ONE }, spin: mix(7), steer: mix(8), brake: mix(9) }
    }

    pub fn person(&self, k: usize, t: f32) -> Transform {
        let (a, b, f) = self.step(t);
        let (p, q) = (self.tracks[k * self.steps + a], self.tracks[k * self.steps + b]);
        let turn = (q[3] - p[3] + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
        Transform::from_translation(Vec3::new(p[0], p[1], p[2]).lerp(Vec3::new(q[0], q[1], q[2]), f)).with_rotation(Quat::from_rotation_y(p[3] + turn * f))
    }

    /// Whether it's going on.
    pub fn on(&self, t: f32) -> bool {
        t >= self.begins && t < self.begins + self.steps as f32 / self.rate + 6.0
    }
}

/// How many never left town, which is who's in the street when the water
/// comes (`story` says, from how long the dam held; everyone, until it does).
#[derive(Resource, Default, PartialEq)]
pub struct Left(pub u32);

// ------------------------------------------------------ smoke, glass, rubber
const START: MeshVertexAttribute = MeshVertexAttribute::new("Start", 988_540_131, VertexFormat::Float32x4);
const SPEED: MeshVertexAttribute = MeshVertexAttribute::new("Speed", 988_540_132, VertexFormat::Float32x4);
const SORT: MeshVertexAttribute = MeshVertexAttribute::new("Sort", 988_540_133, VertexFormat::Float32x4);

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub struct FlungMaterial {
    #[uniform(0)]
    env: Env,
    #[texture(4)]
    #[sampler(5)]
    sky: Handle<Image>,
    #[texture(8, sample_type = "depth")]
    #[sampler(9, sampler_type = "comparison")]
    shadow: Handle<Image>,
    #[uniform(10)]
    from_sun: FromSun,
    #[texture(14, dimension = "3d")]
    #[sampler(15)]
    street_air: Handle<Image>,
}

/// Lays one color over another without touching how much of what's under it is
/// moving water, which is what the picture's alpha says.
pub fn over(d: &mut RenderPipelineDescriptor, color: BlendComponent) {
    if let Some(t) = d.fragment.as_mut().and_then(|f| f.targets[0].as_mut()) {
        t.blend = Some(BlendState { color, alpha: BlendComponent { src_factor: BlendFactor::Zero, dst_factor: BlendFactor::One, operation: BlendOperation::Add } });
    }
}

impl Material for FlungMaterial {
    fn enable_prepass() -> bool {
        false
    }
    fn enable_shadows() -> bool {
        false
    }
    fn vertex_shader() -> ShaderRef {
        FLUNG.into()
    }
    fn fragment_shader() -> ShaderRef {
        FLUNG.into()
    }
    fn alpha_mode(&self) -> AlphaMode {
        AlphaMode::Premultiplied
    }
    fn specialize(_: &MaterialPipeline, d: &mut RenderPipelineDescriptor, layout: &MeshVertexBufferLayoutRef, _: MaterialPipelineKey<Self>) -> Result<(), SpecializedMeshPipelineError> {
        d.primitive.cull_mode = None;
        d.vertex.buffers = vec![layout.0.get_layout(&[Mesh::ATTRIBUTE_POSITION.at_shader_location(0), START.at_shader_location(1), SPEED.at_shader_location(2), SORT.at_shader_location(3)])?];
        over(d, BlendComponent { src_factor: BlendFactor::One, dst_factor: BlendFactor::OneMinusSrcAlpha, operation: BlendOperation::Add });
        Ok(())
    }
}

/// Everything flung, as one mesh of little squares that the shader puts where
/// they are at the moment: a corner, when and for how long, where from, how
/// fast, and what it is, how big and its dice.
fn squares(flung: &[[f32; 12]]) -> Mesh {
    let (mut corner, mut start, mut speed, mut sort, mut index) = (vec![], vec![], vec![], vec![], vec![]);
    for (k, f) in flung.iter().enumerate() {
        for c in [[-1.0, -1.0], [1.0, -1.0], [1.0, 1.0], [-1.0, 1.0]] {
            corner.push([c[0], c[1], f[1]]);
            start.push([f[2], f[3], f[4], f[0]]);
            speed.push([f[5], f[6], f[7], f[9]]);
            sort.push([f[8], f[10], f[11], 0.0f32]);
        }
        let a = k as u32 * 4;
        index.extend([a, a + 1, a + 2, a, a + 2, a + 3]);
    }
    Mesh::new(PrimitiveTopology::TriangleList, bevy::asset::RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, corner)
        .with_inserted_attribute(START, start)
        .with_inserted_attribute(SPEED, speed)
        .with_inserted_attribute(SORT, sort)
        .with_inserted_indices(Indices::U32(index))
}

#[derive(Component)]
struct Flung;

#[derive(Resource)]
struct Look(Handle<FlungMaterial>);

pub fn plugin(app: &mut App) {
    app.insert_resource(Mayhem::read()).insert_resource(Left(u32::MAX)).add_plugins(MaterialPlugin::<FlungMaterial>::default());
    let mut shaders = app.world_mut().resource_mut::<Assets<Shader>>();
    let _ = shaders.insert(&FLUNG, shader_with("flung.wesl", include_str!("shaders/flung.wesl"), &[("sunmap.wesl", include_str!("shaders/sunmap.wesl")), ("flood.wesl", crate::breach::FLOOD), ("probes.wesl", PROBES)]));
    app.add_systems(PostStartup, build).add_systems(PostUpdate, tell);
}

fn build(mut commands: Commands, mayhem: Res<Mayhem>, mut meshes: ResMut<Assets<Mesh>>, mut looks: ResMut<Assets<FlungMaterial>>, maps: Res<Maps>, street: Res<Street>, env: Res<Env>) {
    let look = looks.add(FlungMaterial { env: *env, sky: maps.sky.clone(), shadow: street.shadow.clone(), from_sun: street.from_sun, street_air: street.air.clone() });
    // drawn over whatever else is see-through
    commands.spawn((Flung, Mesh3d(meshes.add(squares(&mayhem.flung))), MeshMaterial3d(look.clone()), Transform::from_xyz(1120.0, -4.0, -96.0), NoFrustumCulling, NotShadowCaster, NotShadowReceiver));
    commands.insert_resource(Look(look));
}

fn tell(env: Res<Env>, left: Res<Left>, mayhem: Res<Mayhem>, look: Res<Look>, mut looks: ResMut<Assets<FlungMaterial>>, mut flung: Query<&mut Visibility, With<Flung>>, mut frames: Local<u32>) {
    if let Some(mut m) = looks.get_mut(&look.0) {
        m.env = *env;
    }
    // drawn for the first frames too, as nothing, so its shader is ready
    *frames += 1;
    let on = *frames < 90 || left.0 > 0 && mayhem.on(env.broke.x);
    for mut v in &mut flung {
        v.set_if_neq(if on { Visibility::Inherited } else { Visibility::Hidden });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn everyone_is_somewhere_sensible() {
        let m = Mayhem::read();
        assert!(m.people.len() > 100 && m.cars.iter().filter(|c| c.parked.is_none()).count() >= 12);
        for t in [24.0, 30.0, 36.0, 42.0, 46.9] {
            for (k, p) in m.people.iter().enumerate().filter(|(_, p)| p.gone > t) {
                let at = m.person(k, t).translation;
                assert!((900.0..1500.0).contains(&at.x) && (at.z + 96.0).abs() < 20.0, "someone ({}) is at {at} at {t}", p.look);
            }
            for k in 0..m.cars.len() {
                assert!(m.car(k, t).at.is_finite());
            }
        }
        assert!(m.watchers.len() >= 8, "some got up on the roofs");
    }
}
