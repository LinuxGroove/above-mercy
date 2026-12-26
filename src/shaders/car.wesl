// The cars parked in Mercy: lacquer over paint, glass you see the seats
// through, chrome, rubber and lamps. What's round each is worked out
// beforehand as light on its six sides; what it gives back is the sky, the
// shops across the street and the road, found as each ray needs them.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var cars: texture_2d<f32>;
@group(3) @binding(2) var own_shadow: texture_depth_2d_array;
@group(3) @binding(3) var plates: texture_2d<f32>;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
@group(3) @binding(6) var street: texture_2d<f32>;
@group(3) @binding(7) var street_sampler: sampler;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;
// 1 for panes you see through
@group(3) @binding(11) var<uniform> panes: vec4<f32>;
@group(3) @binding(13) var sides: texture_2d<f32>;
@group(3) @binding(14) var street_air: texture_3d<f32>;
@group(3) @binding(15) var air_sampler: sampler;

const PAINT = 0;
const GLASS = 1;
const PLASTIC = 2;
const CHROME = 3;
const TIRE = 4;
const WHEEL = 5;
const CLEAR = 6;
const LENS = 7;
const LAMP = 8;
const PLATE = 9;
const MIRROR = 10;
const WOOD = 11;
const INSIDE = 12;
// a second color under the same lacquer
const STRIPE = 13;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    // the last is how far along the car its wheel is
    @location(1) normal: vec4<f32>,
    @location(2) color: vec4<f32>,
    @location(3) light: vec4<f32>,
    @location(4) bent: vec4<f32>,
    // what it is, how much metal, and where on the plate or how big the wheel
    @location(5) make: vec4<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    // where it is in the street now, how far gone, and where on the car
    @location(0) at: vec4<f32>,
    @location(1) n: vec3<f32>,
    @location(2) q: vec3<f32>,
    @location(3) own_n: vec4<f32>,
    @location(4) color: vec4<f32>,
    @location(5) bent: vec4<f32>,
    @location(6) make: vec4<f32>,
    @location(7) stood: vec3<f32>,
    @location(8) @interpolate(flat) car: u32,
    // the way it points, whether it's on the brakes, and how upright it is
    @location(9) @interpolate(flat) head: vec4<f32>,
    // how far the body was pushed in here, and how near it is to where
    @location(10) hurt: vec2<f32>,
};

fn told(car: u32, row: i32) -> vec4<f32> {
    return textureLoad(cars, vec2(i32(car), row), 0);
}

