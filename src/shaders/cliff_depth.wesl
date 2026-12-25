// Only where a piece of cliff is, before anything is coloured. The sums have
// to be the same as `cliff.wesl`'s, to the last bit.
import bevy_pbr::render::mesh_functions;
import bevy_pbr::render::mesh_view_bindings::view;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) @invariant clip: vec4<f32>,
};
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = mesh_functions::get_world_from_local(v.instance);
    let p = (m * vec4(v.position, 1.0)).xyz;
    o.clip = view.clip_from_world * vec4(p, 1.0);
    return o;
}
