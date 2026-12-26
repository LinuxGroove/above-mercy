// ---- both sides of Main Street, as smooth things there see them (the shader
// that uses this has the picture as `street`)
const YM = -96.0;

// what's across the street, along a way out of it
fn across(p: vec3<f32>, r: vec3<f32>, back: vec3<f32>) -> vec3<f32> {
    if abs(r.z) < 1e-3 || abs(p.z - YM) > 11.0 { return back; }
    let side = sign(r.z);
    let t = (YM + side * 10.6 - p.z) / r.z;
    let q = p + r * max(t, 0.0);
    let uv = vec2((q.x - 880.0) / 512.0, (q.y + 6.0) / 26.0);
    if uv.y < 0.0 || uv.y > 1.0 || uv.x < 0.0 || uv.x > 1.0 { return back; }
    let c = textureSampleLevel(street, street_sampler, vec2(uv.x, clamp(uv.y, 0.004, 0.996) * 0.5 + select(0.0, 0.5, side > 0.0)), 0.0);
    return mix(back, c.rgb * c.rgb * 8.0, smoothstep(0.4, 0.6, c.a));
}
// ---- the cars along it, for the road under them and its puddles (the
// picture of them from the side is `sides`, and what each is, `cars`)
fn parked(x: f32, side: f32) -> i32 {
    let k = i32(floor((x - 905.0) / 6.4 + 0.5));
    if k < 0 || k > 71 { return -1; }
    // one that's been hit isn't where it was
    let there = textureLoad(cars, vec2(k, select(8, 9, side > 0.0)), 0);
    return select(i32(there.x), 0, there.y > 0.0 && env.broke.x > there.y) - 1;
}
// how much of the light reaches the road here past the car over it
fn beside(p: vec3<f32>) -> f32 {
    let k = parked(p.x, sign(p.z - YM));
    if k < 0 { return 1.0; }
    let at = textureLoad(cars, vec2(k, 1), 0);
    let half_ = vec2(textureLoad(cars, vec2(k, 4), 0).w, textureLoad(cars, vec2(k, 5), 0).w);
    let q = (abs(p.xz - at.xz) - half_ * vec2(0.97, 0.90)) / vec2(0.42, 0.42);
    let out = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0);
    return mix(0.06, 1.0, smoothstep(-0.7, 1.7, out));
}
// a car standing between here and the shops: its colour, and whether there is one
fn car_in(p: vec3<f32>, r: vec3<f32>) -> vec4<f32> {
    let side = sign(r.z);
    let t = (YM + side * 4.12 - p.z) / r.z;
    if t < 0.0 || abs(r.z) < 0.02 { return vec4(0.0); }
    let q = p + r * t;
    let up = q.y - p.y;
    if up > 2.2 { return vec4(0.0); }
    let k = parked(q.x, side);
    if k < 0 { return vec4(0.0); }
    let at = textureLoad(cars, vec2(k, 1), 0);
    // they face the way they're driven
    let u = (q.x - at.x) * cos(at.w) / 6.0 + 0.5;
    if u < 0.0 || u > 1.0 { return vec4(0.0); }
    let model = textureLoad(cars, vec2(k, 3), 0).w;
    let v = (model + 1.0 - clamp(up / 2.25, 0.01, 0.99)) / (f32(textureDimensions(sides).y) / 96.0);
    let rest = textureSampleLevel(sides, sky_sampler, vec2(clamp(u, 0.01, 0.99) * 0.5, v), 0.0).rgb;
    let paint = textureSampleLevel(sides, sky_sampler, vec2(clamp(u, 0.01, 0.99) * 0.5 + 0.5, v), 0.0).rg;
    // lit by what falls on this side of it, and shining a little
    let l = textureLoad(cars, vec2(k, select(7, 6, (side < 0.0) == (cos(at.w) > 0.0))), 0).rgb / PI;
    let c = rest * rest + textureLoad(cars, vec2(k, 0), 0).rgb * paint.x * paint.x;
    return vec4((c + 0.03) * l, smoothstep(0.3, 0.7, paint.y));
}
