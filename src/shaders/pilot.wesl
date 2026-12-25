// The pilot and the pack: cloth, worn paint and bare metal from baked
// pictures, in the sun, with their own shadow on them.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions::get_world_from_local;
import bevy_pbr::render::shadows::fetch_directional_shadow;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var color_map: texture_2d<f32>;
@group(3) @binding(2) var color_sampler: sampler;
@group(3) @binding(3) var shape_map: texture_2d<f32>;
@group(3) @binding(4) var glow_map: texture_2d<f32>;
@group(3) @binding(5) var sky: texture_2d<f32>;
@group(3) @binding(6) var sky_sampler: sampler;
@group(3) @binding(7) var sun_map: texture_3d<f32>;
@group(3) @binding(8) var smp: sampler;
@group(3) @binding(9) var light_map: texture_3d<f32>;
@group(3) @binding(10) var above: texture_2d<f32>;
// how far the legs trail (across, along), the engines' heat, how full the tank is
@group(3) @binding(11) var<uniform> pose: vec4<f32>;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    @location(1) uv: vec2<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) x: vec3<f32>,
    @location(3) y: vec3<f32>,
    @location(4) z: vec3<f32>,
};
// the legs swing from the hips, the feet a little more than the knees
fn trail(p: vec3<f32>) -> vec3<f32> {
    let k = saturate((0.92 - p.y) / 0.95);
    let a = pose.xy * k * (0.55 + 0.45 * k);
    let d = p.y - 0.92;
    return p + vec3(-sin(a.x) * d, (1.0 - cos(a.x) * cos(a.y)) * -d, -sin(a.y) * d) * step(p.y, 0.92);
}
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = get_world_from_local(v.instance);
    let w = m * vec4(trail(v.position), 1.0);
    o.p = w.xyz;
    o.clip = view.clip_from_world * vec4(w.xyz, 1.0);
    o.uv = v.uv;
    o.x = normalize(m[0].xyz);
    o.y = normalize(m[1].xyz);
    o.z = normalize(m[2].xyz);
    return o;
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let c = textureSample(color_map, color_sampler, i.uv);
    let h = textureSample(shape_map, color_sampler, i.uv);
    let g = textureSample(glow_map, color_sampler, i.uv);
    let nl = normalize(h.xyz * 2.0 - 1.0);
    let n = normalize(i.x * nl.x + i.y * nl.y + i.z * nl.z);
    let ng = normalize(cross(dpdy(i.p), dpdx(i.p)));
    let vw = normalize(view.world_position.xyz - i.p);
    let own = fetch_directional_shadow(0u, vec4(i.p, 1.0), n, (view.view_from_world * vec4(i.p, 1.0)).z, i.clip.xy);
    let q = (i.p - env.grid.xyz) / env.grid.w / env.cells.xyz;
    var s: Surface;
    s.p = i.p;
    s.n = n;
    s.ng = n;
    s.albedo = c.rgb * c.rgb;
    s.rough = clamp(c.a, 0.07, 1.0);
    s.metal = h.a;
    s.sun = textureSampleLevel(sun_map, smp, q, 0.0).r * own;
    if any(q < vec3(0.0)) || any(q > vec3(1.0)) { s.sun = own; }
    // sky from above, the canyon's own light from below
    let sky_up = textureSampleLevel(light_map, smp, q, 0.0).rgb;
    let up = n.y * 0.5 + 0.5;
    s.ambient = sky_up * PI * mix(vec3(0.62, 0.50, 0.40), vec3(1.15, 1.2, 1.3), up) * g.a;
    s.ao = g.a;
    s.bent = n;
    s.hollow = mix(0.6, 1.0, g.a);
    var e = env;
    e.pilot.w = 0.0;
    e.flame.w = 0.0;
    var out = shade(e, sky, sky_sampler, s, view.world_position.xyz);
    // a thin bright edge where cloth and paint catch the sun behind them
    let rim = pow(1.0 - saturate(dot(n, vw)), 4.0) * saturate(dot(n, env.sun.xyz) + 0.3);
    out += env.sun_color.rgb * s.sun * rim * 0.05 * (1.0 - s.metal);
    // the engines light what's near them
    let below = (transpose(mat3x3(i.x, i.y, i.z)) * (i.p - env.pilot.xyz)) + vec3(0.0, 1.25, 0.1);
    for (var k = 0; k < 2; k++) {
        let f = vec3(select(-0.29, 0.29, k == 1), 0.62, 0.27) - below;
        let d2 = dot(f, f) + 0.02;
        out += s.albedo * env.flame.rgb * env.flame.w * 0.05 * saturate(dot(nl, f / sqrt(d2)) * 0.7 + 0.3) / d2;
    }
    out += g.rgb * g.rgb * 16.0;
    return vec4(out, 0.0);
}
