// What a leak is and how its water flies: shared by the spray that's drawn
// and the mist it feeds.
struct Leak {
    // where it leaves the wall, and how strong it is
    at: vec4<f32>,
    // which way it leaves, and how fast in metres a second
    out: vec4<f32>,
    // how long it has run, its own number, how many quads it draws
    more: vec4<f32>,
    // places along the crack the water comes from
    mouths: array<vec4<f32>, 12>,
};

fn thick(y: f32) -> f32 {
    return 13.7 + 128.0 * pow(clamp((210.0 - y) / 210.0, 1e-4, 1.1), 1.55);
}
// how far out from the wall a place is, and the way out
fn off_wall(p: vec3<f32>) -> vec4<f32> {
    let c = vec2(260.0 - p.x, -p.z);
    let r = length(c);
    let slope = thick(p.y - 0.5) - thick(p.y + 0.5);
    let n = normalize(vec3(c.x / r, slope, -c.y / r));
    return vec4(n, (260.0 - thick(p.y) - r) * n.x * r / max(c.x, 1.0));
}
