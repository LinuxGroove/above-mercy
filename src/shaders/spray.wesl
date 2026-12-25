// Falling water: ropes of it that tear as they go, loose drops, and the
// spray that hangs back. Every quad works its own place out from its number.
struct Air {
    clip_to_dir: mat4x4<f32>,
    eye: vec4<f32>,
    haze: vec4<f32>,
    far: vec4<f32>,
    to_clip: mat4x4<f32>,
    // the frame's size, and how long the shutter is open
    frame: vec4<f32>,
};
@group(0) @binding(0) var<uniform> env: Env;
@group(0) @binding(1) var<uniform> air: Air;
@group(0) @binding(2) var<storage, read> leaks: array<Leak>;
@group(0) @binding(3) var smp: sampler;
@group(0) @binding(4) var sun_map: texture_3d<f32>;
@group(0) @binding(5) var light_map: texture_3d<f32>;
@group(0) @binding(6) var mist: texture_3d<f32>;
@group(0) @binding(7) var fog: texture_3d<f32>;
@group(0) @binding(8) var depth: texture_depth_2d;

@group(0) @binding(9) var drops: texture_2d_array<f32>;
@group(0) @binding(10) var drops_sampler: sampler;

const PER = 7u;
const LIFE = 7.5;

struct Out {
    @builtin(position) clip: vec4<f32>,
    // where on its picture, strength, and which picture (none for haze)
    @location(0) q: vec4<f32>,
    @location(1) color: vec3<f32>,
    @location(2) @interpolate(flat) seed: vec2<f32>,
    @location(3) away: f32,
    // how much the light and dark in it shows: more up close
    @location(4) deep: f32,
};
fn gauss(s: ptr<function, u32>) -> f32 {
    return (rnd(s) + rnd(s) + rnd(s) + rnd(s) - 2.0) * 1.7;
}
@vertex
fn vertex(@builtin(vertex_index) vi: u32, @builtin(instance_index) li: u32) -> Out {
    var o: Out;
    let l = leaks[li];
    let quad = vi / 4u;
    let corner = vec2(f32(vi & 1u) * 2.0 - 1.0, f32((vi >> 1u) & 1u) * 2.0 - 1.0);
    let strand = quad / PER;
    let t = env.sun.w;
    // each strand leaves, falls and leaves again as another
    var s0 = pcg(strand * 7919u + u32(l.more.y));
    let phase = t / LIFE + rnd(&s0);
    let turn = floor(phase);
    let left = t - fract(phase) * LIFE;
    var s = pcg(strand * 104729u + u32(l.more.y) * 31u + u32(i32(turn) + 4096) * 65537u);
    let kind = rnd(&s);
    let m = l.mouths[u32(rnd(&s) * 11.99)].xyz + vec3(gauss(&s), gauss(&s), gauss(&s)) * 0.14;
    let strong = exp(gauss(&s) * 0.13);
    var v0 = l.out.xyz * l.out.w * strong + vec3(gauss(&s) * 0.04, gauss(&s) * 0.05, gauss(&s) * 0.05) * l.out.w;
    // it comes in surges
    let surge = noise2(vec2(left * 0.55, l.more.y)).x + 0.6 * noise2(vec2(left * 1.9, l.more.y + 9.0)).x;
    v0 *= 1.0 + 0.14 * surge;
    let hangs = kind > 0.84;
    let loose = kind > 0.52 && !hangs;
    var drag = 0.03 + 0.10 * rnd(&s);
    if loose { drag = 0.10 + 0.45 * rnd(&s) * rnd(&s); }
    if hangs { drag = 0.28 + 0.65 * rnd(&s); }
    let spell = select(0.34, 0.9, loose) * (0.4 + 1.4 * rnd(&s));
    var d = pcg(quad * 2654435u + u32(i32(turn) + 4096) * 9973u + u32(l.more.y));
    var a = t - left + (rnd(&d) - 0.5) * spell;
    if a <= 0.01 || a > min(LIFE, l.more.x) {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    // water that left together falls together: thick ropes and thin places
    // between them, further apart the longer it has fallen
    let side0 = normalize(vec3(-l.out.z, 0.0, l.out.x));
    let across = dot(v0 - l.out.xyz * l.out.w, side0) / l.out.w * 26.0 + dot(m - l.at.xyz, side0) * 0.5;
    let when = t - a + dot(v0, l.out.xyz) / l.out.w * 0.35;
    let rope = noise2(vec2(across, when * 1.7 + l.more.y)).x + 0.6 * noise2(vec2(across * 2.7 + 5.0, when * 4.6 + l.more.y)).x;
    let tear = smoothstep(0.3, 3.2, a);
    drag *= 0.8 + 0.5 * rnd(&d);
    v0 += vec3(gauss(&d), gauss(&d), gauss(&d)) * select(0.16, 0.8, loose);
    let end = vec3(1.2, -9.8 / drag, -0.7);
    let k = exp(-drag * a);
    var p = m + end * a + (v0 - end) * (1.0 - k) / drag;
    var v = end + (v0 - end) * k;
    // the air it falls through isn't still
    let shake = a * saturate(drag * 1.4 + 0.06) * 1.8;
    let q = p / 8.0 + vec3(0.0, t * 0.15, 0.0);
    p += (vec3(noise3(q), noise3(q + 31.0), noise3(q + 57.0)) - 0.5) * 2.0 * shake;
    let q2 = p / 2.3;
    p += (vec3(noise3(q2), noise3(q2 + 31.0), noise3(q2 + 57.0)) - 0.5) * 0.5 * shake;
    // off the wall when it falls back on it
    let w = off_wall(p);
    if w.w < 0.3 {
        p += w.xyz * (0.3 + rnd(&d) * 0.3 - w.w);
        v = mix(v, vec3(0.0, -9.0, 0.0), 0.5);
    }
    if p.y < -8.5 {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    var wide = (0.14 + 0.30 * rnd(&d) * rnd(&d)) * (0.6 + 0.6 * l.at.w) + 0.055 * a;
    var much = 0.95;
    var layer = clamp(floor(a * 2.0 + rnd(&d) * 4.0 - 0.5), 0.0, 9.0);
    if loose {
        wide = 0.30 + 0.4 * rnd(&d) + 0.12 * a;
        layer = 10.0 + floor(rnd(&d) * 5.99);
        much = 0.9;
    }
    if hangs {
        wide = 0.3 + 0.45 * a;
        much = 0.085 * exp(-a * 0.12) * smoothstep(0.4, 4.5, a);
        layer = -1.0;
    }
    if !hangs { much *= mix(1.0, 0.5, smoothstep(1.5, 5.5, a)); }
    if !hangs { much *= mix(1.0, smoothstep(-0.32, 0.30, rope), 0.35 + 0.6 * tear); }
    much *= saturate(1.0 + 1.3 * surge) * smoothstep(0.0, 0.5, l.at.w * 3.0);
    much *= 1.0 - smoothstep(LIFE * 0.85, LIFE, a);
    // soft puffs right in front of the eye only smear the picture
    if hangs { much *= mix(0.25, 1.0, smoothstep(12.0, 70.0, distance(p, air.eye.xyz))); }
    // turned to the eye and stretched by the shutter
    let to = p - air.eye.xyz;
    let dist = length(to);
    let see = to / dist;
    let streak = v * air.frame.z;
    let flat_ = streak - see * dot(streak, see);
    let ln = max(length(flat_), 1e-4);
    let along = flat_ / ln;
    let side = cross(see, along);
    // never thinner than a pixel, only fainter
    let px = dist * air.frame.w;
    let half = max(wide, px);
    much *= min(1.0, wide / half);
    let long = ln * 0.5 + half * select(select(2.4, 1.3, loose), 1.0, hangs);
    let c = p + side * corner.x * half + along * corner.y * long;
    o.clip = air.to_clip * vec4(c, 1.0);
    o.q = vec4(corner.x * select(-1.0, 1.0, rnd(&d) > 0.5), corner.y, much, layer);
    o.seed = vec2(rnd(&d), long / half);
    o.away = dist;
    o.deep = 1.0 - smoothstep(18.0, 110.0, dist);
    // its light: sun through the mist and the rest of the fall, sky all round
    let g = (p - env.grid.xyz) / env.grid.w / env.cells.xyz;
    let vis = textureSampleLevel(sun_map, smp, g, 0.0).r;
    let amb = textureSampleLevel(light_map, smp, g, 0.0).rgb;
    var od = textureSampleLevel(mist, smp, (p - vec3(-20.0, -12.0, -210.0)) / vec3(440.0, 250.0, 420.0), 0.0).g;
    let fall = sqrt(2.0 * max(l.at.y - p.y, 0.0) / 9.8);
    let mid = l.at.xz + l.out.xz * l.out.w * fall * 0.93;
    let body = 0.7 + 0.07 * (l.at.y - p.y);
    od += 1.5 * l.at.w * saturate(0.55 - dot(p.xz - mid, env.sun.xz) / body) * exp(-a * 0.12);
    let cs = dot(see, env.sun.xyz);
    let ph = hg(cs, 0.82) * 0.5 + hg(cs, 0.1) * 0.5;
    let e = vis * (exp(-od) * ph * 1.5 + exp(-od * 0.3) * 0.075 + exp(-od * 0.07) * 0.03);
    // white water gives back nearly all of it
    let lump = select(0.62 + 0.75 * smoothstep(-0.55, 0.65, rope), 0.95, hangs);
    o.color = (env.sun_color.rgb * e * 1.9 + amb * 2.0 * (0.5 + 0.5 * exp(-od * 0.18)) * (1.0 - 0.3 * vis)) * lump;
    // and the air between
    let uv = vec2(o.clip.x, -o.clip.y) / o.clip.w * 0.5 + 0.5;
    let z = dot(to, normalize(air.clip_to_dir[2].xyz));
    let sl = pow(saturate(z / air.far.x), 1.0 / 2.6);
    let f = textureSampleLevel(fog, smp, vec3(uv, sl - 0.5 / 96.0), 0.0);
    o.color = o.color * f.a + f.rgb;
    return o;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    var a = i.q.z;
    var c = i.color;
    if i.q.w < 0.0 {
        let r = saturate(1.0 - dot(i.q.xy, i.q.xy));
        let at = i.q.xy * vec2(1.0, i.seed.y) + i.seed.x * 97.0;
        let n = noise2(at * 1.6).x + 0.6 * noise2(at * 4.3).x;
        a *= r * r * smoothstep(-0.35, 0.65, n) * 1.5;
    } else {
        let w = textureSample(drops, drops_sampler, i.q.xy * 0.5 + 0.5, i32(i.q.w + 0.5));
        a *= w.r;
        // light gets lost in the thick of it and gathers in the thin
        c *= mix(0.50 + 0.72 * w.g, 0.30 + 0.98 * w.g, i.deep);
    }
    // softened where it meets anything solid
    let z0 = textureLoad(depth, vec2<i32>(i.clip.xy), 0);
    let gap = air.far.y / max(z0, 1e-9) - air.far.y / i.clip.z;
    a *= saturate(gap * 2.0 + 0.1);
    a = min(a, 0.95);
    return vec4(c * a, a);
}
