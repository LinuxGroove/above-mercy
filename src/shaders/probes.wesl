// ---- the light in the air down Main Street (tools/bake/town_light.py): from
// six sides, every four metres along it and three across, at two heights. The
// last of it is up on the hillside, for those who got there.
const AIR = vec3<f32>(117.0, 12.0, 9.0);

fn air_from(p: vec3<f32>, side: f32) -> vec3<f32> {
    let along = select(clamp((p.x - 880.0) / 4.0, 0.0, 114.0) + 0.5, 116.0, p.y > 40.0);
    let high = saturate((p.y - low(p.x) - 0.35) / 1.35);
    let across = clamp((p.z + 108.0) / 3.0, 0.0, 8.0) + 0.5;
    return textureSampleLevel(street_air, air_sampler, vec3(along, side * 2.0 + 0.5 + high, across) / AIR, 0.0).rgb;
}
// what falls on something that faces this way
fn air_on(p: vec3<f32>, n: vec3<f32>) -> vec3<f32> {
    let w = n * n;
    return air_from(p, select(1.0, 0.0, n.x > 0.0)) * w.x + air_from(p, select(3.0, 2.0, n.y > 0.0)) * w.y + air_from(p, select(5.0, 4.0, n.z > 0.0)) * w.z;
}
