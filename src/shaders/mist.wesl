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
    // what rises off the churned river
    v.y += 2.2 * exp(-max(p.y, 0.0) / 60.0);
    // nothing blows through the wall
    let w = off_wall(p);
    if w.w < 6.0 {
        let into = min(dot(v, w.xyz), 0.0);
        v -= w.xyz * into * (1.0 - saturate(w.w / 6.0));
    }
    let from_ = (p - v * dt - LO) / SIZE;
    var d = 0.0;
    if all(from_ > vec3(0.0)) && all(from_ < vec3(1.0)) { d = textureSampleLevel(was, smp, from_, 0.0).r; }
    d = d * exp(-dt / (9.0 + 10.0 * exp(-max(p.y, 0.0) / 50.0))) + made * dt;
    if w.w < -1.0 { d = 0.0; }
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
