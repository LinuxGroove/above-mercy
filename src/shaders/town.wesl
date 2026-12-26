// Mercy: brick, boards, glass, the wet street and its lawns. Light from the
// sky and the canyon is worked out at every corner beforehand; the sun's
// shadow is one sharp picture drawn from the sun's side.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var scan_color: texture_2d_array<f32>;
@group(3) @binding(2) var scan_sampler: sampler;
@group(3) @binding(3) var scan_shape: texture_2d_array<f32>;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
@group(3) @binding(6) var street: texture_2d<f32>;
@group(3) @binding(7) var street_sampler: sampler;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;
// each piece of town: its lowest corner and what sort it is, its highest
@group(3) @binding(11) var pieces: texture_2d<f32>;
@group(3) @binding(12) var cars: texture_2d<f32>;
@group(3) @binding(13) var sides: texture_2d<f32>;
// the rooms behind the windows: each one's picture as a root, and how deep it is
@group(3) @binding(14) var rooms: texture_2d_array<f32>;
@group(3) @binding(15) var rooms_sampler: sampler;
// what still stands after the flood (after.wesl)
@group(3) @binding(18) var after: texture_2d<f32>;
@group(3) @binding(19) var after_sampler: sampler;

struct In {
    @location(0) position: vec3<f32>,
    // which piece of town it goes with is in the last
    @location(1) normal: vec4<f32>,
    @location(2) color: vec4<f32>,
    @location(3) light: vec4<f32>,
    @location(4) bent: vec4<f32>,
    @location(5) make: vec4<f32>,
};
struct Out {
    @builtin(position) @invariant clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) n: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(3) light: vec4<f32>,
    @location(4) bent: vec3<f32>,
    @location(5) @interpolate(flat) make: vec4<f32>,
    // where it is now, once the water has it, and how far gone it is
    @location(6) at: vec4<f32>,
    @location(7) torn: f32,
    // what the flood knocked out of it: the middle, and how far round that
    @location(8) @interpolate(flat) bite: vec4<f32>,
};

// boards, bricks and bits of roof: thick on the water behind the front once it
// has been through the first of the town, in rafts, each again and again
fn thrown(p: vec3<f32>, n: vec3<f32>, id: u32) -> Taken {
    if env.broke.x > 60.0 {
        var s = pcg(id * 31337u + 3u);
        // a few big pieces, and all the rest is bits
        let size = mix(0.45, 1.15, pow(rnd(&s), 2.0));
        if rnd(&s) > 0.55 { return adrift(p * size, n, vec3(0.0), id, 0.02, 0.10); }
        // most of it has fetched up against whatever still stands in its way
        for (var k = 0; k < 8; k++) {
            let b = 1u + u32(rnd(&s) * 61.99);
            if !stood(b, 1) { continue; }
            let lo = textureLoad(pieces, vec2(i32(b), 0), 0).xyz;
            let hi = textureLoad(pieces, vec2(i32(b), 1), 0).xyz;
            let out_ = pow(rnd(&s), 1.7);
            let wide = (hi.z - lo.z) * 0.5;
            let side = (rnd(&s) * 2.0 - 1.0);
            // banked up like snow: deepest in the middle, trailing off each end
            // (or gone round into the slack water behind)
            let behind = rnd(&s) < 0.45;
            let at = vec2(select(lo.x - 0.5 - out_ * 6.5 * (1.15 - side * side), hi.x + 0.4 + out_ * 9.0 * (1.1 - side * side), behind), (lo.z + hi.z) * 0.5 + side * (wide + 2.5 * out_));
            let y = low(at.x) + 19.5 * fallen(env.broke.x) + (1.0 - out_) * 0.55 * rnd(&s) - 0.05 + 0.03 * sin(env.broke.x * 0.8 + 7.0 * rnd(&s));
            let tip = normalize(vec3(rnd(&s) - 0.5, 0.1, rnd(&s) - 0.5));
            let lean_ = 0.75 * (1.0 - out_) * rnd(&s) * select(1.0, 0.25, behind);
            let yaw = 1.57 + (rnd(&s) - 0.5) * 2.2;
            let up = vec3(0.0, 1.0, 0.0);
            return Taken(vec3(at.x, y, at.y) + turned(turned(p * size, up, yaw), tip, lean_), turned(turned(n, up, yaw), tip, lean_), 0.6, 0.0);
        }
        return Taken(LOST, n, 1.0, 0.0);
    }
    var s0 = pcg(id * 7919u);
    let life = 6.0 + 4.0 * rnd(&s0);
    let phase = env.broke.x / life + rnd(&s0);
    let a = fract(phase) * life;
    var s = pcg(id * 104729u + u32(i32(floor(phase)) + 64) * 65537u);
    let born = env.broke.x - a;
    let front = front_x(born);
    if front < 868.0 + 90.0 * rnd(&s) || front > 1560.0 { return Taken(LOST, n, 1.0, 0.0); }
    // a raft of it off each shop and house
    let raft = floor(rnd(&s) * 22.0);
    let where_ = hash2(vec2(raft, floor(front / 30.0)));
    var z = -96.0 + where_.x * 62.0 + gauss(&s) * 5.0;
    if rnd(&s) < 0.12 { z = mix(52.0, 236.0, rnd(&s)); }
    let axis = normalize(vec3(gauss(&s), gauss(&s), gauss(&s)) + 1e-3);
    let up = 0.5 + abs(where_.y) * 9.0 + abs(gauss(&s)) * 3.5;
    let hard = rnd(&s);
    var q: vec3<f32>;
    var turn = 6.0 * rnd(&s);
    if hard > 0.93 && a < 1.7 {
        // a few are flung off the foot of it and drop back
        let off = afloat(born, z, 1.0, 1.0);
        q = off.p + vec3(26.0 + 5.0 * rnd(&s), 2.0 + 5.0 * rnd(&s), gauss(&s) * 2.5) * a - vec3(0.0, 4.9 * a * a, 0.0);
        q.y = max(q.y, low(q.x) + 0.1);
        turn += a * 5.0;
    } else {
        let on = afloat(env.broke.x, z, up + a * mix(1.2, 2.6, rnd(&s)), 0.9);
        q = on.p + on.n * (0.10 - 0.25 * rnd(&s) + 0.15 * sin(a * 2.2 + turn) - 1.5 * smoothstep(life - 1.0, life, a) - 1.5 * smoothstep(0.7, 0.0, a));
        turn += 0.5 * a * (rnd(&s) - 0.3);
    }
    if hard > 0.93 && a < 1.7 { return Taken(q + turned(p, axis, turn), turned(n, axis, turn), 1.0, 0.0); }
    // what floats lies down in the water, any way round, and rocks
    let on = afloat(env.broke.x, z, up + a * 1.9, 0.9).n;
    let flat_ = normalize(on + 0.55 * vec3(axis.x, 0.0, axis.z) * (0.6 + 0.4 * sin(a * 1.7 + turn)));
    let e = normalize(cross(flat_, vec3(sin(turn), 0.05, cos(turn))));
    let f = cross(e, flat_);
    return Taken(q + e * p.x + flat_ * p.y + f * p.z, e * n.x + flat_ * n.y + f * n.z, 1.0, 0.0);
}

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    o.p = v.position;
    var to = Taken(v.position, v.normal.xyz, 0.0, 0.0);
    o.bite = vec4(0.0);
    if env.broke.x > 20.0 {
        let id = u32(max(v.normal.w, 0.0) * 32767.0 + 0.5);
        if id >= 4000u {
            to = thrown(v.position, v.normal.xyz, id);
            o.p = v.position + f32(id) * 3.7;
        } else {
            let lo = textureLoad(pieces, vec2(i32(id), 0), 0);
            let hi = textureLoad(pieces, vec2(i32(id), 1), 0);
            let sort = i32(lo.w + 0.5);
            if stood(id, sort) {
                // the side it hit gave way, on all but the tall ones people
                // got up on
                if sort == 1 && id != 48u && id != 55u && !(id > 50u && id < 54u) && env.broke.x > 60.0 {
                    var s = pcg(id * 991u + 13u);
                    let r = mix(3.5, 9.0, rnd(&s));
                    let near_ = rnd(&s) < 0.55;
                    o.bite = vec4(mix(lo.x, hi.x, select(0.75, 0.05, near_) + 0.2 * rnd(&s)), hi.y - r * 0.15, select(lo.z, hi.z, rnd(&s) > 0.5), r);
                }
                if sort == 2 {
                    // a house floats a little way before it grounds again
                    let c = (lo.xyz + hi.xyz) * 0.5;
                    var s = pcg(id * 7u + 77u);
                    let turn = vec3((rnd(&s) - 0.5) * 0.12, (rnd(&s) - 0.5) * 1.1, (rnd(&s) - 0.5) * 0.16);
                    let q = turned(turned(turned(v.position - c, vec3(1.0, 0.0, 0.0), turn.x), vec3(0.0, 0.0, 1.0), turn.z), vec3(0.0, 1.0, 0.0), turn.y);
                    to.p = c + q + vec3(rnd(&s) * 9.0, -0.4 - rnd(&s) * 1.2, (rnd(&s) - 0.5) * 6.0);
                    to.n = turned(turned(turned(v.normal.xyz, vec3(1.0, 0.0, 0.0), turn.x), vec3(0.0, 0.0, 1.0), turn.z), vec3(0.0, 1.0, 0.0), turn.y);
                }
            } else if sort == 3 || sort == 4 {
                to = carried(v.position, v.normal.xyz, (lo.xyz + hi.xyz) * 0.5, id, select(1.4, 1.0, sort == 3));
            } else if sort != 0 {
                to = wrecked(v.position, v.normal.xyz, lo.xyz, hi.xyz, id, f32(sort == 2));
            }
        }
    }
    o.at = vec4(to.p, to.gone);
    o.torn = to.torn;
    o.clip = view.clip_from_world * vec4(to.p, 1.0);
    o.n = to.n;
    o.color = v.color;
    o.light = v.light;
    o.bent = v.bent.xyz;
    o.make = v.make;
    return o;
}

