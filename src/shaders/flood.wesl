// ---- the flood going down the valley: where its front is, what shape the
// water has behind it, and how it takes what it meets. The water, the town,
// its trees, the wreckage, the spray and the mist all ask here.
// Seconds are since the dam gave way.
const GOES_X = 700.0;
const GOES_T = 21.25;

// how far down the valley the middle of the front is: fast in the canyon,
// slower once it can spread out
fn front_x(t: f32) -> f32 {
    return select(GOES_X + (t - GOES_T) * 24.0, 100.0 + (t - 3.6) * 34.0, t < GOES_T);
}
fn front_t(x: f32) -> f32 {
    return select(GOES_T + (x - GOES_X) / 24.0, 3.6 + (x - 100.0) / 34.0, x < GOES_X);
}
fn front_speed(t: f32) -> f32 {
    return select(24.0, 34.0, t < GOES_T);
}
// smooth noise from whole numbers, the same on every graphics card and in
// tools/bake/mayhem.py, which has to know who the water has reached
fn die(i: vec2<i32>) -> vec2<f32> {
    let h = pcg(bitcast<u32>(i.x) + pcg(bitcast<u32>(i.y)));
    return vec2(f32(h & 0xffffu), f32(h >> 16u)) / 32767.5 - 1.0;
}
fn swell(p: vec2<f32>) -> f32 {
    let i = vec2<i32>(floor(p));
    let f = p - floor(p);
    let u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    let a = dot(die(i), f);
    let b = dot(die(i + vec2(1, 0)), f - vec2(1.0, 0.0));
    let c = dot(die(i + vec2(0, 1)), f - vec2(0.0, 1.0));
    let d = dot(die(i + vec2(1, 1)), f - vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
// how much further on the front is here than in the middle: it runs ahead
// down Main Street and drags along the sides
fn front_off(x: f32, z: f32) -> f32 {
    let town = smoothstep(600.0, 850.0, x);
    let mid = -96.0 * town;
    let a = (z - mid) / 210.0;
    let b = (z + 96.0) / 9.0;
    return (swell(vec2(z / 70.0, x / 160.0)) * 34.0 + swell(vec2(z / 24.0, x / 60.0)) * 9.0) - a * a * 46.0 + 9.0 * town * exp(-b * b);
}
// when the front gets to a place
fn reaches(x: f32, z: f32) -> f32 {
    return front_t(x - front_off(x, z));
}
fn low(x: f32) -> f32 {
    return -0.004 * x - 0.6;
}
// the shape of the front from the side, from its foot over its crest and back:
// how far on and how high, and which way that faces
fn side_on(s: f32) -> vec4<f32> {
    var c = array(0.0, 2.92, 6.43, 10.45, 15.45, 20.52, 25.9, 31.02, 36.77, 45.5, 60.51, 82.65, 127.75, 202.78, 362.78, 652.79);
    var x = array(7.0, 5.5, 5.8, 6.2, 6.4, 5.6, 3.6, 0.4, -4.5, -13.0, -28.0, -50.0, -95.0, -170.0, -330.0, -620.0);
    var y = array(-1.0, 1.5, 5.0, 9.0, 14.0, 19.0, 24.0, 28.0, 31.0, 33.0, 32.5, 30.0, 27.0, 25.0, 24.0, 26.0);
    var i = 0;
    while i < 14 && s > c[i + 1] { i++; }
    let f = saturate((s - c[i]) / (c[i + 1] - c[i]));
    // rounded off where one stretch meets the next
    let d = vec2(x[i + 1] - x[i], y[i + 1] - y[i]);
    let before = max(i - 1, 0);
    let after = min(i + 1, 14);
    let da = normalize(vec2(x[before + 1] - x[before], y[before + 1] - y[before]));
    let db = normalize(vec2(x[after + 1] - x[after], y[after + 1] - y[after]));
    let dir = normalize(mix(mix(da, normalize(d), 0.5 + min(f, 0.5)), db, max(f - 0.5, 0.0)));
    return vec4(x[i] + d.x * f, y[i] + d.y * f, dir.y, -dir.x);
}
struct Crest {
    p: vec3<f32>,
    // which way the front faces here, before its lumps
    n: vec3<f32>,
};
// the front with no lumps on it, for what it carries
fn ridden(t: f32, z: f32, s: f32) -> Crest {
    let at = side_on(s);
    let mid = front_x(t);
    // what's behind never leaves the valley: it's drawn out as the front goes on
    let long = max((mid - 645.0) / 525.0, 1.0) - 1.0;
    let x = mid + front_off(mid, z) + at.x - long * max(s - 127.75, 0.0);
    let h = 1.0 + 0.40 * noise2(vec2(z / 38.0, t * 0.10 + 7.0)).x;
    return Crest(vec3(x, at.y * h * 0.86 + low(x), z), vec3(at.z, at.w, 0.0));
}

// turns a way round an axis
fn turned(v: vec3<f32>, axis: vec3<f32>, a: f32) -> vec3<f32> {
    return v * cos(a) + cross(axis, v) * sin(a) + axis * dot(axis, v) * (1.0 - cos(a));
}

// ---- what it does to the town
struct Taken {
    p: vec3<f32>,
    n: vec3<f32>,
    // how far gone it is
    gone: f32,
};
const LOST = vec3(0.0, -400.0, 0.0);

// something loose, picked up and rolled over the face of it
fn carried(p: vec3<f32>, n: vec3<f32>, c: vec3<f32>, id: u32, heavy: f32) -> Taken {
    let t = env.broke.x;
    let a = t - reaches(c.x - 6.0, c.z);
    if a <= 0.0 { return Taken(p, n, 0.0); }
    if a > 6.0 { return Taken(LOST, n, 1.0); }
    var s = pcg(id * 7919u + 11u);
    let up = 2.0 + min(a, 6.0) * mix(3.0, 7.5, rnd(&s)) * heavy;
    let r = ridden(t, c.z + (rnd(&s) - 0.5) * a * 5.0, up);
    let axis = normalize(vec3((rnd(&s) - 0.5) * 1.4, (rnd(&s) - 0.5) * 1.2, select(-1.0, 1.0, rnd(&s) > 0.35)));
    let turn = (a - 0.35 * (1.0 - exp(-a / 0.35))) * mix(0.9, 2.6, rnd(&s));
    let at = r.p + r.n * (2.6 + 2.4 * sin(a * 1.7 + rnd(&s) * 6.0) - max(a - 3.5, 0.0) * 2.0);
    let mid = mix(c, at, smoothstep(0.0, 0.45, a));
    return Taken(mid + turned(p - c, axis, turn), turned(n, axis, turn), saturate(a));
}
// something built, shoved off its footings and coming apart
fn wrecked(p: vec3<f32>, n: vec3<f32>, lo: vec3<f32>, hi: vec3<f32>, id: u32, wood: f32) -> Taken {
    let c = (lo + hi) * 0.5;
    let a = env.broke.x - reaches(lo.x - 7.0, c.z);
    if a <= 0.0 { return Taken(p, n, 0.0); }
    if a > 3.2 { return Taken(LOST, n, 1.0); }
    var s = pcg(id * 104729u + 5u);
    let push = (a - 0.45 * (1.0 - exp(-a / 0.45))) * mix(16.0, 22.0, rnd(&s));
    let foot = vec3(hi.x, lo.y, c.z);
    let axis = normalize(vec3((rnd(&s) - 0.5) * 0.7, (rnd(&s) - 0.5) * 0.8, -1.0));
    let turn = min(a * a * mix(0.16, 0.34, rnd(&s)), 1.5);
    var q = foot + turned(p - foot, axis, turn);
    // what the water has reached goes first, and it goes in lumps
    let mine = saturate((env.broke.x - reaches(p.x - 6.0, p.z)) / 1.3);
    let g = p / 5.2 + f32(id);
    let e = vec3(noise3(g), noise3(g + 37.0), noise3(g + 71.0)) - 0.5;
    let h = p / 1.9 + f32(id);
    let f = vec3(noise3(h), noise3(h + 37.0), noise3(h + 71.0)) - 0.5;
    q += (e * vec3(7.0, 6.0, 7.0) + f * vec3(3.0, 3.0, 3.0) + vec3(1.5, 1.0, 0.0)) * mine * min(a, 1.6);
    q += vec3(push, wood * a * a * 0.9, 0.0);
    q.y = max(q.y, low(q.x) + 0.05 + (p.y - lo.y) * 0.1);
    return Taken(q, normalize(turned(n, axis, turn) + e * 2.2 * mine), mine * saturate(a));
}

// the mist it drives ahead of it and trails back up the valley: how thick,
// and how much of it stands between here and the sun
fn flood_mist(p: vec3<f32>, sun: vec3<f32>) -> vec2<f32> {
    let t = env.broke.x;
    let mid = front_x(t);
    if t < 7.0 || p.x > mid + 60.0 || p.y > 130.0 { return vec2(0.0); }
    let u = p.x - mid - front_off(mid, p.z);
    let h = p.y - low(p.x) - 28.0 * smoothstep(9.0, -9.0, u);
    if h < -4.0 { return vec2(0.0); }
    // thrown up in places, and higher the longer it has hung there
    let g = vec3((p.x - mid * 0.75) / 27.0, (p.y - t * 5.0) / 24.0, p.z / 27.0);
    let tall = saturate((noise3(g) * 0.65 + noise3(g * 2.3 + 5.0) * 0.35 - 0.30) * 2.3);
    let back = max(-u - 10.0, 0.0);
    let rise = 5.0 + 17.0 * tall + 8.0 * (1.0 - exp(-back / 60.0));
    let d = 0.030 * (0.25 + 1.2 * tall) * exp(-max(h, 0.0) / rise) * (1.0 - smoothstep(2.0, 24.0 + 14.0 * tall, u)) * exp(-back / 130.0) * smoothstep(7.0, 14.0, t);
    // brick and plaster dust where it goes through the shops
    let row = (abs(p.z + 96.0) - 24.0) / 17.0;
    let shops = exp(-row * row) * smoothstep(850.0, 890.0, p.x) * smoothstep(30.0, 8.0, u) * smoothstep(-34.0, -6.0, u);
    let puff = 0.045 * shops * exp(-max(p.y - 9.0, 0.0) / 9.0) * (0.25 + 1.6 * tall);
    return vec2(d + puff, (d * rise + puff * 9.0) / max(sun.y, 0.2) * 0.8);
}