// a body where others ran into it: pushed in, squashed up behind that, and
// buckled. Gives where it is now, how far that moved it and how near it was.
fn crushed(car: u32, at: vec3<f32>) -> array<vec4<f32>, 2> {
    var p = at;
    var near = 0.0;
    let many = i32(told(car, 6).w);
    for (var k = 0; k < many; k++) {
        let d = told(car, 10 + k * 2);
        let n = told(car, 11 + k * 2);
        let grown = smoothstep(0.0, 0.09, env.broke.x - d.w);
        if grown <= 0.0 { continue; }
        let off = at - d.xyz;
        let s = dot(off, n.xyz);
        // bumpers and corners give over the width of whatever hit them
        let r = off - n.xyz * s;
        let wide = 0.42 + n.w * 1.5;
        let far = vec3(r.x, r.y * 0.75, r.z) / wide;
        let side = exp(-dot(far, far));
        let long = 0.35 + n.w * 3.2;
        let in_ = saturate(1.0 - s / long);
        let push = n.w * grown * side * in_ * in_ * (1.0 + 0.6 * saturate(-s * 3.0));
        let b = at * 5.5 + f32(k) * 9.0;
        let buckle = vec3(noise3(b), noise3(b + 31.0), noise3(b + 57.0)) - 0.5;
        p += n.xyz * push + buckle * min(push, 0.16) * 0.95;
        // a bonnet folds up in the middle
        p.y += push * 0.35 * smoothstep(0.6, 0.9, at.y) * smoothstep(1.05, 0.9, at.y) * step(0.5, abs(n.x));
        near = max(near, grown * exp(-dot(off, off) / (wide * wide * 2.2)) * smoothstep(0.03, 0.16, n.w));
    }
    return array(vec4(p, 0.0), vec4(p - at, near));
}

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = mesh_functions::get_world_from_local(v.instance);
    // which car, how far round its wheels are, how far they're turned, and
    // whether it's braking (cars.rs packs it)
    let tag = mesh_functions::get_tag(v.instance);
    o.car = tag & 127u;
    var at = v.position;
    var own = v.normal.xyz;
    let kind = i32(v.make.x * 255.0 + 0.5);
    if tag > 127u && (kind == TIRE || kind == WHEEL) {
        let hub = vec3(v.normal.w * 4.0, v.make.z, 0.0);
        let a = -f32((tag >> 7u) & 1023u) / 1024.0 * 2.0 * PI;
        at = hub + turned(at - hub, vec3(0.0, 0.0, 1.0), a);
        own = turned(own, vec3(0.0, 0.0, 1.0), a);
        if hub.x > 0.0 {
            // about where it meets its axle
            let to = (f32((tag >> 17u) & 255u) - 128.0) / 128.0 * 0.75;
            let pin = vec3(hub.x, 0.0, sign(at.z) * 0.68);
            at = pin + turned(at - pin, vec3(0.0, 1.0, 0.0), to);
            own = turned(own, vec3(0.0, 1.0, 0.0), to);
        }
    }
    o.hurt = vec2(0.0);
    if told(o.car, 6).w > 0.5 && env.broke.x > 20.0 {
        let c = crushed(o.car, at);
        // wheels go where they're pushed, whole
        at = select(c[0].xyz, at + c[1].xyz * 0.5, kind == TIRE || kind == WHEEL);
        o.hurt = vec2(length(c[1].xyz), c[1].w);
    }
    let p = (m * vec4(at, 1.0)).xyz;
    let n = (m * vec4(own, 0.0)).xyz;
    o.head = vec4(normalize(vec2(m[0].x, -m[0].z) + vec2(1e-5, 0.0)), f32((tag >> 25u) & 1u), m[1].y);
    var to = Taken(p, n, 0.0, 0.0);
    if env.broke.x > 20.0 {
        to = carried(p, n, m[3].xyz + vec3(0.0, 0.7, 0.0), u32(told(o.car, 2).w + 0.5), 1.0);
    }
    o.at = vec4(to.p, to.gone);
    o.clip = view.clip_from_world * vec4(to.p, 1.0);
    o.n = to.n;
    o.q = v.position;
    o.own_n = v.normal;
    o.color = v.color;
    o.bent = vec4(v.bent.xyz, v.light.x);
    o.make = v.make;
    o.stood = p;
    return o;
}

// how much of the sun gets past the car's own roof, posts and mirrors: a
// sharp picture for each way it can face
fn own_sun(q: vec3<f32>, n: vec3<f32>, layer: i32, turned_round: bool) -> f32 {
    let flip = select(1.0, -1.0, turned_round);
    let s = env.sun.xyz * vec3(flip, 1.0, flip);
    let r = normalize(cross(vec3(0.0, 1.0, 0.0), s));
    let u = cross(s, r);
    let p = q + n * 0.012 - vec3(0.0, 0.75, 0.0);
    let uv = vec2(dot(p, r) / 7.0, dot(p, u) / 4.6) + 0.5;
    let d = (4.0 - dot(p, s)) / 8.0 - 0.0012;
    var got = 0.0;
    for (var k = 0; k < 4; k++) {
        let e = (vec2(f32(k & 1), f32(k >> 1u)) - 0.5) * 1.3 / vec2(768.0, 512.0);
        got += textureSampleCompareLevel(own_shadow, shadow_sampler, uv + e, layer, d);
    }
    return got * 0.25;
}
// the light falling on something facing this way, from the six sides: worked
// out for each one that's parked, and out of the air for those that move
fn falls(car: u32, n: vec3<f32>, p: vec3<f32>) -> vec3<f32> {
    if told(car, 7).w > 0.5 { return air_on(p, n); }
    let w = n * n;
    return told(car, select(3, 2, n.x > 0.0)).rgb * w.x + told(car, select(5, 4, n.y > 0.0)).rgb * w.y + told(car, select(7, 6, n.z > 0.0)).rgb * w.z;
}
struct Round {
    p: vec3<f32>,
    // on the car, and what turns the street's ways into the car's
    q: vec3<f32>,
    ahead: vec2<f32>,
    size: vec2<f32>,
    up: vec3<f32>,
};
// what's out that way: sky, shops, or the road with the car's own shade on it
fn seen(a: Round, r: vec3<f32>, rough: f32) -> vec3<f32> {
    let above = across(a.p, normalize(vec3(r.x, max(r.y, 0.0), r.z)), sky_at(sky, sky_sampler, r, rough * 8.0));
    if r.y > 0.12 { return above; }
    let far = max(a.q.y, 0.02) / max(-r.y, 0.004);
    let h = a.p + r * far;
    let l = vec2(r.x * a.ahead.x + r.z * a.ahead.y, -r.x * a.ahead.y + r.z * a.ahead.x);
    let out = abs(a.q.xz + l * far) - a.size;
    let shade = smoothstep(-0.35, 0.55, max(out.x, out.y));
    let up = a.up * mix(0.10, 1.0, shade);
    var road = vec3(0.060, 0.058, 0.054) / PI * (env.sun_color.rgb * env.sun.y * sunlit(h, vec3(0.0, 1.0, 0.0), 0.05) + up);
    // far down the street it's all shops and haze again
    road = mix(road, above * 0.45, smoothstep(12.0, 70.0, far));
    // paving past the curb
    road *= mix(1.0, 3.2, smoothstep(5.9, 6.3, abs(h.z - YM)));
    return mix(road, above, smoothstep(-0.02 - rough * 0.2, 0.012 + rough * 0.2, r.y));
}
fn fbm(p: vec3<f32>) -> f32 {
    return noise3(p) * 0.5 + noise3(p * 2.1 + 7.0) * 0.27 + noise3(p * 4.3 + 19.0) * 0.15 + noise3(p * 8.9 + 3.0) * 0.08;
}

