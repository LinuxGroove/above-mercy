// ---- the valley from above once the water has gone down (`after` and its
// sampler), for the shade and the wash of what still stands: the town's own
// shadow picture still has everything in it that's gone
fn after_at(p: vec2<f32>) -> vec4<f32> {
    return textureSampleLevel(after, after_sampler, vec2((p.x - 480.0) / 1280.0, (p.y + 400.0) / 800.0), 0.0);
}
fn after_sun(p: vec3<f32>) -> f32 {
    var lit = 1.0;
    var s = 1.6;
    for (var k = 0; k < 14; k++) {
        let q = p + env.sun.xyz * s;
        if q.y > 32.0 { break; }
        lit = min(lit, smoothstep(-0.5 - 0.012 * s, 0.5 + 0.012 * s, q.y - after_at(q.xz).a));
        s = s * 1.17 + 0.9;
    }
    return lit;
}
