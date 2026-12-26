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
const FLARE = 0.02;
// how far the legs trail (across, along), the engines' heat, how full the tank is
@group(3) @binding(11) var<uniform> pose: vec4<f32>;
// how wide the nozzles stand, how hot they are, and the beacon
@group(3) @binding(12) var<uniform> pack: vec4<f32>;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    @location(1) uv: vec2<f32>,
    // where the corner goes as the nozzles open
    @location(2) flare: vec3<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) x: vec3<f32>,
    @location(3) y: vec3<f32>,
    @location(4) z: vec3<f32>,
    // how far down a nozzle's petals this is, and its place on the pilot
    @location(5) petal: f32,
    @location(6) own: vec3<f32>,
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
    let w = m * vec4(trail(v.position + v.flare * pack.x), 1.0);
    o.p = w.xyz;
    o.clip = view.clip_from_world * vec4(w.xyz, 1.0);
    o.uv = v.uv;
    o.petal = length(v.flare) / FLARE;
    o.own = v.position;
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
    if i.petal > 0.0 {
        // the nozzles' metal has been hot for years: straw, then purple, then
        // blue towards the lips, sooty at the very edge
        let k = saturate(i.petal) + 0.10 * noise2(i.own.xz * 60.0).x;
        var tint = mix(vec3(0.62, 0.55, 0.45), vec3(0.50, 0.28, 0.16), smoothstep(0.0, 0.35, k));
        tint = mix(tint, vec3(0.22, 0.12, 0.25), smoothstep(0.30, 0.60, k));
        tint = mix(tint, vec3(0.09, 0.13, 0.27), smoothstep(0.55, 0.85, k));
        s.albedo = mix(s.albedo * tint, vec3(0.03, 0.028, 0.026), smoothstep(0.88, 1.02, k));
        s.rough = max(s.rough, 0.30);
    }
    s.sun = textureSampleLevel(sun_map, smp, q, 0.0).r * own;
    if any(q < vec3(0.0)) || any(q > vec3(1.0)) { s.sun = own; }
    // sky from above, the canyon's own light from below
    let sky_up = textureSampleLevel(light_map, smp, q, 0.0).rgb;
    let up = n.y * 0.5 + 0.5;
    s.ambient = sky_up * PI * mix(vec3(0.62, 0.50, 0.40), vec3(1.15, 1.2, 1.3), up) * g.a;
    s.ao = g.a;
    // what shines on the suit from the sides is canyon, not open sky
    s.bent = vec3(0.0, 1.0, 0.0);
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
    var lamp = g.rgb * g.rgb * 16.0;
    if i.own.z > 0.40 && lamp.g > lamp.r * 1.3 {
        // the gauge down the pack's back goes out a lamp at a time, and reddens
        let k = (i.own.y - 1.23) / 0.20;
        lamp = lamp.g * mix(vec3(1.3, 0.16, 0.05), vec3(lamp.r / lamp.g, 1.0, lamp.b / lamp.g), smoothstep(0.12, 0.32, pose.w));
        lamp *= mix(0.03, 1.0, step(k, pose.w));
    } else if i.own.y < 1.1 {
        // down the engines' throats
        lamp *= pack.y;
    } else if lamp.r > lamp.g {
        lamp *= pack.z;
    }
    // metal by the flame glows: orange at the lips, deeper further up
    let hot = saturate(i.petal) * pack.y;
    out += vec3(1.0, 0.20, 0.035) * pow(hot, 2.5) * 2.2 * s.metal;
    out += lamp;
    return vec4(out, 0.0);
}