// how near the edge between two bits of broken glass
fn crazed(p: vec2<f32>) -> f32 {
    let i = floor(p);
    var a = 9.0;
    var b = 9.0;
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let g = vec2(f32(x), f32(y));
            let d = length(g + hash2(i + g) * 0.45 + 0.5 - (p - i));
            if d < a { b = a; a = d; } else { b = min(b, d); }
        }
    }
    return 1.0 - smoothstep(0.02, 0.14, b - a);
}

@fragment
fn fragment(i: Out, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    let gone = i.at.w;
    let eye = view.world_position.xyz;
    let v = normalize(eye - i.at.xyz);
    var ng = normalize(i.n);
    var on = normalize(i.own_n.xyz);
    if dot(ng, v) < 0.0 && !front { ng = -ng; on = -on; }
    let kind = i32(i.make.x * 255.0 + 0.5);
    let q = i.q;
    let px = max(length(dpdx(q)), length(dpdy(q)));
    let r0 = told(i.car, 0);
    let dice = r0.w;
    let head = i.head.xy;
    let round = head.x < 0.0;
    var c = i.color.rgb * i.color.rgb;
    var rough = i.color.a;
    var metal = i.make.y;
    var n = ng;
    var ao = i.bent.w;
    // dust: thrown up low down and behind the wheels, and a film over the top
    let blot = fbm(q * vec3(2.1, 3.3, 2.1) + dice * 50.0);
    let low = smoothstep(0.78, 0.16, q.y + (blot - 0.5) * 0.55);
    let film = smoothstep(0.35, 0.8, fbm(q * 0.9 + dice * 31.0)) * saturate(on.y * 1.2);
    // a few are washed every weekend
    let dirty = select(0.35 + 0.65 * fract(dice * 13.0), 0.05, fract(dice * 13.0) < 0.03);
    var dust = saturate(low * 0.42 * dirty + film * 0.10 * dirty);
    // the lacquer: how much there is, and how smooth
    var coat = 0.0;
    var coat_rough = 0.05;
    var flake = 0.0;
    var hollow = 1.0;
    let to_wheel = q.xy - vec2(i.own_n.w * 4.0, i.make.z);
    let see = 1.0 - smoothstep(0.004, 0.016, px);
    if kind == PAINT || kind == STRIPE {
        if kind == PAINT { c = r0.rgb; }
        coat = 1.0;
        rough = 0.42;
        // most have metal in them, which brightens where it faces you
        flake = select(0.0, 1.0, fract(dice * 7.0) > 0.35 && min(c.r, min(c.g, c.b)) < 0.5);
        // lacquer is never quite flat
        let w = noise2(q.xy * 34.0 + q.zz * 21.0).yz + noise2(q.zy * 34.0 + q.xx * 21.0).yz;
        n = normalize(n + (vec3(w.x, w.y, w.x - w.y) * 0.0016) * see);
        coat_rough = 0.045 + 0.10 * dust;
    } else if kind == GLASS {
        c = vec3(0.010, 0.012, 0.012);
        coat = 1.0;
        coat_rough = 0.03;
        rough = 0.9;
        dust *= 0.45;
    } else if kind == CLEAR {
        coat = 1.0;
        c = vec3(0.02);
        coat_rough = 0.05;
        // fluted, as headlamps were
        let f = sin(q.z * 420.0) * see;
        n = normalize(n + vec3(-head.y, 0.0, head.x) * f * 0.10);
        dust *= 0.5;
    } else if kind == LENS {
        // little prisms behind a smooth face
        let g = fract(vec2(q.z + q.x, q.y) * 72.0) - 0.5;
        let depth = 0.62 + 0.75 * saturate(0.5 + g.x * 0.9 + g.y * 0.7) * see + 0.2 * (1.0 - see);
        c *= 0.62 * depth;
        coat = 1.0;
        rough = 0.5;
        dust *= 0.6;
    } else if kind == LAMP {
        c = vec3(0.86, 0.87, 0.88);
        metal = 1.0;
        rough = 0.16;
        let g = vec2(sin(q.z * 260.0), sin(q.y * 190.0)) * see;
        n = normalize(n + vec3(-head.y * g.x, g.y, head.x * g.x) * 0.22);
        dust *= 0.3;
    } else if kind == CHROME {
        rough = max(rough * 0.75, 0.05);
        c = mix(c, vec3(0.62, 0.63, 0.64), 0.35);
        dust *= 0.8;
    } else if kind == MIRROR {
        rough = 0.02;
        dust = 0.0;
    } else if kind == TIRE {
        let radius = max(i.make.z, 0.2);
        let far = length(to_wheel) / radius;
        let a = atan2(to_wheel.y, to_wheel.x);
        c = vec3(0.021, 0.021, 0.022);
        rough = 0.72;
        if abs(on.z) > 0.55 && far < 0.985 {
            // rings pressed into the side, and a maker's name nobody can read
            let ring = smoothstep(0.35, 0.0, abs(fract(far * 26.0) - 0.5)) * smoothstep(0.90, 0.93, far);
            let line = smoothstep(0.006, 0.0, abs(far - 0.885)) + smoothstep(0.006, 0.0, abs(far - 0.765));
            let mark = step(0.52, hash31(vec3(floor(a * 27.0), floor(far * 60.0), 3.0))) * smoothstep(0.80, 0.81, far) * smoothstep(0.86, 0.85, far) * step(0.35, fract(a * 1.2 + dice));
            c *= 1.0 + (0.5 * line + 0.35 * mark - 0.5 * ring) * see;
            rough = 0.62;
        } else if far > 0.9 {
            // grooves round it and cuts across
            let g = abs(fract(q.z * 27.0) - 0.5);
            let cut = abs(fract(a * radius * 34.0 + abs(fract(q.z * 13.5) - 0.5) * 1.6) - 0.5);
            let deep = max(smoothstep(0.13, 0.08, g), smoothstep(0.11, 0.07, cut) * 0.8) * see;
            c *= 1.0 - 0.85 * deep;
            ao *= 1.0 - 0.6 * deep;
        }
        dust = saturate(0.20 * dirty + 0.35 * smoothstep(0.82, 1.0, far) * blot * min(dirty * 2.8, 1.0));
    } else if kind == WHEEL {
        let radius = max(i.make.z, 0.2);
        c = mix(c, vec3(0.52, 0.53, 0.54), step(0.2, c.r));
        metal = 0.85;
        rough = 0.34;
        // brakes leave their own dust, worst in the corners
        let k = saturate((1.0 - ao) * 0.9 + 0.35 * blot) * dirty;
        c *= 1.0 - 0.72 * k;
        rough = mix(rough, 0.7, k * 0.7);
        dust *= 0.35;
    } else if kind == PLATE {
        let k = i32(dice * 15.99);
        let uv = (vec2(f32(k & 3), f32(k >> 2u)) + clamp(i.make.zw, vec2(0.01), vec2(0.99))) * 0.25;
        c = textureSample(plates, street_sampler, uv).rgb;
        c = c * c * 0.72;
        rough = 0.35;
        coat = 0.6;
        dust *= 0.7;
    } else if kind == WOOD {
        let g = fbm(vec3(q.x * 1.6, q.y * 34.0, 4.0)) + 0.35 * noise2(vec2(q.x * 0.8, q.y * 11.0)).x;
        c = mix(vec3(0.052, 0.022, 0.010), vec3(0.17, 0.085, 0.036), smoothstep(0.3, 0.75, g));
        rough = 0.5;
        coat = 0.7;
        coat_rough = 0.22;
    } else if kind == INSIDE {
        // seats and trim come in a few colours
        let k = fract(dice * 5.0);
        let cloth = select(select(vec3(0.055, 0.056, 0.060), vec3(0.19, 0.145, 0.095), k > 0.4), vec3(0.085, 0.095, 0.120), k > 0.75);
        c = select(c, cloth * (0.8 + 0.4 * noise3(q * 90.0)), c.r < 0.03);
        rough = 0.85;
        dust = 0.0;
    } else {
        // moulded plastic and rubber, gone a little grey in the sun
        c = max(c, vec3(0.016)) * (0.9 + 0.35 * blot);
        // the gaps between panels, and what's behind a grille: only dark
        if rough > 0.97 {
            c = vec3(0.003);
            hollow = 0.1;
            dust = 0.0;
        }
        rough = clamp(rough, 0.45, 0.8);
    }
    // creased where it was hit: each fold faces its own way, and the paint
    // has gone along the sharpest of them
    let folded = smoothstep(0.015, 0.07, i.hurt.x);
    if folded > 0.0 && gone < 0.5 {
        let flat_ = normalize(cross(dpdy(i.at.xyz), dpdx(i.at.xyz)));
        let there = select(flat_, -flat_, dot(flat_, ng) < 0.0);
        let w = noise2(q.xy * 7.0 + q.zz * 5.0).yz * 0.5 + noise2(q.zy * 15.0 + q.xx * 9.0).yz * 0.25;
        n = normalize(mix(n, there, 0.55 * folded) + vec3(w.x, w.y, w.x - w.y) * 0.05 * folded * see);
        if kind == PAINT || kind == STRIPE {
            let worn = smoothstep(0.62, 0.74, fbm(q * vec3(5.0, 11.0, 5.0) + dice * 9.0)) * folded;
            c = mix(c, vec3(0.13, 0.125, 0.12), worn);
            coat *= 1.0 - worn;
            metal = mix(metal, 0.7, worn);
            rough = mix(rough, 0.55, worn);
            flake *= 1.0 - worn;
        }
        ao *= 1.0 - 0.35 * folded * blot;
    }
    // glass near it crazes into little cubes, white along every crack
    if i.hurt.y > 0.12 && (kind == GLASS || kind == CLEAR || kind == MIRROR) {
        let g = select(vec2(q.z, q.y + q.x * 0.4), vec2(q.x, q.y), abs(on.z) > 0.6) * 46.0;
        let crack = crazed(g + noise2(g * 0.12).x * 3.0);
        let much = smoothstep(0.12, 0.5, i.hurt.y);
        let line = mix(0.55, crack, see) * much;
        dust = max(dust, line * 0.75);
        c = mix(c, vec3(0.55, 0.60, 0.58), line);
        let w = hash2(floor(g));
        n = normalize(n + vec3(w.x, w.y, -w.x) * 0.10 * much);
        coat_rough = mix(coat_rough, 0.35, much * 0.7);
    }
    c = mix(c, vec3(0.27, 0.215, 0.145), dust * (1.0 - saturate(i.hurt.y * 1.5)));
    metal *= 1.0 - dust;
    flake *= 1.0 - dust;
    rough = mix(rough, 0.9, dust * 0.8);
    coat *= 1.0 - dust * 0.9;
    // edges too fine to draw spread their shine instead of sparkling
    let bend = dot(dpdx(n), dpdx(n)) + dot(dpdy(n), dpdy(n));
    let wide = min(bend * 0.5, 0.20);
    rough = sqrt(sqrt(min(rough * rough * rough * rough + wide, 1.0)));
    coat_rough = sqrt(sqrt(min(coat_rough * coat_rough * coat_rough * coat_rough + wide, 1.0)));

    // ---- light
    let nv = max(dot(n, v), 0.02);
    // ways in the street as the car has them
    let sort = i32(told(i.car, 3).w + 0.5);
    var sun = 0.75;
    if gone < 0.999 {
        // the picture of its own shade is for facing along the street
        let along = smoothstep(0.90, 0.99, abs(head.x)) * smoothstep(0.90, 0.98, i.head.w);
        sun = mix(1.0, own_sun(q, on, sort * 2 + i32(round), round), along) * sunlit(i.stood + env.sun.xyz * 2.7, vec3(0.0), px);
        sun = mix(sun, 0.75, gone);
    }
    sun *= pilot_shadow(env, i.at.xyz) * step(0.0, dot(ng, env.sun.xyz));
    let nl = saturate(dot(n, env.sun.xyz));
    let way = normalize(mix(on, normalize(i.bent.xyz + 1e-4), 0.5));
    var ambient = mix(falls(i.car, way, i.stood) * ao, vec3(1.7, 1.75, 2.0) * ao, gone * 0.7);
    var a: Round;
    a.p = i.stood;
    a.q = q;
    a.ahead = head * vec2(1.0, -1.0);
    a.size = vec2(told(i.car, 4).w, told(i.car, 5).w);
    a.up = told(i.car, 4).rgb;
    if told(i.car, 7).w > 0.5 { a.up = air_from(i.stood, 2.0); }
    let r = reflect(-v, n);
    // what the car itself is in the way of
    let open = saturate(ao * 1.35 + 0.1) * saturate(1.0 + dot(r, on) * 6.0);
    let lit = env.sun_color.rgb * sun;
    // under the lacquer
    let body = c * (1.0 - metal) * (1.0 - 0.45 * flake);
    let f0 = mix(vec3(0.04) * hollow, c, metal) + c * flake * 0.55;
    var o = body / PI * (lit * nl + ambient);
    o += ggx(n, v, env.sun.xyz, max(rough, 0.08), f0) * lit;
    let give = env_brdf(rough, nv, f0) * hollow;
    // dull things give back the light that falls on them; only smooth ones a picture
    let dull = falls(i.car, normalize(mix(r * vec3(1.0), n, 0.35)), i.stood) / PI;
    var back = dull;
    if rough < 0.45 { back = mix(seen(a, r, rough), dull, smoothstep(0.25, 0.45, rough)); }
    o += give * back * open;
    var hides = 1.0;
    if coat > 0.01 {
        let f = 0.04 + 0.96 * pow(1.0 - nv, 5.0);
        let k = f * coat;
        let shine = seen(a, r, coat_rough) * open * k + ggx(n, v, env.sun.xyz, max(coat_rough, 0.075), vec3(0.04)) * lit * coat;
        if panes.x > 0.5 {
            // both faces of the pane give a little back, and tinted glass keeps some
            let keeps = select(0.30, 0.05, kind == CLEAR);
            hides = 1.0 - (1.0 - keeps) * (1.0 - saturate(k * 1.7)) * (1.0 - dust);
            o = vec3(0.27, 0.215, 0.145) * dust / PI * (lit * nl + ambient) + shine * 1.6;
        } else {
            o = o * (1.0 - k) + shine;
        }
    }
    // lamps with the light behind them glow a little
    if kind == LENS { o += c * ambient * 0.10; }
    // those being driven have theirs on, unless they're smashed
    if told(i.car, 7).w > 0.5 && gone < 0.3 {
        let works = 1.0 - smoothstep(0.3, 0.6, i.hurt.y);
        let ahead = saturate(dot(v, vec3(head.x, 0.0, -head.y)));
        if (kind == LAMP || kind == CLEAR) && q.x > 0.0 && q.y < 1.0 {
            o += vec3(1.0, 0.90, 0.72) * (3.0 + 60.0 * pow(ahead, 8.0)) * works * select(0.35, 1.0, kind == LAMP);
        }
        if kind == LENS && q.x < 0.0 && c.r > c.g * 2.5 {
            o += vec3(1.0, 0.035, 0.015) * mix(1.2, 14.0, i.head.z) * (0.4 + 0.8 * noise3(q * 60.0)) * works;
        }
    }
    return vec4(max(o, vec3(0.0)), select(saturate(gone * 3.0) * 0.8, hides, panes.x > 0.5));
}
