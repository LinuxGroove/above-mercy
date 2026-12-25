// Photo scans laid on from three sides, for anything with `scan_color`,
// `scan_shape` and `scan_sampler` of its own.
fn sq(c: vec3<f32>) -> vec3<f32> { return c * c; }
struct Look {
    color: vec3<f32>,
    n: vec3<f32>,
    height: f32,
    rough: f32,
};
// a scan laid on from three sides, `size` metres across; its colour comes
// back as how it differs from its own middle tone
fn wrap(p: vec3<f32>, n: vec3<f32>, w: vec3<f32>, layer: i32, size: f32, dx: vec3<f32>, dy: vec3<f32>) -> Look {
    var o: Look;
    let q = p / size;
    let gx = dx / size;
    let gy = dy / size;
    var c = vec3(0.0);
    var hr = vec2(0.0);
    var d = vec3(0.0);
    if w.x > 0.02 {
        let uv = vec2(-q.z, -q.y);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(-gx.z, -gx.y), vec2(-gy.z, -gy.y));
        c += w.x * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(-gx.z, -gx.y), vec2(-gy.z, -gy.y)).rgb);
        hr += w.x * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.x * vec3(0.0, t.y, -t.x);
    }
    if w.y > 0.02 {
        let uv = vec2(q.x, q.z);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(gx.x, gx.z), vec2(gy.x, gy.z));
        c += w.y * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(gx.x, gx.z), vec2(gy.x, gy.z)).rgb);
        hr += w.y * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.y * vec3(t.x, 0.0, -t.y);
    }
    if w.z > 0.02 {
        let uv = vec2(q.x, -q.y);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(gx.x, -gx.y), vec2(gy.x, -gy.y));
        c += w.z * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(gx.x, -gx.y), vec2(gy.x, -gy.y)).rgb);
        hr += w.z * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.z * vec3(t.x, t.y, 0.0);
    }
    o.color = c;
    o.n = d;
    o.height = hr.x;
    o.rough = hr.y;
    return o;
}
