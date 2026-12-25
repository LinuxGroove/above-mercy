// What comes out of things in a line: the engines' exhaust with its shock
// diamonds, and the stream from the grout lance.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions::get_world_from_local;

@group(3) @binding(0) var<uniform> env: Env;
// how hard it burns, the kind (0 flame, 1 grout), its own number, how long
@group(3) @binding(1) var<uniform> how: vec4<f32>;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    // across (-1 to 1) and along (0 to 1)
    @location(0) q: vec2<f32>,
    @location(1) p: vec3<f32>,
};
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    // a strip about the thing's own -y, always side on to the eye
    let m = get_world_from_local(v.instance);
    let axis = -normalize(m[1].xyz);
    let c = m[3].xyz + axis * v.position.y * length(m[1].xyz);
    let side = normalize(cross(axis, view.world_position.xyz - c));
    let w = c + side * v.position.x * length(m[0].xyz);
    o.p = w;
    o.q = vec2(v.position.x, v.position.y);
    o.clip = view.clip_from_world * vec4(w, 1.0);
    return o;
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let t = env.sun.w;
    let l = i.q.y;
    if how.y > 0.5 {
        // thick wet grout: a rope that frays into clots, and bursts where it hits
        let m = l * how.w;
        let sway = noise2(vec2(m * 0.5 - t * 9.0, how.z)).x * 0.16 * l;
        let x = i.q.x + sway;
        let n = noise2(vec2(x * 2.4 + how.z, m * 1.3 - t * 26.0)).x;
        let f = noise2(vec2(x * 8.0, m * 4.5 - t * 31.0)).x;
        let burst = smoothstep(how.w - 1.1, how.w, m);
        let edge = 0.10 + 0.24 * l + 0.62 * burst * burst;
        let gone = edge * (1.0 + 0.9 * n * (0.35 + l) + 0.7 * f * (0.3 + burst)) - abs(x);
        let a = saturate(gone * 9.0) * mix(0.96, 0.55, burst) * smoothstep(0.0, 0.01, l) * (1.0 - smoothstep(0.93, 1.0, l) * 0.8) * how.x;
        // round in the light, darker on its far side
        let r = clamp(x / edge, -1.0, 1.0);
        let lit = 0.62 + 0.42 * sqrt(1.0 - r * r) - 0.30 * r + 0.55 * n + 0.35 * f;
        return vec4(vec3(0.90, 0.87, 0.80) * max(lit, 0.18) * 3.6 * a, a);
    }
    // the plume swells, pinches at each shock and frays
    let flick = 0.94 + 0.12 * noise2(vec2(t * 31.0, how.z)).x;
    let d = l * 8.0 / (0.55 + 0.45 * how.x) - 0.35;
    let beat = 0.5 + 0.5 * cos(d * 6.28318);
    let fade = exp(-l * 4.2 / (0.35 + 0.65 * how.x)) * (1.0 - smoothstep(0.7, 1.0, l));
    let width = 0.34 + 0.05 * (1.0 - beat) * exp(-l * 3.0) + 0.22 * l;
    let shake = (noise2(vec2(l * 7.0 - t * 30.0, how.z * 7.0)).x + 0.5 * noise2(vec2(l * 19.0 - t * 60.0, how.z * 3.0)).x) * 0.30 * l;
    let x = (i.q.x + shake) / width;
    let fray = 0.75 + 0.6 * noise2(vec2(i.q.x * 5.0 + how.z, l * 11.0 - t * 45.0)).x * smoothstep(0.05, 0.4, l);
    let core = exp(-x * x * 10.0);
    let body = exp(-x * x * 3.2);
    let halo = exp(-i.q.x * i.q.x * 5.0) * (1.0 - smoothstep(0.7, 1.0, abs(i.q.x)));
    // each diamond is a cone of light that narrows to its shock
    let cone = fract(d + 0.5);
    let gem = smoothstep(0.0, 0.75, cone) * (1.0 - smoothstep(0.86, 1.0, cone)) * exp(-pow(i.q.x / (0.05 + 0.17 * (1.0 - cone)), 2.0)) * exp(-l * 4.5);
    var c = vec3(0.10, 0.22, 1.0) * body * fray * 3.2 + vec3(0.42, 0.52, 1.0) * core * fray * 5.0 + vec3(1.0, 0.80, 0.70) * gem * 26.0 + vec3(0.06, 0.12, 0.5) * halo * 0.5;
    // a little orange where it leaves the hot metal
    c += vec3(1.0, 0.36, 0.09) * body * exp(-l * 40.0) * 5.0;
    return vec4(c * fade * flick * how.x * smoothstep(0.0, 0.03, l + 0.012 - 0.03 * i.q.x * i.q.x), 0.0);
}
