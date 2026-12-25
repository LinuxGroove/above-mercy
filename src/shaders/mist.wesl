// The mist: a grid of air below the dam, carried by the wind, dragged down
// by the falling water and thrown up where it lands. Each cell also keeps how
// much mist stands between it and the sun.
struct Now {
    // how long this step is, the time, how many leaks, unused
    step: vec4<f32>,
};
@group(0) @binding(0) var<uniform> env: Env;
@group(0) @binding(1) var<uniform> now: Now;
@group(0) @binding(2) var<storage, read> leaks: array<Leak>;
@group(0) @binding(3) var was: texture_3d<f32>;
@group(0) @binding(4) var smp: sampler;
@group(0) @binding(5) var out: texture_storage_3d<rgba16float, write>;

const LO = vec3(-20.0, -12.0, -210.0);
const SIZE = vec3(440.0, 250.0, 420.0);

@compute @workgroup_size(4, 4, 4)
fn step(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = vec3<f32>(textureDimensions(out));
    if any(vec3<f32>(id) >= size) { return; }
    let p = LO + (vec3<f32>(id) + 0.5) / size * SIZE;
    let dt = now.step.x;
    let t = now.step.y;
    // slow eddies the size of a house, and the wind down the canyon
    let q = p / 24.0 + vec3(0.0, -t * 0.05, t * 0.03);
    let e = vec3(noise3(q), noise3(q + 37.0), noise3(q + 71.0)) - 0.5;
    let q2 = p / 9.0 + vec3(t * 0.11, -t * 0.2, 0.0);
    let e2 = vec3(noise3(q2), noise3(q2 + 37.0), noise3(q2 + 71.0)) - 0.5;
    var v = vec3(1.4, 0.5, -0.6) + e * vec3(9.0, 6.0, 9.0) + e2 * 5.0;
    var made = 0.0;
    let count = u32(now.step.z);
    for (var i = 0u; i < count; i++) {
        let l = leaks[i];
        let drop = l.at.y - p.y;
        let pow_ = l.at.w;
        // the middle of the falling water at this height
        if drop > 0.0 {
            let fall = sqrt(2.0 * drop / 9.8);
            let mid = l.at.xz + l.out.xz * l.out.w * fall * 0.93;
            let wide = 1.6 + drop * 0.055 * (0.6 + pow_ * 0.5);
            let d = distance(p.xz, mid) / wide;
            let near = exp(-d * d);
            v += vec3(l.out.x * 1.5, -min(9.8 * fall, 16.0) * 0.75, l.out.z * 1.5) * near * min(pow_ * 1.4, 1.0);
            made += near * pow_ * smoothstep(4.0, 45.0, drop) * (0.0012 + 0.00013 * drop);
        }
        // where it lands
        let fall = sqrt(2.0 * (l.at.y + 7.0) / 9.8);
        let land = vec3(l.at.x, -7.0, l.at.z) + vec3(l.out.x, 0.0, l.out.z) * l.out.w * fall * 0.93;
        let to = p - land;
        let r = length(to.xz);
        let h = max(to.y, 0.0);
        let burst = exp(-(r * r) / 700.0 - h / 16.0) * pow_;
        v += (vec3(to.x, 0.0, to.z) / max(r, 1.0) * 11.0 * (1.0 - exp(-r / 6.0)) + vec3(0.0, 7.0, 0.0)) * burst;
        made += exp(-(r * r) / 160.0 - h / 7.0) * pow_ * 0.085;
    }
    if env.broke.x > 0.0 {
        // the lake falling through the gap drags the air down with it
        let c = vec2(260.0 - p.x, -p.z);
        let r = length(c);
        let w = round_wall(env, p);
        let tt = (260.0 - r) / 21.0;
        if tt > 0.0 && tt < 5.8 && env.broke.x > tt && w > -60.0 && w < 80.0 {
            let b = brim(w / (1.0 + 0.10 * tt), env.broke.x - tt);
            let y = b.y - 1.5 - 4.9 * tt * tt;
            let h = (p.y - y - 4.0) / (6.0 + 3.0 * tt);
            let near = select(0.0, exp(-h * h), b.y - b.x > 1.0);
            let out_ = vec3(c.x / r, 0.0, -c.y / r);
            // dust and spray driven out as the wall comes apart
            let hy = (p.y - y) / 26.0;
            let hw = (w - 8.0) / 42.0;
            let hot = exp(-max(env.broke.x - tt, 0.0) / 0.9 - hy * hy - hw * hw);
            made += hot * 0.05 * (0.4 + 2.0 * max(e.x + e2.y, 0.0));
            v += out_ * 22.0 * hot;
            v = mix(v, out_ * 17.0 - vec3(0.0, 7.0 * tt, 0.0) + e * 14.0, near * 0.9);
            made += near * (0.0001 + 0.0020 * tt) * (0.5 + e2.x + e.y);
        }
        // and bursts back up off the canyon floor, higher in some places
        let far = env.broke.x - 3.7 - max(p.x - 100.0, 0.0) / 34.0;
        if far > 0.0 {
            let x = (p.x - 105.0) / 75.0;
            let z = (p.z - 5.0 * env.broke.y) / 52.0;
            let foot = exp(-x * x * 1.1 - z * z) * saturate(far * 0.8);
            let lift = saturate((noise3(vec3(p.x / 34.0, p.z / 34.0, t * 0.35)) - 0.3) * 2.2);
            let h = max(p.y, 0.0);
            v += vec3(9.0 + x * 9.0, 8.0 + 24.0 * lift * exp(-h / 45.0), z * 13.0) * foot;
            made += foot * exp(-h / 20.0) * (0.008 + 0.034 * lift);
            // the front of it, running off down the canyon
            let front = 100.0 + (env.broke.x - 3.6) * 34.0;
            let f = (p.x - front) / 22.0;
            made += exp(-f * f - h / 14.0) * select(0.0, 0.03, abs(p.z) < 120.0);
        }
    }
    // what rises off the churned river
    v.y += 2.2 * exp(-max(p.y, 0.0) / 60.0);
    // nothing blows through the wall
    let w = off_wall(p);
    // where the wall still stands, that is
    let gone = env.broke.x > 0.5 && p.y > sill(round_wall(env, p));
    if w.w < 6.0 && !gone {
        let into = min(dot(v, w.xyz), 0.0);
        v -= w.xyz * into * (1.0 - saturate(w.w / 6.0));
    }
    let from_ = (p - v * dt - LO) / SIZE;
    var d = 0.0;
    if all(from_ > vec3(0.0)) && all(from_ < vec3(1.0)) { d = textureSampleLevel(was, smp, from_, 0.0).r; }
    d = d * exp(-dt / (9.0 + 10.0 * exp(-max(p.y, 0.0) / 50.0))) + made * dt;
    if w.w < -1.0 && !gone { d = 0.0; }
    // the way to the sun, through last step's mist
    var od = 0.0;
    var s = 2.5;
    for (var j = 0; j < 7; j++) {
        let g = (p + env.sun.xyz * s - LO) / SIZE;
        if any(g < vec3(0.0)) || any(g > vec3(1.0)) { break; }
        od += textureSampleLevel(was, smp, g, 0.0).r * s * 0.62;
        s *= 1.62;
    }
    textureStore(out, vec3<i32>(id), vec4(min(d, 0.5), od, 0.0, 1.0));
}
