// The canyon's air: mist and haze worked out in a grid in front of the
// camera, sunlit where the sun gets through, then laid over the picture.
struct Air {
    clip_to_dir: mat4x4<f32>,
    eye: vec4<f32>,
    // the haze: how thick, how fast it thins with height, the mist's strength
    haze: vec4<f32>,
    // one over the grid's far end, near plane, frame, unused
    far: vec4<f32>,
    to_clip: mat4x4<f32>,
    frame: vec4<f32>,
};
@group(0) @binding(0) var<uniform> env: Env;
@group(0) @binding(1) var<uniform> air: Air;
@group(0) @binding(2) var sun_map: texture_3d<f32>;
@group(0) @binding(3) var smp: sampler;
@group(0) @binding(4) var light_map: texture_3d<f32>;
@group(0) @binding(5) var mist: texture_3d<f32>;

@if(MARCH) @group(0) @binding(6) var out: texture_storage_3d<rgba16float, write>;

@if(APPLY) @group(0) @binding(6) var fog: texture_3d<f32>;
@if(APPLY) @group(0) @binding(7) var depth: texture_depth_2d;
@if(APPLY) @group(0) @binding(8) var sky: texture_2d<f32>;
@if(APPLY) @group(0) @binding(9) var sky_sampler: sampler;

const STEPS = 96;
const MIST_LO = vec3(-20.0, -12.0, -210.0);
const MIST_SIZE = vec3(440.0, 250.0, 420.0);

fn slice_depth(k: f32) -> f32 {
    return pow(k / f32(STEPS), 2.6) * air.far.x;
}
fn sun_at(p: vec3<f32>) -> f32 {
    let q = (p - env.grid.xyz) / env.grid.w / env.cells.xyz;
    let c = textureSampleLevel(sun_map, smp, q, 0.0).r;
    let edge = smoothstep(vec3(0.0), vec3(0.03), q) * smoothstep(vec3(0.0), vec3(0.03), 1.0 - q);
    return mix(1.0, c, edge.x * edge.y * edge.z);
}
// how much mist is here, and how much stands between here and the sun
fn mist_at(p: vec3<f32>) -> vec2<f32> {
    let q = (p - MIST_LO) / MIST_SIZE;
    if any(q < vec3(0.0)) || any(q > vec3(1.0)) { return vec2(0.0); }
    let e = smoothstep(vec3(0.0), vec3(0.06), q) * smoothstep(vec3(0.0), vec3(0.06), 1.0 - q);
    return textureSampleLevel(mist, smp, q, 0.0).rg * e.x * e.y * e.z;
}
fn curl(p: vec3<f32>, t: f32) -> f32 {
    var s = 0.0;
    var a = 0.5;
    var q = p;
    for (var k = 0; k < 4; k++) {
        s += a * noise3(q + vec3(0.0, -t * f32(k + 1) * 0.35, 0.0));
        q = q * 2.07 + 17.0;
        a *= 0.5;
    }
    return s;
}

