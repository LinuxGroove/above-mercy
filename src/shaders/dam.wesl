// The dam's face: old concrete with its pours and stains, and over it what's
// happening now, from the damage map: cracks, seeping water, lime and grout.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var face_color: texture_2d<f32>;
@group(3) @binding(2) var face_sampler: sampler;
@group(3) @binding(3) var face_shape: texture_2d<f32>;
@group(3) @binding(4) var face_sun: texture_2d<f32>;
@group(3) @binding(5) var face_light: texture_2d<f32>;
@group(3) @binding(6) var sky: texture_2d<f32>;
@group(3) @binding(7) var sky_sampler: sampler;
@group(3) @binding(8) var scan_color: texture_2d_array<f32>;
@group(3) @binding(9) var scan_sampler: sampler;
@group(3) @binding(10) var scan_shape: texture_2d_array<f32>;
// how far the nearest crack is, how wide it is there and how grouted
@group(3) @binding(11) var harm: texture_2d<f32>;
@group(3) @binding(12) var soaked: texture_2d<f32>;
// when each bit of the wall goes, and how far it is from what's left
@group(3) @binding(13) var going: texture_2d<f32>;

const PHI = 1.08210414;
const RADIUS = 215.0;

struct In {
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
};
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    o.p = v.position;
    o.clip = view.clip_from_world * vec4(v.position, 1.0);
    return o;
}
fn fbm2(p: vec2<f32>, n: i32) -> f32 {
    var s = 0.0;
    var a = 0.5;
    var q = p;
    for (var i = 0; i < n; i++) {
        s += a * noise2(q).x;
        q = q * 2.03 + 11.7;
        a *= 0.5;
    }
    return s;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    // round the wall and up it, in metres
    let phi = atan2(-p.z, 260.0 - p.x);
    let m = vec2(phi * RADIUS, p.y);
    let uv = vec2(phi / (2.0 * PHI) + 0.5, (210.0 - p.y) / 224.0);
    var torn = 9.0;
    var split = 0.0;
    if env.broke.x >= 0.0 {
        let b = vec2((m.x * env.broke.y + 54.0) / 128.0, (216.0 - p.y) / 144.0);
        if all(b > vec2(0.0)) && all(b < vec2(1.0)) {
            let size = vec2<f32>(textureDimensions(going));
            let jag = vec2(noise2(m * 0.8).x + 0.4 * noise2(m * 2.9).x, noise2(m * 0.8 + 20.0).x + 0.4 * noise2(m * 2.9 + 9.0).x) * 0.7;
            let g = textureLoad(going, vec2<i32>((b + jag / vec2(128.0, 144.0)) * size), 0);
            if g.r < 0.999 && g.r * 8.0 < env.broke.x { discard; }
            // the joints open all round a block just before it goes
            let k = vec2<i32>((b + jag / vec2(128.0, 144.0)) * size);
            let near = abs(g.r - textureLoad(going, k + vec2(2, 0), 0).r) + abs(g.r - textureLoad(going, k + vec2(0, 2), 0).r);
            split = select(0.0, 1.0, near > 0.0) * smoothstep(1.1, 0.1, g.r * 8.0 - env.broke.x);
            torn = mix(9.0, textureSampleLevel(going, face_sampler, b, 0.0).g * 8.0, smoothstep(0.5, 4.0, env.broke.x));
        }
    }
    let e = 0.5;
    let u = clamp((210.0 - p.y) / 210.0, 0.0, 1.1);
    let slope = 128.0 * 1.55 * pow(max(u, 1e-4), 0.55) / 210.0;
    // out of the wall, along it and up it
    let ng = normalize(vec3(cos(phi), slope, sin(phi)));
    let tu = vec3(sin(phi), 0.0, -cos(phi));
    let tv = cross(ng, tu);
    let dist = length(view.world_position.xyz - p);
    let old = textureSample(face_color, face_sampler, uv).rgb;
    var c = old * old;
    let sh = textureSample(face_shape, face_sampler, uv).rgb;
    var g = vec2(sh.x - 0.5, sh.y - 0.5) / 1.2 * 1.4;
    var rough = sh.z;
    // the concrete close up, at two sizes so it never repeats plainly
    let q1 = m / 5.42;
    let q2 = vec2(m.x, -m.y) / 1.9 + 0.37;
    let d1 = textureSample(scan_color, scan_sampler, vec2(q1.x, -q1.y), 6).rgb;
    let d2 = textureSample(scan_color, scan_sampler, q2, 5).rgb;
    let s1 = textureSample(scan_shape, scan_sampler, vec2(q1.x, -q1.y), 6);
    let s2 = textureSample(scan_shape, scan_sampler, q2, 1);
    let k1 = dot(d1 * d1, vec3(0.6667));
    let k2 = dot(d2 * d2, vec3(0.6667));
    c *= mix(1.0, k1, 0.35) * mix(1.0, k2, 0.3);
    g -= (s1.xy * 2.0 - 1.0) * vec2(1.0, 1.0) * 0.16 + (s2.xy * 2.0 - 1.0) * 0.12;
    var hollow = mix(0.86, 1.0, s2.z);

    // ---- what's gone wrong
    let h = textureSample(harm, face_sampler, uv);
    let wander = vec2(fbm2(m * 1.7, 3), fbm2(m * 1.7 + 31.0, 3));
    let fine = fbm2(m * 7.0, 3);
    var away = h.r * 2.0;
    let wide = h.g * 0.8;
    let wet0 = textureSample(soaked, face_sampler, uv).r;
    let grout = h.b;
    // the map is coarse; its edge is broken up finer than it can hold
    away += (wander.x * 0.16 + fine * 0.05) * smoothstep(0.0, 0.05, wide);
    let px = max(fwidth(m.x), fwidth(m.y));
    let crack = (1.0 - smoothstep(wide * 0.5 - px * 0.6, wide * 0.5 + px * 0.9, away)) * smoothstep(0.004, 0.02, wide) * saturate(wide * 1.8 / px + 0.42);
    let chipped = (1.0 - smoothstep(wide * 0.9, wide * 0.9 + 0.25 + wide, away + fine * 0.3)) * smoothstep(0.03, 0.15, wide);
    c = mix(c, vec3(0.50, 0.47, 0.42) * (0.75 + fine * 0.6), chipped * 0.55);
    g += normalize(vec2(dpdx(away) , dpdy(away)) + 1e-6) * chipped * 0.0;
    hollow *= 1.0 - chipped * 0.25;
    // water: dark where it soaks in, bright where it runs in sheets
    // It never runs straight: threads part and meet again round the rough of
    // the wall, and thicker waves of it roll down over them.
    let bend = (fbm2(vec2(m.x * 0.35, m.y * 0.05), 2) * 2.0 + fbm2(vec2(m.x * 1.1, m.y * 0.30) + 40.0, 3) * 0.75);
    let fine_bend = fbm2(vec2(m.x * 3.4, m.y * 1.1) + 70.0, 2) * 0.16;
    let down = m.y + env.sun.w * 5.5;
    let r1 = noise2(vec2((m.x + bend) * 0.8, down * 0.045));
    let r2 = noise2(vec2((m.x + bend) * 2.3, down * 0.13 + 3.0));
    let r3 = noise2(vec2((m.x + bend + fine_bend) * 6.1, down * 0.42 + 7.0));
    let r4 = noise2(vec2((m.x + bend + fine_bend) * 15.0, down * 1.3 + 11.0));
    let roll = noise2(vec2(m.x * 0.7 + bend * 0.6, down * 0.75 + fbm2(vec2(m.x * 1.9, down * 0.2), 2) * 1.8));
    // the finest runs only where the picture can hold them
    let f3 = 1.0 - smoothstep(0.05, 0.14, px);
    let f4 = 1.0 - smoothstep(0.02, 0.06, px);
    let sheet = r1.x * 0.8 + r2.x * 0.55 + r3.x * 0.45 * f3 + r4.x * 0.35 * f4 + roll.x * 0.55;
    let wet = smoothstep(0.08, 0.50, wet0 * (1.0 + 0.8 * r1.x + 0.6 * noise2(vec2(m.x * 1.4, m.y * 0.012)).x));
    let foam = smoothstep(0.15, 1.05, sheet * 1.1 + wet0 * 1.25 - 0.50) * smoothstep(0.25, 0.8, wet0);
    c *= 1.0 - wet * vec3(0.50, 0.49, 0.45);
    rough = mix(rough, 0.26 - 0.08 * f4, wet * 0.9);
    let lean = r1.y * 0.8 * 0.05 + r2.y * 2.3 * 0.022 + r3.y * 6.1 * 0.010 * f3 + r4.y * 15.0 * 0.005 * f4;
    let tip = roll.z * 0.75 * 0.10 * f3;
    g = mix(g, g * 0.45 + vec2(lean, tip), wet);
    c = mix(c, vec3(0.74, 0.77, 0.79), foam * 0.72);
    rough = mix(rough, 0.55, foam);
    // the grime and damp that gather round a crack
    c *= 1.0 - (0.42 * exp(-away * 1.5) + 0.25 * exp(-away * 6.0)) * smoothstep(0.01, 0.10, wide);
    // fresh concrete where the edge has come away, and the spray on it
    let raw = 1.0 - smoothstep(0.3, 1.6, torn + wander.x * 2.0 + fine);
    c = mix(c, vec3(0.40, 0.37, 0.32) * (0.7 + fine * 0.8), raw * 0.8);
    c *= 1.0 - 0.45 * (1.0 - smoothstep(1.0, 8.0, torn + wander.y * 5.0));
    c *= 1.0 - 0.9 * split;
    // the crack itself
    c *= 1.0 - 0.97 * crack;
    hollow *= 1.0 - 0.9 * crack;
    // fresh grout, pale and smooth, squeezed out of the crack
    if grout > 0.01 {
        let bead = 1.0 - smoothstep(0.10 + wide * 0.6, 0.30 + wide * 0.8, away + wander.y * 0.12);
        let cover = bead * smoothstep(0.1, 0.5, grout);
        c = mix(c, vec3(0.60, 0.585, 0.55) * (0.9 + 0.3 * fine), cover);
        rough = mix(rough, 0.38, cover);
        hollow = mix(hollow, 1.0, cover);
        g = mix(g, vec2(wander.x, wander.y) * 0.5, cover);
    }

    var s: Surface;
    s.p = p;
    s.ng = ng;
    s.n = normalize(ng - tu * g.x - tv * g.y);
    s.albedo = c;
    s.rough = clamp(rough, 0.08, 1.0);
    s.metal = 0.0;
    s.sun = textureSample(face_sun, face_sampler, uv).r;
    let l = textureSample(face_light, face_sampler, uv);
    s.ambient = l.rgb * l.rgb * 32.0;
    s.ao = l.a;
    s.bent = normalize(ng + vec3(0.0, 0.35, 0.0));
    s.hollow = hollow;
    return vec4(shade(env, sky, sky_sampler, s, view.world_position.xyz), 0.0);
}
