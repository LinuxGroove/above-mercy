// The last step: exposure, a little vignette, the film's own curve and
// colours (looked up in the cube the mockups were graded with) and grain.
struct Grade {
    // red, green and blue gains with the exposure in them, and grain
    gain: vec4<f32>,
    // vignette, time, aspect, and how many stops more light it lets in
    look: vec4<f32>,
};
@group(0) @binding(0) var screen: texture_2d<f32>;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var<uniform> g: Grade;
@group(0) @binding(3) var cube: texture_3d<f32>;

fn pcg(v: u32) -> u32 {
    let s = v * 747796405u + 2891336453u;
    let w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
    return (w >> 22u) ^ w;
}
fn grain(p: vec2<i32>, t: u32) -> f32 {
    let a = pcg(u32(p.x) + pcg(u32(p.y) + pcg(t)));
    let b = pcg(a);
    return (f32(a & 0xffffu) + f32(b & 0xffffu)) / 65535.0 - 1.0;
}
struct In {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
};
@fragment
fn fragment(i: In) -> @location(0) vec4<f32> {
    var c = textureSampleLevel(screen, smp, i.uv, 0.0).rgb;
    let q = (i.uv * 2.0 - 1.0) * vec2(1.0, 1.0 / g.look.z);
    let r = smoothstep(0.45, 1.2, length(q));
    // a little cooler with it: there's more sky in that light than sun
    let open = exp2(g.look.w) * mix(vec3(1.0), vec3(0.965, 1.0, 1.05), saturate(g.look.w));
    c = max(c * open * g.gain.rgb * (1.0 - g.look.x * r), vec3(0.0));
    // and a harder light than the canyon's, so what the sun's on stands out
    let l = max(dot(c, vec3(0.25, 0.65, 0.10)), 1e-5);
    c *= pow(l / 0.18, 0.13 * saturate(g.look.w)) * exp2(0.10 * saturate(g.look.w));
    let n = 48.0;
    let s = (log2(max(c, vec3(1e-9)) / 0.18) + 12.0) / 20.0;
    var o = textureSampleLevel(cube, smp, saturate(s) * (n - 1.0) / n + 0.5 / n, 0.0).rgb;
    // grain a little bigger than a pixel, less of it in the light
    let p = vec2<i32>(i.position.xy);
    let t = u32(g.look.y * 24.0);
    let k = grain(p, t) * 0.5 + (grain(p + vec2(1, 0), t) + grain(p + vec2(0, 1), t) + grain(p - vec2(1, 0), t) + grain(p - vec2(0, 1), t)) * 0.18;
    o += k * g.gain.w * (1.0 - 0.6 * dot(o, vec3(0.333)));
    o = saturate(o);
    // the screen's own curve is put back on after this
    o = select(pow((o + 0.055) / 1.055, vec3(2.4)), o / 12.92, o <= vec3(0.04045));
    return vec4(o, 1.0);
}
