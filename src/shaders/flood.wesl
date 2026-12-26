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
// the front's own shape is worked out beforehand as water, and kept as how far
// each spot stands off a slanted plane that goes along with it: these are
// front_look.py's numbers for it
const FRONT_OUT = vec2(0.79864, 0.60182);
const FRONT_UP = vec2(-0.60182, 0.79864);
const FRONT_WIDE = 128.0;
const FRONT_FROM = -8.0;
const FRONT_TALL = 64.0;
const FRONT_LONG = 2.86;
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
// how much further on the front is here than in the middle, before the street
// has its say: it drags along the sides
fn front_free(x: f32, z: f32) -> f32 {
    let town = smoothstep(600.0, 850.0, x);
    let mid = -96.0 * town;
    let a = (z - mid) / 210.0;
    return (swell(vec2(z / 70.0, x / 160.0)) * 34.0 + swell(vec2(z / 24.0, x / 60.0)) * 9.0) - a * a * 46.0;
}
// where the foot of it stands across the street: on down the road, held up a
// moment by the shops on either side
fn foot(z: f32) -> f32 {
    let far = abs(z + 96.0 - round((z + 96.0) / FRONT_WIDE) * FRONT_WIDE);
    return mix(0.7, -18.0, smoothstep(8.0, 15.0, far) * smoothstep(40.0, 27.0, far)) + 0.25 * max(far - 42.0, 0.0);
}
fn front_off(x: f32, z: f32) -> f32 {
    return front_free(x, z) + foot(z);
}
// when the front gets to a place
fn reaches(x: f32, z: f32) -> f32 {
    return front_t(x - front_off(x, z));
}
fn low(x: f32) -> f32 {
    return -0.004 * x - 0.6;
}
// how high the water stands is a little different from place to place
fn swells(t: f32, z: f32) -> f32 {
    return 1.0 + 0.34 * noise2(vec2(z / 61.0, t * 0.09 + 7.0)).x;
}
// a spot on the front, from how far up the slanted plane it is and how far off
fn front_at(t: f32, mid: f32, z: f32, a: f32, h: f32) -> vec3<f32> {
    let q = FRONT_UP * a + FRONT_OUT * h;
    // what's behind never leaves the valley: it's drawn out as the front goes on
    let long = max((mid - 645.0) / 525.0, 1.0) - 1.0;
    let x = mid + front_free(mid, z) + q.x - (long + 0.6) * max(a - 62.0, 0.0);
    return vec3(x, q.y * swells(t, z) + low(x), z);
}
// how far off the plane it mostly is
fn front_side(a: f32) -> f32 {
    if a < 0.0 { return -1.327 * a; }
    // up over the shops, then flat
    let face = 1.0 - 0.42 * a;
    let back = 32.4 - 1.327 * a;
    let k = saturate(0.5 + (back - face) / 12.0);
    return mix(back, face, k) - 6.0 * k * (1.0 - k) * 0.5;
}
// turns a way round an axis
fn turned(v: vec3<f32>, axis: vec3<f32>, a: f32) -> vec3<f32> {
    return v * cos(a) + cross(axis, v) * sin(a) + axis * dot(axis, v) * (1.0 - cos(a));
}

// the mist it drives ahead of it and trails back up the valley: how thick,
// and how much of it stands between here and the sun
fn flood_mist(p: vec3<f32>, sun: vec3<f32>) -> vec2<f32> {
    let t = env.broke.x;
    let mid = front_x(t);
    if t < 7.0 || p.x > mid + 60.0 || p.y > 130.0 { return vec2(0.0); }
    let u = p.x - mid - front_off(mid, p.z);
    let h = p.y - low(p.x) - 19.5 * smoothstep(3.0, -36.0, u);
    if h < -4.0 { return vec2(0.0); }
    // thrown up in places, and higher the longer it has hung there
    let g = vec3((p.x - mid * 0.75) / 27.0, (p.y - t * 5.0) / 24.0, p.z / 27.0);
    let tall = saturate((noise3(g) * 0.65 + noise3(g * 2.3 + 5.0) * 0.35 - 0.30) * 2.3);
    let back = max(-u - 10.0, 0.0);
    let rise = 5.0 + 17.0 * tall + 8.0 * (1.0 - exp(-back / 60.0));
    let d = 0.036 * (0.30 + 1.25 * tall) * exp(-max(h, 0.0) / rise) * (1.0 - smoothstep(2.0, 24.0 + 14.0 * tall, u)) * exp(-back / 130.0) * smoothstep(7.0, 14.0, t);
    // brick and plaster dust where it goes through the shops
    let row = (abs(p.z + 96.0) - 24.0) / 17.0;
    let shops = exp(-row * row) * smoothstep(850.0, 890.0, p.x) * smoothstep(30.0, 8.0, u) * smoothstep(-34.0, -6.0, u);
    let puff = 0.045 * shops * exp(-max(p.y - 9.0, 0.0) / 9.0) * (0.25 + 1.6 * tall);
    return vec2(d + puff, (d * rise + puff * 9.0) / max(sun.y, 0.2) * 0.8);
}
