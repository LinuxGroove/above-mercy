// Gathers the last few frames into one, each drawn from a slightly different
// spot inside its pixels: smooth edges, still leaves, and water that blurs
// the way film blurs it.
struct Smooth {
    // where a direction or a place was in the last frame
    before: mat4x4<f32>,
    clip_to_dir: mat4x4<f32>,
    eye: vec4<f32>,
    // the pilot, and how far they've flown since the last frame
    pilot: vec4<f32>,
    moved: vec4<f32>,
    // this frame's nudge in pixels, near plane, how much the new frame counts
    now: vec4<f32>,
};
@group(0) @binding(0) var color: texture_2d<f32>;
@group(0) @binding(1) var last: texture_2d<f32>;
@group(0) @binding(2) var smp: sampler;
@group(0) @binding(3) var depth: texture_depth_2d;
@group(0) @binding(4) var<uniform> s: Smooth;

struct Two {
    @location(0) out: vec4<f32>,
    @location(1) keep: vec4<f32>,
};
// bright spots count for less, so they don't crawl
fn squash(c: vec3<f32>) -> vec3<f32> { return c / (1.0 + max(c.r, max(c.g, c.b)) * 0.16); }
fn spread(c: vec3<f32>) -> vec3<f32> { return c / max(1.0 - max(c.r, max(c.g, c.b)) * 0.16, 0.01); }
fn split(c: vec3<f32>) -> vec3<f32> { return vec3(dot(c, vec3(0.25, 0.5, 0.25)), dot(c, vec3(0.5, 0.0, -0.5)), dot(c, vec3(-0.25, 0.5, -0.25))); }
fn join(c: vec3<f32>) -> vec3<f32> { return vec3(c.x + c.y - c.z, c.x + c.z, c.x - c.y - c.z); }

// the last picture, sampled so it doesn't soften a little every frame
fn sharp(uv: vec2<f32>, size: vec2<f32>) -> vec3<f32> {
    let p = uv * size;
    let c = floor(p - 0.5) + 0.5;
    let f = p - c;
    let w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    let w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    let w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    let w3 = f * f * (-0.5 + 0.5 * f);
    let w12 = w1 + w2;
    let a = (c - 1.0) / size;
    let b = (c + w2 / w12) / size;
    let d = (c + 2.0) / size;
    var o = vec4(0.0);
    o += vec4(textureSampleLevel(last, smp, vec2(b.x, a.y), 0.0).rgb, 1.0) * w12.x * w0.y;
    o += vec4(textureSampleLevel(last, smp, vec2(a.x, b.y), 0.0).rgb, 1.0) * w0.x * w12.y;
    o += vec4(textureSampleLevel(last, smp, b, 0.0).rgb, 1.0) * w12.x * w12.y;
    o += vec4(textureSampleLevel(last, smp, vec2(d.x, b.y), 0.0).rgb, 1.0) * w3.x * w12.y;
    o += vec4(textureSampleLevel(last, smp, vec2(b.x, d.y), 0.0).rgb, 1.0) * w12.x * w3.y;
    return max(o.rgb / o.w, vec3(0.0));
}

@fragment
fn fragment(@builtin(position) at: vec4<f32>) -> Two {
    let size = vec2<f32>(textureDimensions(color));
    let i = vec2<i32>(at.xy);
    let top = vec2<i32>(size) - 1;
    var sum = vec4(0.0);
    var m1 = vec3(0.0);
    var m2 = vec3(0.0);
    var near = 0.0;
    // how much of this is falling water, which never stays put
    var water = 0.0;
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let q = clamp(i + vec2(x, y), vec2(0), top);
            let raw = textureLoad(color, q, 0);
            let c = split(squash(raw.rgb));
            water += raw.a / 9.0;
            let d = vec2(f32(x), f32(y)) + s.now.xy;
            let w = exp(-2.3 * dot(d, d));
            sum += vec4(c, 1.0) * w;
            m1 += c;
            m2 += c * c;
            near = max(near, textureLoad(depth, q, 0));
        }
    }
    let fresh = sum.rgb / sum.w;
    m1 /= 9.0;
    let dev = sqrt(max(m2 / 9.0 - m1 * m1, vec3(0.0)));
    // where this was a frame ago
    let uv = at.xy / size;
    let ndc = vec2(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0);
    let dir = (s.clip_to_dir * vec4(ndc, 1.0, 0.0)).xyz;
    var was = vec4(dir, 0.0);
    if near > 0.0 {
        was = vec4(s.eye.xyz + dir * s.now.z / near, 1.0);
        if distance(was.xyz, s.pilot.xyz) < 2.0 { was -= vec4(s.moved.xyz, 0.0); }
    }
    let b = s.before * was;
    let old = b.xy / b.w * vec2(0.5, -0.5) + 0.5;
    var o: Two;
    var c = fresh;
    if s.now.w < 1.0 && b.w > 0.0 && all(old > vec2(0.0)) && all(old < vec2(1.0)) {
        var h = split(squash(sharp(old, size)));
        // nothing the picture round here couldn't hold
        let lim = dev * 1.25 + 0.002;
        let d = h - m1;
        let k = max(max(abs(d.x / lim.x), abs(d.y / lim.y)), max(abs(d.z / lim.z), 1.0));
        h = m1 + d / k;
        // a fast turn leans on the fresh frame
        let speed = length((old - uv) * size);
        c = mix(h, fresh, clamp(s.now.w + speed * 0.002, 0.0, 0.25) * (1.0 - saturate(water)) + 0.4 * saturate(water));
    }
    o.out = vec4(spread(join(c)), 1.0);
    o.keep = o.out;
    return o;
}