fn scan(uv: vec2<f32>, layer: i32) -> vec3<f32> {
    let c = textureSample(scan_color, scan_sampler, uv, layer).rgb;
    return c * c * 2.0;
}
fn lean(uv: vec2<f32>, layer: i32) -> vec4<f32> {
    let s = textureSample(scan_shape, scan_sampler, uv, layer);
    return vec4(s.xy * 2.0 - 1.0, s.zw);
}
fn fbm(p: vec3<f32>) -> f32 {
    return noise3(p) * 0.5 + noise3(p * 2.1 + 7.0) * 0.27 + noise3(p * 4.3 + 19.0) * 0.15 + noise3(p * 8.9 + 3.0) * 0.08;
}
fn cracks(p: vec2<f32>) -> f32 {
    let g = floor(p);
    var d1 = 9.0;
    var d2 = 9.0;
    for (var i = -1; i <= 1; i++) {
        for (var j = -1; j <= 1; j++) {
            let c = g + vec2(f32(i), f32(j));
            let q = c + 0.5 + hash2(c) * 0.45 - p;
            let d = length(q);
            if d < d1 { d2 = d1; d1 = d; } else if d < d2 { d2 = d; }
        }
    }
    return d2 - d1;
}

const ROOM_FAR: f32 = 9.0;
const ROOM_DEEP: f32 = 7.0;
fn room_at(q: vec3<f32>) -> vec2<f32> {
    let k = ROOM_FAR / (ROOM_FAR + q.z);
    return vec2(0.5 + q.x * k / 11.0, 0.5 - (q.y - 2.0) * k / 4.005);
}
// What's seen from `q`, just inside the glass (across from the middle, up from
// the floor, in), looking along `d`: down the picture until it's nearer than
// that, so what's in front moves past what's behind
fn room_seen(q: vec3<f32>, d: vec3<f32>, layer: i32, px: f32) -> vec3<f32> {
    let e = d + vec3(1e-4, 1e-4, 0.0) * select(vec3(-1.0), vec3(1.0), d >= vec3(0.0));
    let out_ = (select(vec3(-5.5, 0.0, -1.0), vec3(5.5, 4.0, ROOM_DEEP), e > vec3(0.0)) - q) / e;
    let end = max(min(out_.x, min(out_.y, out_.z)), 0.01);
    let lod = log2(max(px * 1280.0 / 11.0, 1.0));
    let fine = min(lod, 2.0);
    var was = 0.0;
    var at = end;
    // the last place the line of sight was in front of everything
    var clear = end;
    for (var k = 1; k <= 22; k++) {
        let f = f32(k) / 22.0;
        let t = end * f * mix(f, 1.0, 0.5);
        let p = q + e * t;
        let stands = textureSampleLevel(rooms, rooms_sampler, room_at(p), layer, fine).a * ROOM_DEEP;
        if p.z <= stands {
            clear = t;
        } else {
            // it went through something's front if that's still there where the
            // line is as deep as it; otherwise it only passed behind a thing
            // hung in front, which is thin, and goes on
            var h = clamp((stands - q.z) / max(e.z, 1e-3), 0.0, t);
            let there = textureSampleLevel(rooms, rooms_sampler, room_at(q + e * h), layer, fine).a * ROOM_DEEP;
            if (abs(there - stands) < 0.10 + 0.05 * stands) && h > was - 0.5 {
                h = clamp((there - q.z) / max(e.z, 1e-3), 0.0, t);
                at = h;
                clear = h;
                break;
            }
        }
        was = t;
    }
    if at == end { at = clear; }
    let p = q + e * at;
    let c = textureSampleLevel(rooms, rooms_sampler, room_at(p), layer, max(lod - log2((ROOM_FAR + p.z) / ROOM_FAR), 0.0)).rgb;
    return c * c * 6.5;
}