@if(MARCH)
@compute @workgroup_size(8, 8, 1)
fn march(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = textureDimensions(out);
    if id.x >= size.x || id.y >= size.y { return; }
    let uv = (vec2<f32>(id.xy) + 0.5) / vec2<f32>(size.xy);
    let ndc = vec2(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0);
    // reaches one metre of depth
    let ray = (air.clip_to_dir * vec4(ndc, 1.0, 1.0)).xyz;
    let ln = length(ray);
    let d = ray / ln;
    let cs = dot(d, env.sun.xyz);
    let ph = hg(cs, 0.55) * 0.75 + hg(cs, -0.15) * 0.25;
    let phm = hg(cs, 0.80) * 0.40 + hg(cs, 0.2) * 0.60;
    var seed = pcg(id.x + pcg(id.y + pcg(u32(air.far.z))));
    let jit = rnd(&seed);
    let t = env.sun.w;
    var tr = 1.0;
    var l = vec3(0.0);
    for (var k = 0; k < STEPS; k++) {
        let a = slice_depth(f32(k));
        let b = slice_depth(f32(k + 1));
        // two looks in each slice near, where mist is
        let looks = select(1, 2, a < 700.0);
        for (var q = 0; q < looks; q++) {
            let z = a + (b - a) * (f32(q) + jit) / f32(looks);
            let p = air.eye.xyz + ray * z;
            let wisps = 0.55 + 0.9 * noise3(vec3(p.x / 90.0 - t * 0.02, p.y / 34.0, p.z / 90.0));
            let hd = air.haze.x * exp(-max(p.y, 0.0) * air.haze.y) * wisps;
            var m = 0.0;
            var od = 0.0;
            if a < 900.0 || (env.broke.x > 7.0 && a < 1600.0) {
                var c0 = mist_at(p);
                if env.broke.x > 7.0 { c0 += flood_mist(p, env.sun.xyz); }
                m = c0.r;
                od = c0.g * air.haze.z;
                if m > 1e-5 {
                    // billows finer than the grid holds
                    let c = curl(p / 13.0, t * 0.9);
                    let finer = noise3(p / 4.1 + vec3(t * 0.25, t * 0.9, 0.0));
                    m *= smoothstep(0.12, 0.62, c + (finer - 0.5) * 0.35) * 1.5;
                }
                m *= air.haze.z;
            }
            let st = hd + m;
            if st < 1e-8 { continue; }
            let vis = sun_at(p);
            let g = (p - env.grid.xyz) / env.grid.w / env.cells.xyz;
            let mm = m / st;
            // light that's been round and round in thick mist has lost the
            // sky's blue, and picked up the color of the ground
            var amb = textureSampleLevel(light_map, smp, g, 0.0).rgb;
            amb = mix(amb, dot(amb, vec3(0.30, 0.55, 0.15)) * vec3(1.10, 1.0, 0.86), 0.72 * mm);
            let e = exp(-od) * mix(ph, phm, mm) + mm * (exp(-od * 0.25) * 0.045 + exp(-od * 0.06) * 0.02);
            let al = 1.0 - exp(-st * (b - a) / f32(looks) * ln);
            l += tr * al * (env.sun_color.rgb * vis * e + amb * mix(0.85, 1.0 / (1.0 + od * 0.15), mm));
            tr *= 1.0 - al;
        }
        textureStore(out, vec3<i32>(vec2<i32>(id.xy), k), vec4(l, tr));
    }
}

@if(APPLY)
struct In {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
};
@if(APPLY)
@fragment
fn fragment(i: In) -> @location(0) vec4<f32> {
    let z0 = textureLoad(depth, vec2<i32>(i.position.xy), 0);
    let ndc = vec2(i.uv.x * 2.0 - 1.0, 1.0 - i.uv.y * 2.0);
    let ray = (air.clip_to_dir * vec4(ndc, 1.0, 1.0)).xyz;
    let far = z0 <= 0.0;
    let z = select(air.far.y / max(z0, 1e-9), 1e6, far);
    // slices end at their depth; the first begins at the eye
    let s = pow(min(z / air.far.x, 1.0), 1.0 / 2.6) * f32(STEPS) - 0.5;
    var f = textureSampleLevel(fog, smp, vec3(i.uv, s / f32(STEPS)), 0.0);
    f = mix(vec4(0.0, 0.0, 0.0, 1.0), f, saturate(s + 0.5));
    var c = f.rgb;
    var a = f.a;
    if far {
        let d = normalize(ray);
        var k = sky_at(sky, sky_sampler, d, 0.0);
        // the sun behind its veil of cloud
        let cs = dot(d, env.sun.xyz);
        k += env.sun_color.rgb * (smoothstep(0.99996, 0.99999, cs) * 60.0 + 0.012 / (1.0 + (1.0 - cs) * 9000.0) * 4.0);
        c += k * a;
        a = 0.0;
    }
    return vec4(c, a);
}
