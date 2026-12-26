// What the front does to the town: everything loose rides in the water that
// front_sim.py worked out, at the height the water really is there.
@group(3) @binding(16) var front_shape: texture_3d<f32>;
@group(3) @binding(17) var front_shape_sampler: sampler;

struct Taken {
    p: vec3<f32>,
    n: vec3<f32>,
    // how far gone it is
    gone: f32,
    // how much of it has broken into bits
    torn: f32,
};
const LOST = vec3(0.0, -400.0, 0.0);

fn gauss(s: ptr<function, u32>) -> f32 {
    return (rnd(s) + rnd(s) + rnd(s) + rnd(s) - 2.0) * 1.7;
}
struct Afloat {
    p: vec3<f32>,
    // which way the water faces
    n: vec3<f32>,
};
fn skin(z: f32, a: f32, t: f32) -> f32 {
    return textureSampleLevel(front_shape, front_shape_sampler, vec3((z + 96.0) / FRONT_WIDE + 0.5, (a - FRONT_FROM) / FRONT_TALL, t / FRONT_LONG), 0.0).r;
}
// the top of the water `a` metres up over the front, as something `size`
// across feels it
fn afloat(t: f32, z: f32, a: f32, size: f32) -> Afloat {
    let u = skin(z, a + size, t);
    let d = skin(z, a - size, t);
    let l = skin(z - size, a, t - 0.10);
    let r = skin(z + size, a, t + 0.10);
    let slope = clamp(vec2(u - d, r - l) / (2.0 * size), vec2(-1.6), vec2(1.6));
    let n = normalize(vec3(FRONT_OUT - FRONT_UP * slope.x, -slope.y));
    return Afloat(front_at(t, front_x(t), z, a, (u + d + l + r) * 0.25), n);
}

// when it has all gone by: what still floats lies in rafts that go slowly down
// the valley, and turns a little as it goes
fn adrift(p: vec3<f32>, n: vec3<f32>, c: vec3<f32>, id: u32, deep: f32, tip: f32) -> Taken {
    var s = pcg(id * 9973u + 17u);
    let raft = floor(rnd(&s) * 26.0);
    let h = hash2(vec2(raft, 5.0));
    let k = hash2(vec2(raft, 9.0));
    let t = env.broke.x;
    let x = 880.0 + fract(h.x + (t - 150.0) * (1.3 + 0.8 * k.x) / 400.0) * 400.0 + gauss(&s) * (3.0 + 7.0 * abs(k.y)) * (1.0 + 4.0 * step(0.80, fract(f32(id) * 0.37)));
    let z = mix(-230.0, 40.0, fract(h.y + 0.13 * raft)) + gauss(&s) * (1.2 + 1.8 * abs(k.x)) * (1.0 + 6.0 * step(0.80, fract(f32(id) * 0.37)));
    let y = low(x) + 19.5 * fallen(t) + deep + 0.05 * sin(t * 0.9 + 9.0 * rnd(&s));
    let axis = normalize(vec3(rnd(&s) - 0.5, 0.15, rnd(&s) - 0.5));
    let yaw = rnd(&s) * 6.28 + 0.12 * sin(t * 0.11 + 6.0 * rnd(&s));
    let up = vec3(0.0, 1.0, 0.0);
    let over_ = tip + 0.05 * sin(t * 0.7 + 6.0 * rnd(&s));
    return Taken(vec3(x, y, z) + turned(turned(p - c, axis, over_), up, yaw), turned(turned(n, axis, over_), up, yaw), 0.6, 0.0);
}

