// The dam's own concrete, broken: the blocks that come out of the wall, and
// the torn section left standing.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var sky: texture_2d<f32>;
@group(3) @binding(2) var sky_sampler: sampler;
@group(3) @binding(3) var panel_color: texture_2d_array<f32>;
@group(3) @binding(4) var panel_sampler: sampler;
@group(3) @binding(5) var panel_shape: texture_2d_array<f32>;
@group(3) @binding(6) var sun_map: texture_3d<f32>;
@group(3) @binding(7) var light_map: texture_3d<f32>;
@group(3) @binding(8) var smp: sampler;
@group(3) @binding(9) var wall: texture_2d<f32>;
@group(3) @binding(10) var wall_light: texture_2d<f32>;

// half the angle the wall's picture takes in
const PHI = 1.08210414;
struct In {
    // round the wall, up it, and how far in from its face
    @location(0) position: vec3<f32>,
    // the middle of its block, and when that lets go (never for the section)
    @location(1) middle: vec4<f32>,
    // its own number, how rough it breaks, whether this was the wall's face, and
    // how far out from its middle
    @location(2) more: vec4<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    // where it was in the wall, so its marks stay on it
    @location(1) q: vec3<f32>,
    @location(2) face: f32,
    // how long it has been loose
    @location(3) @interpolate(flat) fell: f32,
};
fn at(m: vec3<f32>) -> vec3<f32> {
    return place(env, m.x, m.y, 260.0 - deep(m.y) + m.z);
}
fn rough(q: vec3<f32>) -> vec3<f32> {
    return vec3(noise3(q), noise3(q + 31.7), noise3(q + 71.3)) - 0.5;
}
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let rest = at(v.position);
    var p = rest;
    o.q = v.position;
    o.face = v.more.z;
    o.fell = 0.0;
    // (never after the wall has opened, whichever way the last digit rounds)
    let a = env.broke.x - v.middle.w + 0.001;
    if env.broke.x < 0.0 {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    if v.middle.w > -1.0 {
        if a <= 0.0 {
            o.clip = vec4(0.0, 0.0, -1.0, 1.0);
            return o;
        }
        o.fell = a;
        var s = u32(v.more.x);
        let c = at(v.middle.xyz);
        var off = rest - c;
        // it loses its corners as it goes
        let torn = smoothstep(0.0, 0.7, a);
        let size = v.more.y;
        off *= 1.0 - torn * (0.12 + 0.68 * sqrt(rnd(&s)));
        // (what was the wall's face stays flat, only its edges go: pushed in and
        // out all over, it looks like crumpled paper)
        let phi = v.middle.x * env.broke.y / 215.0;
        let out_ = vec3(cos(phi), 0.0, sin(phi));
        var bent = (rough(v.position / (size * 0.42) + v.more.x) + rough(v.position / (size * 0.16) + v.more.x) * 0.4) * size * 0.42 * torn;
        bent = mix(bent, (bent - out_ * dot(bent, out_)) * step(0.95, v.more.w), v.more.z);
        off += bent;
        // turning slowly: these are the size of houses
        let axis = normalize(vec3(rnd(&s) - 0.5, rnd(&s) - 0.5, rnd(&s) - 0.5) + 1e-3);
        let turn = a * a / (a + 0.8) * (0.25 + 1.5 * rnd(&s) * rnd(&s)) * 2.2 / max(size * 0.22, 0.8);
        off = off * cos(turn) + cross(axis, off) * sin(turn) + axis * dot(axis, off) * (1.0 - cos(turn));
        let side = vec3(-out_.z, 0.0, out_.x);
        let go = out_ * (9.0 + 24.0 * rnd(&s) * (0.4 + 0.6 * rnd(&s))) + side * (rnd(&s) - 0.5) * 9.0 + vec3(0.0, (rnd(&s) - 0.35) * 11.0, 0.0);
        // the water gets hold of it over the first half second
        let push = a - 0.45 * (1.0 - exp(-a / 0.45));
        p = c + off + go * push - vec3(0.0, 4.9 * a * a, 0.0);
        if c.y - 4.9 * a * a + go.y * push < -25.0 {
            o.clip = vec4(0.0, 0.0, -1.0, 1.0);
            return o;
        }
    }
    o.p = p;
    o.clip = view.clip_from_world * vec4(p, 1.0);
    return o;
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    let eye = view.world_position.xyz;
    var ng = normalize(cross(dpdy(p), dpdx(p)));
    if dot(ng, eye - p) < 0.0 { ng = -ng; }
    // what the wall is inside, stones in gray paste, laid on from whichever
    // side of the block this is
    let px_ = dpdx(i.q);
    let py_ = dpdy(i.q);
    let side = abs(cross(px_, py_));
    var iq = i.q.zy;
    if side.y > max(side.x, side.z) { iq = i.q.xz; }
    if side.z > max(side.x, side.y) { iq = i.q.xy; }
    iq = iq / vec2(12.2, 6.1);
    let in_c = textureSample(panel_color, panel_sampler, iq, 3).rgb;
    let in_s = textureSample(panel_shape, panel_sampler, iq, 3).rgb;
    let n1 = noise3(i.q * 0.55);
    let n2 = noise3(i.q * 2.6);
    var c = mix(vec3(0.400, 0.392, 0.378), vec3(0.560, 0.550, 0.525), smoothstep(0.25, 0.75, n1 * 0.6 + n2 * 0.4)) * in_c * in_c * 2.0;
    // and its old face, the very panels dam.wesl has it in
    let old = smoothstep(0.9, 0.995, i.face);
    let uv = vec2(i.q.x * env.broke.y / 215.0 / (2.0 * PHI) + 0.5, (210.0 - i.q.y) / 224.0);
    let was = textureSample(wall, smp, uv).rgb;
    let grid = vec2(i.q.x * env.broke.y, i.q.y) / vec2(15.2, 7.62);
    let cell = floor(grid);
    let roll_ = pcg(bitcast<u32>(i32(cell.x) * 71 + i32(cell.y) * 1013 + 9001));
    let turned_ = select(1.0, -1.0, (roll_ & 256u) > 0u);
    let gat = vec2(grid.x * turned_, -grid.y);
    let gx = vec2(px_.x, px_.y) / vec2(15.2, 7.62);
    let gy = vec2(py_.x, py_.y) / vec2(15.2, 7.62);
    let d1 = textureSampleGrad(panel_color, panel_sampler, gat, roll_ % 3u, gx, gy).rgb;
    let s1 = textureSampleGrad(panel_shape, panel_sampler, gat, roll_ % 3u, gx, gy).rgb;
    c = mix(c, was * was * d1 * d1 * 2.0, old);
    // wet from the lake
    let wet = 0.45 * (1.0 - old);
    c *= 1.0 - wet * 0.4;
    var s: Surface;
    s.p = p;
    s.ng = ng;
    let t = normalize(cross(ng, vec3(0.13, 0.97, 0.21)));
    let g = mix((in_s.xy - 0.5) * 2.5, (s1.xy - 0.5) * 2.5 * vec2(turned_, 1.0), old);
    s.n = normalize(ng + t * g.x + cross(t, ng) * g.y);
    // it breaks round its stones and never in clean planes: lumps and hollows
    // from a metre or two down, as far as they can be seen
    let wide = max(length(dpdx(p)), length(dpdy(p)));
    var high = 0.0;
    var size = 1.9;
    var a_ = 0.62;
    for (var k = 0; k < 4; k++) {
        if wide > size * 0.45 { break; }
        high += (abs(noise3(i.q / size + f32(k) * 17.0) * 2.0 - 1.0) - 0.3) * a_ * (1.0 - smoothstep(0.2, 0.45, wide / size));
        size *= 0.46;
        a_ *= 0.52;
    }
    let hollow_ = saturate(0.72 + high * 1.1);
    high *= 1.0 - 0.93 * old;
    let dx = dpdx(p);
    let dy = dpdy(p);
    let r1 = cross(dy, s.n);
    let r2 = cross(s.n, dx);
    let det = dot(dx, r1);
    let slope = sign(det) * (dpdx(high) * r1 + dpdy(high) * r2);
    s.n = normalize(abs(det) * s.n - slope * 0.9);
    if dot(s.n, eye - p) < 0.0 { s.n = normalize(s.n + ng); }
    s.albedo = c;
    s.rough = mix(0.8, 0.4, wet);
    s.metal = 0.0;
    let q = (outside(env, p) - env.grid.xyz) / env.grid.w / env.cells.xyz;
    s.sun = textureSampleLevel(sun_map, smp, q, 0.0).r;
    // the light there is the mean from all round; more of it comes from above
    s.ambient = textureSampleLevel(light_map, smp, q, 0.0).rgb * PI * (0.72 + 0.5 * ng.y);
    let l = textureSampleLevel(wall_light, smp, uv, 0.0).rgb;
    s.ambient = mix(l * l * 32.0, s.ambient, saturate(i.fell * 1.5 + 1.0 - old));
    s.ao = 0.75;
    s.bent = normalize(ng + vec3(0.0, 0.5, 0.0));
    s.hollow = mix(mix(0.62, 1.0, in_s.z) * mix(0.75, 1.0, n2), s1.z, old);
    s.hollow *= mix(hollow_, 1.0, old);
    s.albedo *= mix(0.55 + 0.6 * hollow_, 1.0, old);
    if i.fell <= 0.0 { s.hollow *= 0.7; }
    return vec4(shade(env, sky, sky_sampler, s, eye), saturate(i.fell) * 0.8);
}
