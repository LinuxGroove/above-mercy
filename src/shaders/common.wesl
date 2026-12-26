// Shared by every shader: the sun, the sky and how surfaces take the light.
// Units are the look test's own: radiance as the mockups were rendered, with
// the exposure left to the grade.
const PI = 3.14159265;

struct Env {
    // toward the sun, and the time in seconds
    sun: vec4<f32>,
    // the sun's strength, and how much of the haze there is
    sun_color: vec4<f32>,
    // the pilot: where, and how big a shadow they throw (0 for none)
    pilot: vec4<f32>,
    // the corner of the sun map, and how many metres one of its cells is
    grid: vec4<f32>,
    // how many cells the sun map has each way, and the camera's near plane
    cells: vec4<f32>,
    // the engine's light on the wall: how strong, and its colour
    flame: vec4<f32>,
    // how long ago the dam gave way (less than 0 if it hasn't), and which side
    // of the middle went: 1 as the mockup has it, -1 the other way about
    broke: vec4<f32>,
};

fn hash2(p: vec2<f32>) -> vec2<f32> {
    let q = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
    return fract(sin(q) * 43758.5453) * 2.0 - 1.0;
}
fn hash31(p: vec3<f32>) -> f32 {
    var q = fract(p * 0.1031);
    q += dot(q, q.zyx + 31.32);
    return fract((q.x + q.y) * q.z);
}
fn pcg(v: u32) -> u32 {
    let s = v * 747796405u + 2891336453u;
    let w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
    return (w >> 22u) ^ w;
}
fn rnd(s: ptr<function, u32>) -> f32 {
    *s = pcg(*s);
    return f32(*s) / 4294967296.0;
}
// smooth noise and its slope
fn noise2(p: vec2<f32>) -> vec3<f32> {
    let i = floor(p);
    let f = p - i;
    let u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    let du = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    let ga = hash2(i);
    let gb = hash2(i + vec2(1.0, 0.0));
    let gc = hash2(i + vec2(0.0, 1.0));
    let gd = hash2(i + vec2(1.0, 1.0));
    let va = dot(ga, f);
    let vb = dot(gb, f - vec2(1.0, 0.0));
    let vc = dot(gc, f - vec2(0.0, 1.0));
    let vd = dot(gd, f - vec2(1.0, 1.0));
    let k = va - vb - vc + vd;
    return vec3(va + u.x * (vb - va) + u.y * (vc - va) + u.x * u.y * k,
        ga + u.x * (gb - ga) + u.y * (gc - ga) + u.x * u.y * (ga - gb - gc + gd) + du * (u.yx * k + vec2(vb, vc) - va));
}
fn noise3(p: vec3<f32>) -> f32 {
    let i = floor(p);
    var f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    let a = mix(mix(hash31(i), hash31(i + vec3(1.0, 0.0, 0.0)), f.x), mix(hash31(i + vec3(0.0, 1.0, 0.0)), hash31(i + vec3(1.0, 1.0, 0.0)), f.x), f.y);
    let b = mix(mix(hash31(i + vec3(0.0, 0.0, 1.0)), hash31(i + vec3(1.0, 0.0, 1.0)), f.x), mix(hash31(i + vec3(0.0, 1.0, 1.0)), hash31(i + vec3(1.0, 1.0, 1.0)), f.x), f.y);
    return mix(a, b, f.z);
}
fn hg(c: f32, g: f32) -> f32 {
    return (1.0 - g * g) / (4.0 * PI * pow(1.0 + g * g - 2.0 * g * c, 1.5));
}
// where a way out of the canyon is on the sky picture
fn sky_uv(d: vec3<f32>) -> vec2<f32> {
    let u = fract(0.5 - atan2(-d.z, d.x) / (2.0 * PI));
    return vec2(u, 1.0 - asin(clamp(d.y, 0.0005, 1.0)) / (0.5 * PI));
}
fn sky_at(t: texture_2d<f32>, s: sampler, d: vec3<f32>, lod: f32) -> vec3<f32> {
    return textureSampleLevel(t, s, sky_uv(d), lod).rgb * mix(1.0, 0.45, saturate(-d.y * 4.0));
}
// how blurred the sky picture has to be for a surface this rough: as wide as
// the cone it gathers its light from (the picture has 17 dots to a degree)
fn soft(rough: f32) -> f32 {
    return clamp(11.0 + 2.0 * log2(max(rough, 0.01)), 0.0, 7.0);
}
fn ggx(n: vec3<f32>, v: vec3<f32>, l: vec3<f32>, rough: f32, f0: vec3<f32>) -> vec3<f32> {
    let h = normalize(v + l);
    let a = rough * rough;
    let nl = saturate(dot(n, l));
    let nv = max(dot(n, v), 1e-3);
    let nh = saturate(dot(n, h));
    let d = a * a / (PI * pow(nh * nh * (a * a - 1.0) + 1.0, 2.0) + 1e-7);
    let g = 0.5 / max(mix(2.0 * nl * nv, nl + nv, a), 1e-4);
    let f = f0 + (1.0 - f0) * pow(1.0 - saturate(dot(v, h)), 5.0);
    return d * g * f * nl;
}
// how much of the sky a glossy surface gives back
fn env_brdf(rough: f32, nv: f32, f0: vec3<f32>) -> vec3<f32> {
    let r = rough * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    let a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
    let ab = vec2(-1.04, 1.04) * a + r.zw;
    return f0 * ab.x + ab.y;
}
struct Surface {
    p: vec3<f32>,
    // the shape's own way of facing, and with the fine detail
    ng: vec3<f32>,
    n: vec3<f32>,
    albedo: vec3<f32>,
    rough: f32,
    metal: f32,
    // how much sun gets here, the light from everything else, which way
    // most of that comes from, and how open the spot is
    sun: f32,
    ambient: vec3<f32>,
    bent: vec3<f32>,
    ao: f32,
    // small hollows
    hollow: f32,
};
fn pilot_shadow(e: Env, p: vec3<f32>) -> f32 {
    if e.pilot.w <= 0.0 { return 1.0; }
    // a body and its pack, as a slim upright egg between here and the sun
    let to = e.pilot.xyz - p;
    let along = dot(to, e.sun.xyz);
    if along < 0.3 { return 1.0; }
    let off = (to - e.sun.xyz * along) * vec3(1.0, 0.62, 1.0);
    let soft = 0.06 + along * 0.0065;
    return 1.0 - e.pilot.w * (1.0 - smoothstep(0.52 - soft, 0.52 + soft, length(off))) * saturate(0.7 / (0.7 + soft * 0.5));
}
fn shade(e: Env, sky: texture_2d<f32>, ss: sampler, s: Surface, eye: vec3<f32>) -> vec3<f32> {
    let v = normalize(eye - s.p);
    let f0 = mix(vec3(0.04), s.albedo, s.metal);
    let sun = s.sun * pilot_shadow(e, s.p);
    // the fine detail can't be lit where the shape itself faces away
    let nl = saturate(dot(s.n, e.sun.xyz)) * smoothstep(-0.12, 0.12, dot(s.ng, e.sun.xyz));
    let diff = s.albedo * (1.0 - s.metal) / PI;
    var c = diff * e.sun_color.rgb * nl * sun;
    c += ggx(s.n, v, e.sun.xyz, max(s.rough, 0.06), f0) * e.sun_color.rgb * sun;
    let turn = 1.0 + 0.95 * (dot(s.n, s.bent) - dot(s.ng, s.bent));
    c += diff * s.ambient * max(turn, 0.38) * max(s.hollow, 0.22);
    let r = reflect(-v, s.n);
    let open = saturate(s.ao * 1.6 * saturate(0.35 + dot(r, s.bent)) );
    let seen = mix(s.ambient / PI * 0.35, sky_at(sky, ss, r, soft(s.rough)), open);
    c += env_brdf(s.rough, max(dot(s.n, v), 0.0), f0) * seen * s.hollow;
    // the jetpack's fire on what's near it
    if e.flame.w > 0.0 {
        let to = e.pilot.xyz - vec3(0.0, 1.0, 0.0) - s.p;
        let d2 = dot(to, to);
        if d2 < 900.0 {
            c += diff * e.flame.rgb * e.flame.w * saturate(dot(s.n, to / sqrt(d2))) / (d2 + 0.3) * pow(1.0 - d2 / 900.0, 2.0);
        }
    }
    return c;
}

