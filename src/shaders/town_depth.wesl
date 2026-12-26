// Only where the town is, before any of it is coloured: its shops hide a great
// deal of each other and are dear to draw. What the water has got to is left
// out, since that comes apart. The sums have to be the same as `town.wesl`'s,
// to the last bit.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(11) var pieces: texture_2d<f32>;

struct In {
    @location(0) position: vec3<f32>,
    @location(1) normal: vec4<f32>,
};
struct Out {
    @builtin(position) @invariant clip: vec4<f32>,
};
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    o.clip = view.clip_from_world * vec4(v.position, 1.0);
    if env.broke.x > 20.0 {
        let id = u32(max(v.normal.w, 0.0) * 32767.0 + 0.5);
        var there = id < 4000u;
        if there {
            let lo = textureLoad(pieces, vec2(i32(id), 0), 0);
            let hi = textureLoad(pieces, vec2(i32(id), 1), 0);
            let sort = i32(lo.w + 0.5);
            let c = (lo.xyz + hi.xyz) * 0.5;
            // a little early, so the two never disagree
            if sort != 0 && env.broke.x + 0.05 > reaches(select(lo.x - 7.0, c.x - 6.0, sort == 3 || sort == 4), c.z) { there = false; }
        }
        // and the banner hangs in ribbons
        if env.broke.x > 60.0 && abs(v.position.x - 1112.0) < 0.5 && v.position.y > 1.0 { there = false; }
        // all of it in one spot, which is nothing to draw
        if !there { o.clip = vec4(0.0, 0.0, -1.0, 1.0); }
    }
    return o;
}
