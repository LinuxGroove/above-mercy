// ---- the valley from above once the water has gone down (`after` and its
// sampler), for the shade and the wash of what still stands: the town's own
// shadow picture still has everything in it that's gone. Under that picture
// is another, of what never changes (`shade` in town.rs): how low is in shade
// and how soft its edge is, then the wash against a wall, and a wake
fn after_at(p: vec2<f32>) -> vec4<f32> {
    return textureSampleLevel(after, after_sampler, vec2((p.x - 480.0) / 1280.0, clamp((p.y + 400.0) / 1600.0, 0.0, 0.4996)), 0.0);
}
fn after_wash(p: vec2<f32>) -> vec4<f32> {
    return textureSampleLevel(after, after_sampler, vec2((p.x - 480.0) / 1280.0, clamp((p.y + 400.0) / 1600.0, 0.0004, 0.5) + 0.5), 0.0);
}
fn after_sun(p: vec3<f32>) -> f32 {
    let w = after_wash(p.xz);
    return smoothstep(-w.y, w.y, p.y - w.x);
}