// ---- the dam giving way (breach.rs has the same numbers)
// Places are metres round the wall (w, turned about for the other side), up
// it, and out from the arch's middle.
fn place(e: Env, w: f32, y: f32, r: f32) -> vec3<f32> {
    let phi = w * e.broke.y / 215.0;
    return vec3(260.0 - r * cos(phi), y, -r * sin(phi));
}
fn round_wall(e: Env, p: vec3<f32>) -> f32 {
    return atan2(-p.z, 260.0 - p.x) * 215.0 * e.broke.y;
}
fn deep(y: f32) -> f32 {
    return 13.7 + 128.0 * pow(clamp((210.0 - y) / 210.0, 1e-4, 1.1), 1.55);
}
// what's left standing in the end
fn sill(w: f32) -> f32 {
    var u = array(-49.0, -47.0, -39.0, -27.0, -10.0, 8.0, 24.0, 38.0, 50.0, 60.0, 67.0, 69.0);
    var y = array(216.0, 198.0, 152.0, 120.0, 94.0, 80.0, 85.0, 104.0, 141.0, 178.0, 206.0, 216.0);
    if w <= u[0] || w >= u[11] { return 216.0; }
    var i = 0;
    while i < 10 && w > u[i + 1] { i++; }
    return mix(y[i], y[i + 1], (w - u[i]) / (u[i + 1] - u[i]));
}
// the hole at a moment: its bottom and its top. It bursts through low in the
// middle and tears outwards until the road over it goes too.
fn hole(w: f32, t: f32) -> vec2<f32> {
    let d = (w - 8.0) * 0.92;
    let far = max(t, 0.0) * 25.0;
    let half = sqrt(max(far * far - d * d, 0.0)) * 1.3;
    if half <= 0.0 { return vec2(125.0, 125.0); }
    let low = max(sill(w), 125.0 - half);
    return vec2(low, max(125.0 + half, low));
}
// the top of the water going through: all of it once the road is gone
fn brim(w: f32, t: f32) -> vec2<f32> {
    // the water is there first, pushing the wall out ahead of it
    let h = hole(w, select(t, t + 0.35, t > 0.0));
    let s = h.x;
    return vec2(s, min(s + 0.70 * max(199.0 - s, 0.0), h.y));
}
// inside the wall the light maps only know the dark, so they're asked just
// outside it
fn outside(e: Env, p: vec3<f32>) -> vec3<f32> {
    if e.broke.x < 0.0 || p.x > 200.0 { return p; }
    let c = vec2(260.0 - p.x, -p.z);
    let r = length(c);
    let want = 260.0 - deep(p.y) - 7.0;
    if r <= want { return p; }
    let q = c * want / r;
    return vec3(260.0 - q.x, p.y, -q.y);
}
