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
// the front of the flood, as torrent.wesl has it
@group(0) @binding(11) var shape: texture_3d<f32>;
@group(0) @binding(12) var churn: texture_3d<f32>;
@group(0) @binding(13) var shape_sampler: sampler;

const PER = 7u;
const LIFE = 7.5;

struct Out {
    @builtin(position) clip: vec4<f32>,
    // where on its picture, strength, and which picture (none for haze)
    @location(0) q: vec4<f32>,
    // its light from the sky and the air between, and from the sun
    @location(1) color: vec3<f32>,
    @location(2) @interpolate(flat) seed: vec2<f32>,
    @location(3) away: f32,
    // how much the light and dark in it shows: more up close
    @location(4) deep: f32,
    @location(5) sun: vec3<f32>,
};
fn gauss(s: ptr<function, u32>) -> f32 {
    return (rnd(s) + rnd(s) + rnd(s) + rnd(s) - 2.0) * 1.7;
}
// the lake coming through: its thick, its ragged ends, and what it throws up
// off the canyon floor
struct Start {
    p: vec3<f32>,
    v: vec3<f32>,
    // how much of it goes together, which is what shows its shape
    thick: f32,
    // how long it goes on under the smooth water before it shows
    late: f32,
    here: bool,
};
fn lake_through(kind: f32, s: ptr<function, u32>, a: f32) -> Start {
    var o: Start;
    o.here = false;
    o.thick = 0.0;
    o.late = 0.0;
    let left = env.broke.x - a;
    if left < 0.0 { return o; }
    if kind > 3.5 {
        // off the front going down the valley: from wherever the water is torn,
        // going the way it goes there
        if left < 7.0 { return o; }
        let low_ = kind > 4.5;
        var z = mix(-250.0, 250.0, rnd(s));
        if rnd(s) < 0.6 { z = -96.0 + gauss(s) * 36.0; }
        let a = select(-2.0 + 50.0 * rnd(s), -6.0 + 16.0 * rnd(s), low_);
        let at = vec3((z + 96.0) / FRONT_WIDE + 0.5, (a - FRONT_FROM) / FRONT_TALL, left / FRONT_LONG);
        let c = textureSampleLevel(churn, shape_sampler, at, 0.0);
        if c.a < 0.9 { return o; }
        let h = textureSampleLevel(shape, shape_sampler, at, 0.0).r;
        let q = vec3(z, left * 9.0, a) / 2.6;
        let torn = smoothstep(0.32, 0.95, c.r + 0.5 * (noise3(q) - 0.5));
        if torn < 0.04 { return o; }
        let hard = rnd(s);
        let go = vec3(c.g * 40.0 + 8.0, c.b * 40.0 - 20.0, 0.0);
        o.p = front_at(left, front_x(left), z, a, h + 0.2);
        o.v = go + vec3(FRONT_OUT * (0.5 + 5.5 * hard * hard), 0.0) + vec3(gauss(s) * 1.6, 0.8 + abs(gauss(s)) * 2.2, gauss(s) * 2.2);
        o.thick = torn;
        o.here = true;
        return o;
    }
    if kind > 2.5 {
        let x = 60.0 - 38.0 * log(max(rnd(s) * rnd(s), 1e-4)) * 0.9;
        let z = 5.0 * env.broke.y + gauss(s) * 30.0;
        if left < 3.6 + max(x - 100.0, 0.0) / 34.0 { return o; }
        let cl = saturate((noise3(vec3(x / 22.0, z / 22.0, left * 0.45)) - 0.36) * 2.4);
        let far = (x - 110.0) / 110.0;
        o.p = vec3(x, 14.0, z);
        o.v = vec3(7.0 + gauss(s) * 7.0 + cl * 10.0, abs(4.0 + gauss(s) * 8.0) + cl * 48.0 * exp(-far * far), gauss(s) * 6.0);
        o.thick = cl;
        o.here = true;
        return o;
    }
    var w = mix(-48.0, 66.5, rnd(s));
    if kind > 1.5 { w = select(66.0 - abs(gauss(s)) * 4.0, -48.0 + abs(gauss(s)) * 4.0, rnd(s) > 0.5); }
    let b = brim(w, left);
    if b.y - b.x < 1.5 { return o; }
    let low = rnd(s);
    let y = b.y - pow(low, 1.8) * min(b.y - b.x, 60.0) * 0.8;
    let hard = rnd(s) > 0.75;
    let sp = 23.0 * (1.0 + 0.44 * noise2(vec2(w / 16.0, left * 0.25)).x) * exp(gauss(s) * 0.10) * select(1.05, 1.24, hard) * (1.0 + 0.7 * exp(-left / 0.8));
    let phi = w * env.broke.y / 215.0;
    let out_ = vec3(cos(phi), 0.0, sin(phi));
    let side = vec3(-out_.z, 0.0, out_.x);
    let q = vec3(w / 9.0, left * 0.95, low * 2.0);
    let cl = vec3(noise3(q), noise3(q + 37.0), noise3(q + 71.0)) * 2.0 - 1.0 + 0.6 * (vec3(noise3(q * 2.3), noise3(q * 2.3 + 37.0), noise3(q * 2.3 + 71.0)) * 2.0 - 1.0);
    let kick = select(select(7.0, 13.0, hard), 10.0, kind > 1.5);
    o.p = place(env, w, y - 0.8, 260.0);
    o.v = out_ * sp + side * w * 0.12 * env.broke.y + cl * kick + vec3(gauss(s), gauss(s), gauss(s)) * kick * 0.18;
    // nothing leaps up in front of the smooth water going over
    if left > 1.5 { o.v.y = min(o.v.y, 1.5 - 5.0 * (1.0 - low)); }
    if kind < 1.5 && left > 1.5 { o.late = 0.95 * (1.0 - smoothstep(0.02, 0.30, low)); }
    // lumps, then torn threads across them
    let g = vec3(w / 7.0, left * 1.5, low * 1.2);
    o.thick = saturate(0.5 + 1.5 * (noise3(g + 11.0) - 0.5) + 1.1 * (noise3(g * vec3(3.1, 2.7, 1.0) + 5.0) - 0.5));
    o.here = true;
    return o;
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
    var m = l.mouths[u32(rnd(&s) * 11.99)].xyz + vec3(gauss(&s), gauss(&s), gauss(&s)) * 0.14;
    let strong = exp(gauss(&s) * 0.13);
    var v0 = l.out.xyz * l.out.w * strong + vec3(gauss(&s) * 0.04, gauss(&s) * 0.05, gauss(&s) * 0.05) * l.out.w;
    // it comes in surges
    let surge = noise2(vec2(left * 0.55, l.more.y)).x + 0.6 * noise2(vec2(left * 1.9, l.more.y + 9.0)).x;
    v0 *= 1.0 + 0.14 * surge;
    // half of what comes off the front is only mist
    let hangs = kind > select(0.84, 0.58, l.more.w > 3.5);
    let loose = kind > select(0.52, 0.36, l.more.w > 3.5) && !hangs;
    var drag = 0.03 + 0.10 * rnd(&s);
    if loose { drag = 0.10 + 0.45 * rnd(&s) * rnd(&s); }
    if hangs { drag = 0.28 + 0.65 * rnd(&s); }
    let spell = select(0.34, 0.9, loose) * (0.4 + 1.4 * rnd(&s));
    var d = pcg(quad * 2654435u + u32(i32(turn) + 4096) * 9973u + u32(l.more.y));
    var a = t - left + (rnd(&d) - 0.5) * spell;
    let lake = l.more.w > 0.5;
    var bulk = 0.0;
    var late = 0.0;
    if lake {
        let st = lake_through(l.more.w, &s, t - left);
        a = t - left + (rnd(&d) - 0.5) * 0.35;
        if !st.here || a > 6.2 { a = -1.0; }
        let spread = 0.35 + 0.35 * f32(l.more.w > 2.5);
        bulk = st.thick;
        late = st.late;
        m = st.p + vec3(gauss(&d), gauss(&d), gauss(&d)) * spread;
        v0 = st.v + vec3(gauss(&d), gauss(&d), gauss(&d)) * 0.5;
        drag = select(0.02 + 0.06 * rnd(&s), 0.14 + 0.4 * rnd(&s) * rnd(&s), loose || hangs);
        if l.more.w > 2.5 { drag += 0.12; }
    }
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
    if w.w < 0.3 && !lake {
        p += w.xyz * (0.3 + rnd(&d) * 0.3 - w.w);
        v = mix(v, vec3(0.0, -9.0, 0.0), 0.5);
    }
    // nothing a leak lets out goes up over where it came from
    if p.y < -8.5 || (!lake && p.y > l.at.y + 6.0) || (l.more.w > 3.5 && p.y < low(p.x)) {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    var wide = (0.14 + 0.30 * rnd(&d) * rnd(&d)) * (0.6 + 0.6 * l.at.w) + 0.055 * a;
    var much = 0.95;
    // whole at first and torn later on, in two lots of ten, then loose drops
    var layer = clamp(floor(a * 2.0 + rnd(&d) * 4.0 - 0.5), 0.0, 9.0) + 10.0 * floor(rnd(&d) * 1.99);
    if loose {
        wide = 0.30 + 0.4 * rnd(&d) + 0.12 * a;
        layer = 20.0 + floor(rnd(&d) * 5.99);
        much = 0.9;
    }
    if hangs {
        wide = 0.3 + 0.45 * a;
        much = 0.085 * exp(-a * 0.12) * smoothstep(0.4, 4.5, a);
        layer = -1.0;
    }
    if lake {
        // this is the size of a street, and seen from across the canyon
        if hangs {
            wide = 1.2 + 0.9 * a;
            much = 0.10 * smoothstep(0.2, 2.0, a) * (1.0 - smoothstep(4.0, 6.0, a));
            if l.more.w > 3.5 {
                wide = (0.9 + 1.5 * a) * (0.7 + 0.9 * rnd(&d));
                much = 0.17 * bulk * smoothstep(0.0, 0.7, a) * exp(-a * 0.45);
            }
        } else {
            wide = (0.16 + 0.42 * rnd(&d) * rnd(&d)) * (1.0 + 0.30 * a);
            much = 0.85 * smoothstep(late - 0.12, late + 0.25, a) * mix(0.06, 1.0, smoothstep(0.30, 0.72, bulk));
            if l.more.w < 2.5 {
                // stray drops are fine as rain from over here, and everything
                // comes apart into mist on the way down
                if loose { wide *= 0.55; much *= 0.7; }
                let k = smoothstep(0.9, 3.8, a + 0.8 * (rnd(&d) - 0.5));
                let turn = rnd(&d);
                if turn < k * 0.17 {
                    wide = (1.1 + 1.25 * a) * (0.6 + 0.8 * rnd(&d));
                    much = 0.50 * mix(0.35, 1.0, bulk) * (1.0 - smoothstep(4.6, 6.2, a));
                    layer = -1.0;
                } else {
                    // (fewer of them, each standing for more)
                    much *= (1.0 - 0.35 * k) * step(turn, 1.0 - 0.35 * k);
                }
            }
        }
    }
    if l.more.w > 2.5 && l.more.w < 3.5 {
        // what's thrown up comes apart into drops and drifts
        wide *= 0.7 + 0.25 * a;
        much *= 0.6 * exp(-a * 0.35);
        if !hangs { layer = 20.0 + floor(rnd(&d) * 5.99); }
        v *= 0.45;
    }
    if l.more.w > 3.5 && !hangs {
        // off the front it's finer, and torn into drops sooner
        wide *= 0.62;
        much *= 0.8 * exp(-a * 0.28);
        if a > 0.7 + rnd(&d) { layer = 20.0 + floor(rnd(&d) * 5.99); }
        v *= 0.4;
    }
    if !hangs && !lake { much *= mix(1.0, 0.5, smoothstep(1.5, 5.5, a)); }
    if !hangs && !lake { much *= mix(1.0, smoothstep(-0.32, 0.30, rope), 0.35 + 0.6 * tear); }
    if !lake { much *= saturate(1.0 + 1.3 * surge) * smoothstep(0.0, 0.5, l.at.w * 3.0); }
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
    // too faint to see is not worth drawing
    if much < 0.004 { o.clip = vec4(0.0, 0.0, -1.0, 1.0); return o; }
    let long = ln * 0.5 + half * select(select(select(2.4, 1.3, loose), 1.0, hangs), 1.0, l.more.w > 3.5);
    let c = p + side * corner.x * half + along * corner.y * long;
    o.clip = air.to_clip * vec4(c, 1.0);
    o.q = vec4(corner.x * select(-1.0, 1.0, rnd(&d) > 0.5), corner.y, much, layer);
    o.seed = vec2(rnd(&d), long / half);
    o.away = dist;
    o.deep = 1.0 - smoothstep(18.0, 110.0, dist);
    // its light: sun through the mist and the rest of the fall, sky all round
    let at = select(p, outside(env, p), lake);
    let g = (at - env.grid.xyz) / env.grid.w / env.cells.xyz;
    let vis = textureSampleLevel(sun_map, smp, g, 0.0).r;
    let amb = textureSampleLevel(light_map, smp, g, 0.0).rgb;
    var od = textureSampleLevel(mist, smp, (p - vec3(-20.0, -12.0, -210.0)) / vec3(440.0, 250.0, 420.0), 0.0).g * step(p.x, 420.0);
    let fall = sqrt(2.0 * max(l.at.y - p.y, 0.0) / 9.8);
    let mid = l.at.xz + l.out.xz * l.out.w * fall * 0.93;
    let body = 0.7 + 0.07 * (l.at.y - p.y);
    if lake { od += 0.9 * rnd(&d); } else { od += 1.5 * l.at.w * saturate(0.55 - dot(p.xz - mid, env.sun.xz) / body) * exp(-a * 0.12); }
    let cs = dot(see, env.sun.xyz);
    let ph = hg(cs, 0.82) * 0.5 + hg(cs, 0.1) * 0.5;
    let e = vis * (exp(-od) * ph * 1.5 + exp(-od * 0.3) * 0.075 + exp(-od * 0.07) * 0.03);
    // white water gives back nearly all of it
    var lump = select(0.62 + 0.75 * smoothstep(-0.55, 0.65, rope), 0.95, hangs);
    if lake { lump = 0.50 + 0.62 * smoothstep(0.35, 0.85, bulk + 0.25 * (rnd(&d) - 0.5)); }
    // water keeps back a little of the red
    var blue = vec3(0.90, 0.99, 1.07);
    // and down in the valley it's thick with earth
    if l.more.w > 3.5 { blue = vec3(0.98, 0.90, 0.79) * 0.92; }
    o.sun = env.sun_color.rgb * e * 2.1 * lump * blue;
    o.color = amb * 2.0 * (0.5 + 0.5 * exp(-od * 0.18)) * (1.0 - 0.3 * vis) * lump * blue;
    // and the air between
    let uv = vec2(o.clip.x, -o.clip.y) / o.clip.w * 0.5 + 0.5;
    let z = dot(to, normalize(air.clip_to_dir[2].xyz));
    let sl = pow(saturate(z / air.far.x), 1.0 / 2.6);
    let f = textureSampleLevel(fog, smp, vec3(uv, sl - 0.5 / 96.0), 0.0);
    o.color = o.color * f.a + f.rgb;
    o.sun *= f.a;
    return o;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    var a = i.q.z;
    var c = i.color + i.sun;
    if i.q.w < 0.0 {
        let r = saturate(1.0 - dot(i.q.xy, i.q.xy));
        let at = i.q.xy * vec2(1.0, i.seed.y) + i.seed.x * 97.0;
        let n = noise2(at * 1.6).x + 0.6 * noise2(at * 4.3).x;
        a *= r * r * smoothstep(-0.35, 0.65, n) * 1.5;
    } else {
        let w = textureSample(drops, drops_sampler, i.q.xy * 0.5 + 0.5, i32(i.q.w + 0.5));
        a *= w.r;
        // lit as it was where it was simulated, more plainly up close
        let lit = w.gb / max(w.r, 0.02);
        let own = mix(0.45, 1.0, i.deep);
        c = i.color * mix(1.0, 2.0 * lit.x, own) + i.sun * mix(1.0, 2.0 * lit.y, own);
    }
    // softened where it meets anything solid
    let z0 = textureLoad(depth, vec2<i32>(i.clip.xy), 0);
    let gap = air.far.y / max(z0, 1e-9) - air.far.y / i.clip.z;
    a *= saturate(gap * 2.0 + 0.1);
    a = min(a, 0.95);
    return vec4(c * a, a);
}
