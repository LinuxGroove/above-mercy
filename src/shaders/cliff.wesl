// Photo-scanned rock, lit by what was traced where each piece stands.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var color: texture_2d<f32>;
@group(3) @binding(2) var color_sampler: sampler;
// which way it leans, how rough, and how open to the light
@group(3) @binding(3) var shape: texture_2d<f32>;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
// each piece's colour, and where its corners' light starts
@group(3) @binding(6) var pieces: texture_2d<f32>;
@group(3) @binding(7) var light: texture_2d<f32>;
@group(3) @binding(8) var sun: texture_2d<f32>;
@group(3) @binding(9) var scan_color: texture_2d_array<f32>;
@group(3) @binding(10) var scan_sampler: sampler;
@group(3) @binding(11) var scan_shape: texture_2d_array<f32>;
// its middling colour, and how many metres its picture covers
@group(3) @binding(12) var<uniform> middling: vec4<f32>;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) normal: vec4<f32>,
    @location(3) along: vec4<f32>,
    @location(4) nearest: vec4<u32>,
    @location(5) shares: vec4<f32>,
};
struct Out {
    @builtin(position) @invariant clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) n: vec3<f32>,
    @location(3) along: vec4<f32>,
    @location(4) light: vec4<f32>,
    @location(5) bent: vec4<f32>,
    @location(6) @interpolate(flat) color: vec3<f32>,
    @location(7) @interpolate(flat) size: f32,
};

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = mesh_functions::get_world_from_local(v.instance);
    let turn = mat3x3(m[0].xyz, m[1].xyz, m[2].xyz);
    o.size = length(turn[0]);
    o.p = (m * vec4(v.position, 1.0)).xyz;
    o.clip = view.clip_from_world * vec4(o.p, 1.0);
    o.uv = v.uv;
    o.n = turn * v.normal.xyz / o.size;
    o.along = vec4(turn * v.along.xyz / o.size, v.along.w);
    let piece = textureLoad(pieces, vec2(i32(mesh_functions::get_tag(v.instance)), 0), 0);
    o.color = piece.rgb;
    var l = vec4(0.0);
    var b = vec4(0.0);
    for (var k = 0; k < 3; k++) {
        let at = u32(piece.w) + v.nearest[k];
        let q = vec2<i32>(vec2(at & 4095u, at >> 12u));
        let t = textureLoad(light, q, 0);
        l += v.shares[k] * vec4(t.rgb * t.rgb, t.a);
        b += v.shares[k] * textureLoad(sun, q, 0);
    }
    o.light = l;
    o.bent = vec4(b.x, b.yzw * 2.0 - 1.0);
    return o;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let ng = normalize(i.n);
    let dist = length(view.world_position.xyz - i.p);
    var look = textureSample(color, color_sampler, i.uv).rgb;
    let s1 = textureSample(shape, color_sampler, i.uv);
    var t = s1.xy * 2.0 - 1.0;
    var c = look * i.color;
    var hollow = s1.w;
    // the sides it was given have no picture of their own
    let bare = smoothstep(0.95, 0.7, abs(i.along.w));
    var knock = vec3(0.0);
    if bare > 0.0 {
        var w = pow(abs(ng), vec3(4.0));
        w /= w.x + w.y + w.z;
        let big = wrap(i.p, ng, w, 2, 9.0, dpdx(i.p), dpdy(i.p));
        let small = wrap(i.p.zxy, ng.zxy, w.zxy, 0, 2.7, dpdx(i.p.zxy), dpdy(i.p.zxy));
        let k = big.color * small.color * 4.0;
        look = mix(look, middling.rgb * mix(vec3(dot(k, vec3(0.3333))), k, 0.4), bare);
        c = look * i.color;
        t *= 1.0 - bare;
        hollow = mix(hollow, smoothstep(0.1, 0.6, big.height), bare);
        knock = (big.n * 1.3 + small.n.yzx * 0.7) * bare;
    }
    // its picture is stretched over a bigger rock than it was taken of, so
    // up close another goes over it at its real size
    let fine = (1.0 - smoothstep(14.0, 70.0, dist)) * (1.0 - bare);
    let q = i.uv * middling.w * i.size / 2.7;
    let dx = dpdx(q);
    let dy = dpdy(q);
    if fine > 0.0 {
        let d = textureSampleGrad(scan_color, scan_sampler, q, 0, dx, dy).rgb;
        let s = textureSampleGrad(scan_shape, scan_sampler, q, 0, dx, dy);
        let k = d * d * 2.0;
        c *= mix(vec3(1.0), mix(vec3(dot(k, vec3(0.3333))), k, 0.4), 0.55 * fine);
        t += (s.xy * 2.0 - 1.0) * 0.75 * fine;
        hollow *= mix(1.0, smoothstep(-0.1, 0.55, s.z), 0.6 * fine);
    }
    let tu = normalize(i.along.xyz - ng * dot(i.along.xyz, ng));
    let tv = cross(ng, tu) * sign(i.along.w);
    let n = normalize(ng * sqrt(max(1.0 - dot(t, t), 0.05)) + tu * t.x + tv * t.y + knock);
    // dust and grit lie on what's level
    let dusty = smoothstep(0.55, 0.85, n.y + 0.35 * (noise3(i.p / 2.3) - 0.5)) * smoothstep(0.5, 0.75, ng.y);
    c = mix(c, vec3(0.255, 0.195, 0.128) * (0.6 + 0.8 * look.g / 0.25 * 0.5), dusty * 0.7);

    var s: Surface;
    s.p = i.p;
    s.ng = ng;
    s.n = n;
    s.albedo = c;
    s.rough = clamp(s1.z * 0.4 + 0.55, 0.5, 1.0);
    s.metal = 0.0;
    s.sun = i.bent.x * smoothstep(0.05, 0.55, hollow);
    s.ambient = i.light.rgb * 32.0;
    s.ao = i.light.a;
    s.bent = normalize(i.bent.yzw + ng * 0.01);
    s.hollow = hollow;
    return vec4(shade(env, sky, sky_sampler, s, view.world_position.xyz), 0.0);
}
