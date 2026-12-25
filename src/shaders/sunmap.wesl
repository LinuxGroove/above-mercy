// ---- the town's shadow, drawn from the sun's side once and for all
struct FromSun {
    // which way each side of the picture lies, and where it starts
    right: vec4<f32>,
    up: vec4<f32>,
    toward: vec4<f32>,
    // one over how far each side and its depth reach
    over: vec4<f32>,
};
fn shadow_at(uv: vec2<f32>, d: f32) -> f32 {
    return textureSampleCompareLevel(shadow, shadow_sampler, uv, d);
}
fn sunlit(p: vec3<f32>, ng: vec3<f32>, px: f32) -> f32 {
    let q = p + ng * 0.10;
    let uv = vec2(dot(q, from_sun.right.xyz) - from_sun.right.w, dot(q, from_sun.up.xyz) - from_sun.up.w) * from_sun.over.xy;
    let d = (from_sun.toward.w - dot(q, from_sun.toward.xyz)) * from_sun.over.z - 0.00024;
    if any(uv < vec2(0.002)) || any(uv > vec2(0.998)) { return 1.0; }
    let k = max(1.0, px / from_sun.over.w * 0.6) / 4096.0;
    var s = shadow_at(uv, d) * 2.0;
    s += shadow_at(uv + vec2(0.94, 0.34) * k, d);
    s += shadow_at(uv + vec2(-0.34, 0.94) * k, d);
    s += shadow_at(uv + vec2(-0.94, -0.34) * k, d);
    s += shadow_at(uv + vec2(0.34, -0.94) * k, d);
    return s / 6.0;
}