// how big a dot is where it's being drawn, and `fbm` without the sizes too
// small to see from there. `fine` is how many times finer than the ground it's
// asked in, at its finest
var<private> dot_wide: f32;
fn fbm_seen(p: vec3<f32>, fine: f32) -> f32 {
    let w = dot_wide * fine;
    var o = noise3(p) * 0.5 + noise3(p * 2.1 + 7.0) * 0.27;
    if w < 0.19 { o += noise3(p * 4.3 + 19.0) * 0.15; } else { o += 0.075; }
    if w < 0.09 { o += noise3(p * 8.9 + 3.0) * 0.08; } else { o += 0.04; }
    return o;
}

@fragment
fn fragment(i: Out, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    // its own place, which is where its pattern and its light come from
    let p = i.p;
    let gone = i.at.w;
    // nothing shows through what the flood leaves standing
    if env.broke.x > 110.0 && i.at.y < low(i.at.x) + 4.8 { discard; }
    if i.torn > 0.02 {
        // walls and roofs come apart along ragged lines
        let q = p / 1.7;
        let k = noise3(q) * 0.62 + noise3(q * 2.7 + 9.0) * 0.38;
        if k < i.torn * 0.66 { discard; }
        // and what's pulled out like a sheet has broken instead
        let far = max(length(dpdx(i.at.xyz)) / max(length(dpdx(p)), 1e-5), length(dpdy(i.at.xyz)) / max(length(dpdy(p)), 1e-5));
        if far > 1.22 + 0.35 * k { discard; }
    }
    let eye = view.world_position.xyz;
    let v = normalize(eye - i.at.xyz);
    var ng = normalize(i.n);
    let base = i.color.rgb * i.color.rgb;
    let kind = i32(i.make.x * 255.0 + 0.5);
    let dice = i.make.w;
    let dx = dpdx(p);
    let dy = dpdy(p);
    let px = max(length(dx), length(dy));
    dot_wide = px;
    var s: Surface;
    s.p = i.at.xyz;
    s.metal = i.make.y;
    s.rough = i.color.a;
    s.hollow = 1.0;
    // along the wall and up it
    let along = select(p.x, p.z, abs(ng.x) > 0.6);
    let side = select(vec3(1.0, 0.0, 0.0), vec3(0.0, 0.0, 1.0), abs(ng.x) > 0.6);
    let up = vec3(0.0, 1.0, 0.0);
    var n = ng;
    var c = base;
    var glow = base * i.make.z * 16.0;
    // a traffic light shows one of its three at a time
    if i.make.z > 0.01 && ((base.g > base.r * 1.5 && base.g > base.b * 1.3) || (base.r > base.g * 1.15 && base.g > base.r * 0.3 && base.b < base.g * 0.25)) { glow *= 0.02; c *= 0.10; }
    // rain and soot run down what stands
    var worn = 0.5;
    if kind != 9 { worn = fbm_seen(p * vec3(0.55, 0.55, 0.55) + dice * 9.0, 0.55); }
    var runs = 0.5;
    if kind < 5 { runs = fbm_seen(vec3(p.x * 1.3, p.y * 0.11, p.z * 1.3) + 40.0, 1.30); }
    let grime = smoothstep(0.50, 0.80, runs);
    if kind == 1 || kind == 2 {
        let row = p.y / 0.073;
        let r = floor(row);
        let q = vec2(along / 0.215 + fract(r * 0.5), row);
        let b = floor(q);
        let f = q - b;
        let to = min(f, 1.0 - f) * vec2(0.215, 0.073);
        let e = max(px * 0.7, 0.0012);
        let see = 1.0 - smoothstep(0.03, 0.09, px);
        let joint = (1.0 - smoothstep(0.004, 0.0045 + e, min(to.x, to.y))) * see;
        let h = hash2(b + 3.0);
        let brick = select(base, vec3(0.25, 0.085, 0.05), kind == 2);
        c = brick * (1.0 + (h.x * 0.30 + h.y * 0.12) * (1.0 - smoothstep(0.05, 0.25, px)));
        c = mix(c, vec3(0.40, 0.37, 0.33), joint * 0.85 + (1.0 - see) * 0.10);
        let g = scan(vec2(along, p.y) / 0.9, 5);
        c *= mix(vec3(1.0), g, 0.6);
        let l = lean(vec2(along, p.y) / 0.9, 5);
        n = normalize(ng + (side * l.x + up * l.y) * 0.35 * see);
        // each brick's edges round off into the mortar
        let edge = select(vec2(0.0, sign(f.y - 0.5)), vec2(sign(f.x - 0.5), 0.0), to.x < to.y);
        n = normalize(n + (side * edge.x + up * edge.y) * 0.55 * see * (1.0 - smoothstep(0.004, 0.011, min(to.x, to.y))) * (1.0 - joint));
        s.hollow = 1.0 - 0.45 * joint;
        if kind == 2 {
            // old paint: thin where the weather gets at it, gone first off the
            // bricks' own corners, and chalky where it's left
            let at = vec3(along, p.y, p.x + p.z);
            let kept = smoothstep(0.34, 0.56, fbm_seen(at * vec3(0.31, 0.22, 0.31) + 5.0, 0.31));
            let off = 0.42 * fbm_seen(at * 0.9 + 11.0, 0.90) + 0.58 * fbm_seen(at * vec3(4.3, 3.1, 4.3), 4.30) + 0.17 * kept - 0.02 + 0.05 * (runs - 0.5) + 0.05 * h.x;
            let worn_edge = 0.035 * (1.0 - smoothstep(0.004, 0.014, min(to.x, to.y))) * see;
            let there = smoothstep(0.315, 0.335 + px * 0.5, off - worn_edge);
            let thin = 1.0 - smoothstep(0.33, 0.47, off);
            let coat = mix(base * mix(vec3(1.0), g, 0.35) * (1.0 - 0.22 * joint) * (1.0 + 0.05 * h.y), c, thin * 0.30);
            c = mix(c * 0.85 + base * 0.12, coat, there);
        }
        let storey = floor((p.y - 5.3) / 3.6);
        if abs(ng.x) > 0.6 && storey >= 0.0 && storey < 2.0 {
            // the sides had windows once, until somebody built next door:
            // bricked up since, with their sills left in
            let cell = floor(p.z / 4.6);
            let had = hash2(vec2(cell + storey * 41.0, floor(p.x * 0.5 + 0.25)));
            let w = vec2((p.z / 4.6 - cell - 0.5) * 4.6 + had.y * 0.4, p.y - 5.3 - storey * 3.6 - 1.05);
            if had.x > -0.25 {
                let d = max(abs(w.x) - 0.52, abs(w.y) - 0.86);
                let in_ = 1.0 - smoothstep(-0.01, 0.01 + px, d);
                let fill = mix(vec3(0.27, 0.15, 0.105), vec3(0.33, 0.29, 0.24), step(0.4, had.y)) * (1.0 + 0.25 * h.y);
                c = mix(c, mix(fill, vec3(0.38, 0.35, 0.31), joint * 0.7), in_ * 0.85);
                c *= 1.0 - 0.55 * (1.0 - smoothstep(0.015, 0.05 + px, abs(d + 0.02))) * step(-0.8, w.y);
                let ledge = max(abs(w.x) - 0.66, abs(abs(w.y + 0.03) - 0.96) - 0.07);
                c = mix(c, vec3(0.37, 0.34, 0.30), (1.0 - smoothstep(-0.01, 0.01 + px, ledge)) * 0.9);
            }
        }
        c *= 0.72 + 0.56 * worn;
        c = mix(c, vec3(0.055, 0.05, 0.045), grime * 0.5);
    } else if kind == 3 {
        let uv = select(vec2(along, p.y), p.xz, abs(ng.y) > 0.7) / 1.7;
        c *= mix(vec3(1.0), scan(uv, 5), 0.65) * (0.75 + 0.5 * worn);
        let l = lean(uv, 5);
        n = normalize(ng + (side * l.x + select(up, vec3(0.0, 0.0, 1.0), abs(ng.y) > 0.7) * l.y) * 0.3);
        c = mix(c, vec3(0.08, 0.07, 0.06), grime * 0.45);
    } else if kind == 4 {
        let q = p.y / 0.16;
        let f = fract(q);
        let b = floor(q);
        let see = 1.0 - smoothstep(0.04, 0.12, px);
        let lap = (1.0 - smoothstep(0.03, 0.09 + px * 4.0, f)) * see;
        c *= 1.0 + 0.10 * hash2(vec2(b, floor(along / 3.7 + b * 0.37))).x;
        let grain = noise2(vec2(along * 2.2, p.y * 60.0)).x * (1.0 - smoothstep(0.004, 0.02, px));
        c *= 1.0 + 0.10 * grain;
        let bare = smoothstep(0.60, 0.66, fbm_seen(vec3(along * 1.4, p.y * 6.0, dice * 40.0 + p.x * 0.1), 6.00));
        c = mix(c, vec3(0.24, 0.20, 0.16), bare * 0.7);
        c = mix(c, vec3(0.08, 0.07, 0.06), grime * 0.35) * (0.8 + 0.4 * worn);
        c *= 1.0 - 0.75 * lap;
        n = normalize(ng + up * (0.10 * see) - up * lap * 0.5);
        s.hollow = 1.0 - 0.5 * lap;
    } else if kind == 5 {
        let s_ = p.y / max(sqrt(1.0 - ng.y * ng.y), 0.2);
        let a_ = dot(p, normalize(cross(up, ng) + vec3(1e-4)));
        let r = floor(s_ / 0.15);
        let q = vec2(a_ / 0.32 + hash2(vec2(r, 4.0)).x, s_ / 0.15);
        let f = fract(q);
        let see = 1.0 - smoothstep(0.06, 0.18, px);
        c *= 1.0 + 0.55 * hash2(floor(q)).x * see + 0.35 * (worn - 0.5);
        let low = (1.0 - smoothstep(0.0, 0.10 + px * 5.0, f.y)) * see;
        let gap = (1.0 - smoothstep(0.0, 0.03 + px * 3.0, min(f.x, 1.0 - f.x))) * see;
        c *= 1.0 - 0.7 * max(low, gap);
        c = mix(c, vec3(0.045, 0.055, 0.02), smoothstep(0.6, 0.75, fbm_seen(p * 0.9 + 60.0, 0.90)) * 0.5);
        n = normalize(ng + up * 0.12 * see);
        s.hollow = 1.0 - 0.5 * max(low, gap);
    } else if kind == 6 {
        let half_ = i.color.g * 16.0;
        let shop = half_ > 0.5;
        // how high up its own floor this is
        let high = p.y - low(p.x) - 0.12;
        let street_floor = high < 4.1;
        let storey = floor((high - 4.14) / 3.6);
        // what hangs just behind the glass upstairs and in the houses: drapes
        // drawn to the sides, a shade part of the way down, or slatted
        // blinds, and some have nothing
        let sort = floor(fract(dice * 37.0) * 4.0);
        let from_top = fract(p.y / 2.9 + dice);
        var hung = 0.0;
        var cloth = vec3(0.36, 0.33, 0.27);
        var fold = 1.0;
        if !(shop && street_floor) {
            if sort < 1.0 {
                hung = smoothstep(0.24, 0.30, abs(fract(along * 0.62 + dice) - 0.5));
                fold = 0.62 + 0.38 * sin(along * 41.0 + sin(p.y * 1.7) * 0.8);
                cloth = mix(vec3(0.40, 0.37, 0.31), vec3(0.24, 0.10, 0.08), step(0.6, fract(dice * 91.0)));
            } else if sort < 2.0 {
                hung = step(0.35 + 0.4 * fract(dice * 53.0), from_top);
                cloth = vec3(0.44, 0.40, 0.31);
            } else if sort < 3.0 {
                let slat = fract(p.y / 0.05);
                hung = mix(0.62, smoothstep(0.22, 0.34, slat), 1.0 - smoothstep(0.008, 0.03, px));
                fold = 0.65 + 0.5 * slat;
                cloth = vec3(0.42, 0.41, 0.38);
            }
        }
        c = cloth * fold * hung * 0.8;
        if hung < 0.99 && gone < 0.5 {
            var seen: vec3<f32>;
            if shop {
                // the room stretched to the shop it's in
                let right = cross(up, ng);
                let size = vec2(5.5 / half_, select(4.0 / 3.6, 4.0 / 4.05, street_floor));
                let q = vec3((i.color.r - 0.5) * 16.0 * right.x * size.x, clamp(select(high - 4.14 - storey * 3.6, high, street_floor) * size.y, 0.02, 3.98), 0.02);
                let d = vec3(-dot(v, right) * size.x, -v.y * size.y, max(dot(v, ng), 0.02));
                seen = room_seen(q, d, i32(i.color.b * 255.0 + 0.5), px);
                // upstairs some have their lights off
                seen *= select(select(0.22, 1.0, fract(dice * 13.0 + storey * 0.37) > 0.55), 1.0, street_floor);
            } else {
                // a house's front room, in its own shade
                let back = p - v / max(abs(dot(v, ng)), 0.2) * 1.4;
                let ba = select(back.x, back.z, abs(ng.x) > 0.6);
                seen = vec3(0.055, 0.046, 0.036) * (0.3 + 1.4 * fbm_seen(vec3(ba * 0.9, back.y * 0.8, dice * 77.0), 0.90));
                if dice > 0.86 { seen = vec3(1.0, 0.62, 0.32) * 0.8 * (0.5 + 0.7 * fbm_seen(vec3(ba, back.y, dice * 31.0), 1.00)); }
            }
            glow = seen * (1.0 - hung) * 0.86;
        }
        // dust and fingers on the outside, thicker toward the sill
        let film = 0.007 + 0.020 * smoothstep(0.45, 0.75, fbm_seen(vec3(along * 1.7, p.y * 2.3, dice * 40.0), 2.30));
        c += vec3(0.42, 0.40, 0.36) * film;
        // no two panes sit quite alike, and old glass has a wave in it, so
        // each gives back its own bit of the sky
        let pane = hash2(floor(vec2(along / 0.9, high / 1.8)) + dice * 17.0);
        let wave = vec2(noise2(vec2(along, p.y) * 1.3).x, noise2(vec2(along, p.y) * 1.3 + 7.0).x);
        n = normalize(ng + (side * (pane.x * 0.012 + wave.x * 0.010) + up * (pane.y * 0.014 + wave.y * 0.010)));
        s.rough = 0.05;
    } else if kind == 8 {
        // gilt round a shop's sign
        c = vec3(0.30, 0.20, 0.075) * (0.7 + 0.5 * worn);
        s.rough = 0.42;
        glow = vec3(0.0);
    } else if kind == 9 {
        let uv = p.xz;
        let y = abs(p.z - YM);
        let wear = fbm_seen(vec3(uv.x * 0.25, 3.0, uv.y * 0.25), 0.25);
        let g = scan(uv / 0.8, 5);
        let big = fbm_seen(vec3(uv * 0.045, 13.0), 0.04);
        let grit = scan(uv.yx / 2.3 + 0.37, 5);
        c = mix(vec3(0.058, 0.057, 0.058), vec3(0.128, 0.123, 0.114), smoothstep(0.3, 0.7, wear * 0.7 + big * 0.3)) * mix(vec3(1.0), g, 0.85) * mix(vec3(1.0), grit, 0.5);
        // polished by tires, with oil dripped down the middle of each lane
        let lane = y - 3.0;
        let tires = exp(-pow((abs(lane) - 0.78) / 0.24, 2.0));
        c *= 1.0 + 0.16 * tires * (0.5 + wear);
        c *= 1.0 - 0.42 * exp(-pow(lane / 0.30, 2.0)) * smoothstep(0.35, 0.65, fbm_seen(vec3(uv.x * 0.6, 21.0, uv.y * 2.0), 2.00));
        // dug up and filled in again here and there
        let lot = floor(uv.x / 23.0);
        let h0 = hash2(vec2(lot, 5.0));
        let h1 = hash2(vec2(lot, 9.0));
        let cut = abs(vec2(uv.x - (lot + 0.5 + h0.x * 0.5) * 23.0, p.z - YM - h0.y * 5.0)) - vec2(1.5 + h1.x, 0.9 + 0.5 * h1.y);
        let in_ = max(cut.x, cut.y) + (g.x - 0.5) * 0.02;
        let has = step(h1.y, 0.1);
        c *= mix(1.0, 0.68, has * (1.0 - smoothstep(-0.01, 0.01 + px, in_)));
        c *= mix(1.0, 0.40, has * (1.0 - smoothstep(0.02, 0.045 + px, abs(in_))));
        // cracks only where it's tired, fine ones off big ones
        var cr = 1.0;
        if px < 0.09 {
            var bend = vec2(fbm_seen(vec3(uv * 1.5, 1.0), 1.5), fbm_seen(vec3(uv * 1.5, 9.0), 1.5)) * 0.9 + 0.06;
            if px < 0.03 { bend += 0.12 * (vec2(noise3(vec3(uv * 9.0, 1.0)), noise3(vec3(uv * 9.0, 9.0))) - 0.5); }
            let tired = smoothstep(0.42, 0.62, fbm_seen(vec3(uv * 0.11, 17.0), 0.11));
            let there = 1.0 - smoothstep(0.05, 0.09, px);
            cr = cracks((uv + bend) * 0.28);
            c *= mix(1.0, 0.45, there * (1.0 - smoothstep(0.002, 0.007 + px * 0.35, cr)) * mix(0.35, 1.0, tired) * saturate(0.006 / px));
            if tired > 0.55 {
                let cr2 = cracks((uv + bend * 0.7) * 1.35);
                c *= mix(1.0, 0.55, there * (1.0 - smoothstep(0.006, 0.030 + px, cr2)) * smoothstep(0.55, 0.95, tired) * saturate(0.012 / px));
            }
        }
        let e = max(px * 0.6, 0.006);
        let line = smoothstep(0.08 - e, 0.08 + e, y) * (1.0 - smoothstep(0.20 - e, 0.20 + e, y));
        // paint sits on the stones and is worn out of the gaps between them
        let left = 0.30 + 0.9 * (g.x - 0.35) + 0.9 * (fbm_seen(vec3(uv * 1.1, 5.0), 1.10) - 0.5) - 0.5 * smoothstep(0.02, 0.0, cr);
        let paint = line * mix(0.62, smoothstep(0.05, 0.30, left), 1.0 - smoothstep(0.02, 0.08, px));
        c = mix(c, vec3(0.52, 0.34, 0.05) * (0.75 + 0.4 * g.x), paint * 0.80);
        // still wet from the night: damp first, then a film, then water
        // standing in the low places with the stones coming through its edge
        let low_ = fbm_seen(vec3(uv.x * 0.16, 7.0, uv.y * 0.22), 0.22) + 0.060 * (noise3(vec3(uv * 0.8, 13.0)) - 0.5) + 0.045 * (noise3(vec3(uv * 2.3, 3.0)) - 0.5) + 0.020 * (noise3(vec3(uv * 6.1, 9.0)) - 0.5) + 0.07 * smoothstep(2.4, 6.0, y) - 0.030 * smoothstep(2.0, 0.3, y) - 0.012 * tires;
        let damp = smoothstep(0.46, 0.565, low_ + 0.05 * (fbm_seen(vec3(uv * 5.0, 3.0), 5.00) - 0.5));
        // water stands level, so where it's shallow only the stones show
        let wet = smoothstep(-0.004, 0.016, low_ - 0.596 - 0.034 * (g.x - 0.45));
        c *= mix(1.0, 0.42, damp);
        let l = lean(uv / 0.8, 5);
        n = normalize(ng + vec3(l.x, 0.0, -l.y) * 0.45 * (1.0 - 0.6 * damp) * (1.0 - wet * 0.985));
        // feet and wheels, and the ground itself, keep it trembling
        if wet > 0.01 && px < 0.12 && env.broke.x > 20.0 {
            let tr = noise2(uv * 5.5 + env.sun.w * vec2(0.9, 1.3)).yz + noise2(uv.yx * 9.0 - env.sun.w * 1.7).yz * 0.7;
            n = normalize(n + vec3(tr.x, 0.0, tr.y) * 0.012 * wet * (1.0 - smoothstep(0.03, 0.12, px)));
        }
        s.rough = mix(mix(0.78, 0.40, damp), 0.055, wet);
    } else if kind == 10 {
        let uv = p.xz;
        let a = scan(uv / 5.0, 3);
        let b = scan(uv / 17.0, 4);
        let tall = fbm_seen(vec3(uv * 0.5, 2.0), 0.50);
        let blade = fbm_seen(vec3(uv * 9.0, 2.0), 9.00);
        c = mix(vec3(0.045, 0.060, 0.016), vec3(0.150, 0.135, 0.055), smoothstep(0.35, 0.65, tall)) * mix(0.5, 1.5, blade);
        c = mix(c, vec3(0.19, 0.145, 0.095) * a, smoothstep(0.56, 0.70, tall + 0.2 * (0.5 - blade)));
        c *= mix(vec3(1.0), b, 0.5);
        let l = lean(uv / 5.0, 3);
        let f = noise2(uv * 7.0);
        n = normalize(ng + vec3(l.x, 0.0, -l.y) * 0.7 - vec3(f.y, 0.0, f.z) * 0.10 * (1.0 - smoothstep(0.03, 0.15, px)));
        s.hollow = mix(0.55, 1.0, blade);
    } else if kind == 11 {
        let uv = p.xz;
        c *= mix(vec3(1.0), scan(uv / 1.9, 5), 0.75) * (0.75 + 0.5 * worn);
        let e = max(px, 0.004);
        // poured in squares, each its own batch
        let sq = vec2(p.x / 1.5 + 0.5, (abs(p.z - YM) - 6.2) / 1.467 + 0.5);
        let batch = hash2(floor(sq) + 3.0);
        let to = abs(fract(sq) - 0.5);
        let edge = (0.5 - max(to.x, to.y)) * 1.48;
        let flat_ = step(0.8, ng.y);
        c *= mix(1.0, 0.86 + 0.22 * batch.x, flat_);
        // dirt lies in the joints and spreads out of them
        let grub = fbm_seen(vec3(uv * 2.6, 51.0), 2.60);
        c *= 1.0 - flat_ * (0.62 * (1.0 - smoothstep(0.005, 0.009 + e, edge)) * saturate(0.012 / e) + 0.22 * exp(-edge / 0.05) * smoothstep(0.35, 0.65, grub));
        // a few squares have cracked right across
        let cr = cracks((uv + 0.25 * vec2(grub, fbm_seen(vec3(uv * 2.6, 61.0), 2.60))) * 0.42);
        c *= 1.0 - flat_ * step(batch.y, 0.05) * 0.55 * (1.0 - smoothstep(0.002, 0.006 + px * 0.4, cr)) * saturate(0.008 / px);
        // old gum, drips, and what gets trodden in along the shop fronts
        let bit = uv * 2.3;
        let h = hash2(floor(bit));
        let spot = length(fract(bit) - 0.25 - 0.5 * h);
        c *= 1.0 - flat_ * 0.50 * step(0.66, fract(h.x * 91.7)) * (1.0 - smoothstep(0.035 + 0.045 * h.y, 0.055 + 0.055 * h.y + e, spot));
        c *= 1.0 - flat_ * 0.38 * smoothstep(0.52, 0.72, fbm_seen(vec3(uv * 0.9, 71.0), 0.90));
        let wall = 10.7 - abs(p.z - YM);
        c *= 1.0 - flat_ * 0.45 * smoothstep(0.55, 0.0, wall + 0.5 * (grub - 0.5));
        // the curb is scuffed black by tires and wet along its foot
        c *= 1.0 - (1.0 - flat_) * 0.55 * smoothstep(0.45, 0.65, fbm_seen(vec3(p.x * 0.8, p.y * 9.0, 5.0), 9.00));
        let l = lean(uv / 1.9, 5);
        n = normalize(ng + vec3(l.x, 0.0, -l.y) * 0.3 * flat_);
        let damp = smoothstep(0.52, 0.62, fbm_seen(vec3(uv * 0.5, 31.0), 0.50) + 0.08 * (grub - 0.5));
        c *= mix(1.0, 0.55, damp);
        s.rough = mix(0.85, 0.35, damp);
    } else if s.rough > 0.25 && s.rough < 0.4 && s.metal < 0.5 {
        // car paint, with road dust low down
        let d = fbm_seen(p * 1.4 + dice * 30.0, 1.40);
        c = mix(c, vec3(0.20, 0.16, 0.11), smoothstep(0.45, 0.8, d) * 0.35);
    } else if s.rough < 0.25 && max(c.r, c.b) < 0.03 {
        // tyres
        s.rough = 0.75;
        c = vec3(0.022) * (0.8 + 0.6 * worn);
    } else if kind == 0 && s.rough > 0.45 && max(c.r, c.b) < 0.025 && ng.y > 0.8 {
        // tar and gravel on the roofs
        // turned a different way in two sizes, so it never lines up with itself
        let u1 = p.xz / 1.3;
        let u2 = vec2(p.x * 0.80 - p.z * 0.60, p.x * 0.60 + p.z * 0.80) / 3.1;
        let far_ = smoothstep(0.012, 0.05, px);
        let g = mix(sqrt(scan(u1, 3) * scan(u2, 3)), vec3(0.72), far_ * 0.85);
        c = mix(vec3(0.045), vec3(0.085, 0.082, 0.076), smoothstep(0.35, 0.65, worn)) * g;
        // laid in strips a metre wide, lapped and tarred, some newer than others
        let strip = p.z / 1.02 + 0.03 * noise2(p.xz * 0.6).x;
        let which = hash2(vec2(floor(strip), floor(p.x / 9.3 + hash2(vec2(floor(strip), 3.0)).x)));
        c *= 0.86 + 0.28 * which.x;
        let seam = (0.5 - abs(fract(strip) - 0.5)) * 1.02;
        c *= 1.0 - 0.45 * (1.0 - smoothstep(0.02, 0.05 + px, seam)) * saturate(0.05 / px);
        // dirt left where rain stood, with a pale line round it
        let stood = fbm_seen(vec3(p.x * 0.22, 5.0, p.z * 0.22), 0.22);
        c = mix(c, vec3(0.115, 0.102, 0.085), 0.55 * smoothstep(0.50, 0.585, stood));
        c *= 1.0 + 0.5 * smoothstep(0.012, 0.0, abs(stood - 0.50));
        let l = lean(u1, 3);
        n = normalize(ng + vec3(l.x, 0.0, -l.y) * 0.6 * (1.0 - far_));
        s.rough = mix(0.9, 0.15, smoothstep(0.58, 0.64, stood));
    } else if i.make.z < 0.01 {
        c *= 0.82 + 0.36 * worn;
        if kind == 0 && abs(ng.y) < 0.8 && p.y > 4.0 {
            // rain draws soot and rust down whatever stands on a roof, and
            // once the flood has been over it, silt
            let had = select(0.0, 0.34, env.broke.x > 60.0);
            c = mix(c, vec3(0.085, 0.062, 0.045), saturate(smoothstep(0.46, 0.74, runs) * 0.34 + had * smoothstep(0.22, 0.62, runs * 0.6 + worn * 0.5)));
        }
    }
    if env.broke.x > 60.0 && abs(p.x - 1112.0) < 0.4 && abs(p.z - YM) < 9.3 && p.y > 2.0 && p.y < 4.8 {
        // the banner's still up at one end, and in ribbons at the other
        let z = p.z - YM;
        let rag = noise2(vec2(p.y * 1.3, 4.0)).x * 2.6 + noise2(vec2(p.y * 5.0, z * 0.6)).x * 1.1;
        if z > 1.6 + rag || p.y < 2.55 + 0.6 * noise2(vec2(z * 0.8, 1.0)).x + 0.35 * noise2(vec2(z * 3.1, 7.0)).x { discard; }
        c = mix(c, vec3(0.13, 0.095, 0.06), 0.45 + 0.35 * noise2(vec2(z * 0.7, p.y)).x);
    }
    let within = dot(ng, v) < 0.0;
    if i.bite.w > 0.0 {
        // broken off along its courses, raw where it broke
        let q = p - i.bite.xyz;
        let brick = floor(p * vec3(2.2, 6.0, 2.2) + 0.5);
        let ragged = (noise3(p * 0.34 + 9.0) - 0.5) * 4.2 + (noise3(p * 1.3) - 0.5) * 2.4 + hash2(brick.xy + brick.z * 7.0).x * 0.32;
        // (more of it from the top, as nothing holds up what's over a hole)
        let off = length(q * vec3(1.0, 0.85, 1.0)) - i.bite.w + ragged - 0.30 * max(q.y + i.bite.w * 0.7, 0.0);
        if off < 0.0 { discard; }
        c = mix(c, vec3(0.26, 0.15, 0.10) * (0.7 + 0.6 * noise3(p * 5.0)), (1.0 - smoothstep(0.10, 0.55, off)) * 0.8);
        c *= mix(0.55, 1.0, smoothstep(0.0, 2.2, off));
        // no light but what comes in through the hole
        if dot(ng, v) < 0.0 {
            // plaster gone gray with silt, the laths where it's off, and the
            // ends of the floors that were there
            let off_ = smoothstep(0.42, 0.52, fbm_seen(p * 0.8 + 3.0, 0.8));
            let lath = 0.75 + 0.35 * step(0.45, fract(p.y / 0.09)) * (1.0 - smoothstep(0.03, 0.08, px));
            c = mix(vec3(0.30, 0.27, 0.225), vec3(0.17, 0.115, 0.075) * lath, off_) * (0.7 + 0.5 * noise3(p * 0.7));
            let floors = abs(fract((p.y - 4.5) / 3.6 + 0.5) - 0.5) * 3.6;
            c *= mix(0.30, 1.0, smoothstep(0.14, 0.22 + px, floors));
        }
    }
    if env.broke.x > 60.0 && p.y > 0.5 && p.y < 16.5 && ng.y > 0.6 {
        // the flood went over the roofs too, and left its silt lying in the low
        // places, cracked where it's dried and shining where it hasn't
        let deep = fbm_seen(vec3(p.x * 0.22, 5.0, p.z * 0.22), 0.22);
        let lies = smoothstep(0.38, 0.62, deep + 0.08 * (noise3(vec3(p.x * 2.1, 2.0, p.z * 2.1)) - 0.5));
        c = mix(c, vec3(0.165, 0.125, 0.082) * (0.8 + 0.4 * noise3(vec3(p.x * 3.1, 3.0, p.z * 3.1))), lies * 0.75);
        let pool = smoothstep(0.60, 0.66, deep);
        c *= mix(1.0, 0.5, pool);
        s.rough = mix(s.rough, 0.12, pool);
    }
    if env.broke.x > 60.0 && p.y < 9.9 {
        // everything the water stood over is the color of it, with a line for
        // each time it stopped on its way down
        let now = low(p.x) + 19.5 * fallen(env.broke.x);
        let high_ = p.y - now;
        let ragged = fbm_seen(vec3(p.x * 0.35, 3.0, p.z * 0.35), 0.35) * 1.6;
        let marks = smoothstep(0.32, 0.5, abs(fract((p.y + ragged * 0.35) * 0.62) - 0.5));
        let mud = saturate(0.30 + 0.62 * runs + 0.18 * marks) * (1.0 - 0.60 * smoothstep(1.0, 9.0, high_));
        c = mix(c, vec3(0.150, 0.112, 0.074), mud);
        let wet = 1.0 - smoothstep(0.35, 0.9, high_ - ragged * 0.5);
        c *= mix(1.0, 0.42, wet);
        s.rough = mix(max(s.rough, 0.35), 0.18, wet);
    }
    if within && (kind == 0 || i.bite.w > 0.0) {
        // cloth and signs are seen from both sides
        ng = -ng;
        n = -n;
    }
    s.ng = ng;
    s.n = n;
    s.albedo = c;
    s.sun = select(sunlit(p, ng, px), 0.75, gone > 0.999);
    if env.broke.x > 60.0 { s.sun = max(s.sun, after_sun(i.at.xyz + ng * 1.6)); }
    let l = i.light.rgb;
    s.ambient = mix(l * l * 32.0, vec3(1.7, 1.75, 2.0) * (0.75 + 0.35 * ng.y), gone * 0.7);
    s.ao = i.light.a;
    if (kind == 9 || kind == 11) && env.broke.x < 25.0 && abs(p.z - YM) < 7.5 {
        let k = beside(p);
        s.ambient *= k;
        s.ao *= k;
    }
    if i.bite.w > 0.0 && within {
        // open to the sky now, with the sun thrown about between its walls
        s.sun = 0.0;
        s.ambient = vec3(16.0, 13.4, 10.8) * mix(0.35, 1.0, smoothstep(5.0, 15.0, p.y + 5.0 * (noise3(p * 0.21) - 0.5)));
        s.ao = 0.7;
    }
    s.bent = normalize(i.bent + vec3(1e-4));
    if i.bite.w > 0.0 && within { s.bent = normalize(ng + vec3(0.0, 0.8, 0.0)); }
    var o = shade(env, sky, sky_sampler, s, eye);
    if s.rough < 0.3 && (kind == 9 || kind == 6 || kind == 7 || kind == 8 || kind == 0) {
        // smooth things give back what's across the street, not only the sky
        let r = reflect(-v, n);
        let open = saturate(s.ao * 1.6 * saturate(0.35 + dot(r, s.bent)));
        let had = mix(s.ambient / PI * 0.35, sky_at(sky, sky_sampler, r, soft(s.rough)), open);
        let clear = sky_at(sky, sky_sampler, r, soft(s.rough));
        // what's lower than the street's own rim is wet road
        let road = s.ambient / PI * 0.10;
        var far = mix(road, mix(had, clear, 0.7), smoothstep(-0.03, 0.03, r.y));
        if env.broke.x > 20.0 && r.x < -0.05 && gone < 0.05 {
            // the water coming down the street stands in them too
            let to = max(p.x - front_x(env.broke.x) + 10.0, 1.0) / -r.x;
            let high = p.y + r.y * to - low(p.x) - 17.0 - 7.0 * noise2(vec2((p.z + r.z * to) / 14.0, env.broke.x * 0.4)).x;
            let there = (1.0 - smoothstep(-3.0, 6.0, high)) * exp(-to * 0.0035);
            far = mix(far, s.ambient * vec3(0.17, 0.15, 0.13), there);
        }
        var now = across(p, r, far);
        if kind == 9 && abs(p.z - YM) < 4.1 && gone < 0.05 {
            let car = car_in(p, r);
            now = mix(now, car.rgb, car.a);
        }
        o += env_brdf(s.rough, max(dot(n, v), 0.0), mix(vec3(0.04), c, s.metal)) * (now - had) * s.hollow;
    } else if kind == 9 && s.rough < 0.7 {
        // damp stones only give back a blur of the fronts and some sky
        let r = reflect(-v, n);
        let open = saturate(s.ao * 1.6 * saturate(0.35 + dot(r, s.bent)));
        let had = mix(s.ambient / PI * 0.35, sky_at(sky, sky_sampler, r, soft(s.rough)), open);
        let now = vec3(1.04, 1.0, 0.95) * dot(had, vec3(0.3, 0.5, 0.2)) * 0.55;
        o += env_brdf(s.rough, max(dot(n, v), 0.0), vec3(0.04)) * (now - had) * s.hollow;
    }
    // the lights go out with the first of it
    return vec4(max(o, vec3(0.0)) + glow * (1.0 - saturate(gone * 4.0)), saturate(gone * 3.0) * 0.8);
}