// something loose: knocked over, picked up, and rolled about low in the water
// while the front goes on over it. `long` things lie down in it.
fn carried(p: vec3<f32>, n: vec3<f32>, c: vec3<f32>, id: u32, long: f32) -> Taken {
    let t = env.broke.x;
    let a = t - reaches(c.x - 2.0, c.z);
    if a <= 0.0 { return Taken(p, n, 0.0, 0.0); }
    if t > 60.0 {
        // some trees hold, some float, and the cars lie on the bottom but a few
        let k = f32(pcg(id * 31u + 5u) & 1023u) / 1024.0;
        if long > 1.45 && k < 0.42 { return Taken(p, n, 0.35, 0.0); }
        if k > select(0.80, 0.55, long > 1.2) { return adrift(p, n, c, id, select(0.0, -0.9, long > 1.2), select(0.25, 1.45, long > 1.2)); }
        return Taken(LOST, n, 1.0, 0.0);
    }
    if a > 9.0 { return Taken(LOST, n, 1.0, 0.0); }
    var s = pcg(id * 7919u + 11u);
    // shoved along first, then the water gets under it and past it
    let back = 1.0 + (a - 0.8 * (1.0 - exp(-a / 0.8))) * mix(2.6, 4.6, rnd(&s));
    let on = afloat(t, c.z + (rnd(&s) - 0.5) * 9.0 * (1.0 - exp(-a / 3.0)), back, 1.6);
    let bob = 0.45 * sin(a * mix(0.8, 1.5, rnd(&s)) + rnd(&s) * 6.0);
    let low_ = mix(0.35, 0.95, rnd(&s)) + 1.3 * smoothstep(5.0, 9.0, a);
    let at = on.p - on.n * (low_ + bob);
    let mid = mix(c, at, smoothstep(0.0, 0.7, a));
    var q = p - c;
    var m = n;
    if long > 1.2 {
        // over it goes the way the water does, and swings round
        let side = normalize(vec3((rnd(&s) - 0.5) * 0.9, 0.0, -1.0));
        let down = 1.45 * smoothstep(0.0, 1.3, a);
        let yaw = (rnd(&s) - 0.5) * 2.4 * (1.0 - exp(-a / 2.5));
        q = turned(turned(q, side, down), vec3(0.0, 1.0, 0.0), yaw);
        m = turned(turned(m, side, down), vec3(0.0, 1.0, 0.0), yaw);
    } else {
        let axis = normalize(vec3((rnd(&s) - 0.5) * 1.2, (rnd(&s) - 0.5) * 1.6, select(-1.0, 1.0, rnd(&s) > 0.3)));
        let turn = (a - 0.7 * (1.0 - exp(-a / 0.7))) * mix(0.35, 1.15, rnd(&s));
        q = turned(q, axis, turn);
        m = turned(m, axis, turn);
    }
    return Taken(mid + q, m, saturate(a), 0.0);
}
// something built, shoved off its footings and coming apart
fn wrecked(p: vec3<f32>, n: vec3<f32>, lo: vec3<f32>, hi: vec3<f32>, id: u32, wood: f32) -> Taken {
    let c = (lo + hi) * 0.5;
    let a = env.broke.x - reaches(lo.x, c.z);
    if a <= 0.0 { return Taken(p, n, 0.0, 0.0); }
    if a > 3.6 { return Taken(LOST, n, 1.0, 0.0); }
    var s = pcg(id * 104729u + 5u);
    // it leans, goes down on its own knees and is carried off
    let push = max(a - 0.35, 0.0) * max(a - 0.35, 0.0) * mix(3.0, 5.0, rnd(&s));
    let foot_ = vec3(hi.x, lo.y, c.z);
    let axis = normalize(vec3((rnd(&s) - 0.5) * 0.5, (rnd(&s) - 0.5) * 0.4, -1.0));
    let turn = min(a * a * mix(0.05, 0.11, rnd(&s)), 0.8);
    var q = foot_ + turned(p - foot_, axis, turn);
    // what the water has reached goes first, and it goes in lumps
    let mine = saturate((env.broke.x - reaches(p.x, p.z)) / 1.9 - 0.25 * saturate((p.y - lo.y) / 14.0));
    let g = p / 5.2 + f32(id);
    let e = vec3(noise3(g), noise3(g + 37.0), noise3(g + 71.0)) - 0.5;
    q += (e * vec3(4.0, 3.0, 4.0) + vec3(1.0, 0.0, 0.0)) * mine * min(a, 1.6);
    // whatever is over a wall that has gone comes down with it
    q.y -= (p.y - lo.y) * 0.75 * smoothstep(0.5, 2.6, a - 0.6 * (1.0 - mine)) * mix(1.0, 0.7, wood);
    q += vec3(push, wood * a * 0.8, 0.0);
    q.y = max(q.y, low(q.x) + 0.05 + (p.y - lo.y) * 0.1);
    // and all of it goes under before it's let go of, whichever end stuck up
    q.y -= ((hi.y - lo.y) * 0.3 + (hi.x - lo.x) * 0.7 + 2.0) * smoothstep(1.9, 3.5, a);
    return Taken(q, normalize(turned(n, axis, turn) + e * 1.6 * mine), mine * saturate(a), mine);
}
