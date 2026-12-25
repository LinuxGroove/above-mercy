// The lake and the river: ripples as slopes, the sky and the canyon walls in
// them (the walls found by walking the map from above), and the sun's glitter.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var sky: texture_2d<f32>;
@group(3) @binding(2) var sky_sampler: sampler;
@group(3) @binding(3) var above: texture_2d<f32>;
@group(3) @binding(4) var smp: sampler;
@group(3) @binding(5) var sun_map: texture_3d<f32>;
@group(3) @binding(6) var light_map: texture_3d<f32>;

struct In {
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    // which way its surface faces, and how hard it's being pulled
    @location(1) fall: vec4<f32>,
    // round the wall and back from it
    @location(2) q: vec2<f32>,
};
// how far the lake has dropped at a place on it
fn drawn(p: vec3<f32>) -> vec2<f32> {
    let w = round_wall(env, p);
    let back = max(length(vec2(260.0 - p.x, p.z)) - 260.0, 0.0);
    let beside = max(max(-46.0 - w, w - 64.0), 0.0);
    let off = length(vec2(beside, back));
    // the road has to go before the top of the lake can
    let t = env.broke.x - off / 28.0;
    let c = clamp(w, -45.0, 63.0);
    let gone = smoothstep(0.0, 14.0, hole(c, t).y - 196.0);
    let deep_ = max(199.0 - brim(c, t).y, 0.0) * gone;
    let k = exp(-pow(off / 34.0, 1.6));
    let all_ = smoothstep(2.0, 9.0, t);
    return vec2(deep_ * k + 3.0 * exp(-off / 60.0) * all_, saturate(gone * exp(-off / 45.0)));
}
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    o.p = v.position;
    o.fall = vec4(0.0, 1.0, 0.0, 0.0);
    if env.broke.x >= 0.0 && v.position.y > 100.0 && v.position.x > -900.0 {
        let a = drawn(v.position);
        let x = drawn(v.position + vec3(1.0, 0.0, 0.0)).x;
        let z = drawn(v.position + vec3(0.0, 0.0, 1.0)).x;
        o.p.y -= a.x;
        o.fall = vec4(normalize(vec3(x - a.x, 1.0, z - a.x)), a.y);
        o.q = vec2(round_wall(env, v.position), length(vec2(260.0 - v.position.x, v.position.z)));
    }
    o.clip = view.clip_from_world * vec4(o.p, 1.0);
    return o;
}
fn map_uv(p: vec2<f32>) -> vec2<f32> {
    return vec2((p.x + 1700.0) / 2200.0, (p.y + 1100.0) / 2200.0);
}
fn waves(p: vec2<f32>, t: f32, px: f32, calm: f32) -> vec3<f32> {
    // slope, and how much slope is lost to waves too small to see
    var g = vec2(0.0);
    var lost = 0.0;
    var f = 0.028;
    var a = 0.017;
    let wind = normalize(vec2(0.8, 0.35));
    for (var i = 0; i < 9; i++) {
        let r = f32(i) * 1.9;
        let c = cos(r * 0.23) ;
        let s = sin(r * 0.23);
        let q = vec2(c * p.x - s * p.y, s * p.x + c * p.y);
        let speed = sqrt(9.8 / f) * 0.13;
        let n = noise2(q * f * vec2(1.0, 1.55) + wind * t * speed * f + r);
        let keep = 1.0 - smoothstep(0.18, 0.6, px * f);
        let d = vec2(c * n.y + s * n.z * 1.55, -s * n.y + c * n.z * 1.55) * a;
        g += d * keep;
        lost += a * a * 0.16 * (1.0 - keep);
        f *= 1.93;
        a *= 1.13;
    }
    return vec3(g * calm, lost * calm * calm);
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    let t = env.sun.w;
    let to = view.world_position.xyz - p;
    let dist = length(to);
    let v = to / dist;
    let river = p.y < 100.0;
    let px = length(fwidth(p.xz));
    // gusts darken the water in patches
    let gust = 0.55 + 0.7 * smoothstep(-0.3, 0.5, noise2(p.xz / 210.0 + t * 0.012).x + 0.5 * noise2(p.xz / 70.0 - t * 0.02).x);
    let w = waves(p.xz, t, px, select(gust, mix(2.6, 1.3, smoothstep(420.0, 800.0, p.x)), river));
    // drawn down where it pours out, and pulled into streaks
    let pull = i.fall.w;
    let rush = noise2(vec2(i.q.x / 2.6, (i.q.y - t * 17.0) / 22.0)) * vec3(1.0, 0.38, 0.045) + noise2(vec2(i.q.x / 0.8, (i.q.y - t * 19.0) / 7.0)) * vec3(0.5, 0.6, 0.07);
    let moves = pull * 0.7;
    let n = normalize(i.fall.xyz + vec3(-w.x, 0.0, -w.y) * (1.0 + pull) + vec3(rush.z, 0.0, rush.y) * pull * 0.35);
    let rough = sqrt(0.02 * 0.02 + w.z * 2.0);
    var r = reflect(-v, n);
    r.y = max(r.y, 0.02);
    r = normalize(r);
    let nv = max(dot(n, v), 0.02);
    // rough water at a slant shows its near faces, so it never mirrors fully
    let fr = 0.02 + 0.98 * pow(1.0 - nv, 5.0) / (1.0 + 8.0 * rough);
    var back = sky_at(sky, sky_sampler, r, 1.5 + rough * 14.0);
    if !river && pull < 0.5 {
        // walk away over the map until the canyon stands in the way
        var s = 6.0 + dist * 0.01;
        for (var k = 0; k < 26; k++) {
            let q = p + r * s;
            let m = textureSampleLevel(above, smp, map_uv(q.xz), 0.0);
            if m.a > q.y {
                back = m.rgb * 0.92;
                break;
            }
            s *= 1.19;
            if q.y > 900.0 { break; }
        }
    } else {
        back = mix(back, textureSampleLevel(light_map, smp, (p + vec3(0.0, 12.0, 0.0) - env.grid.xyz) / env.grid.w / env.cells.xyz, 0.0).rgb, 0.55);
    }
    let g = (mix(p + vec3(0.0, 3.0, 0.0), outside(env, p), saturate(pull * 2.0)) - env.grid.xyz) / env.grid.w / env.cells.xyz;
    var sun = 1.0;
    if all(g > vec3(0.0)) && all(g < vec3(1.0)) { sun = textureSampleLevel(sun_map, smp, g, 0.0).r; }
    let amb = textureSampleLevel(light_map, smp, clamp(g, vec3(0.0), vec3(1.0)), 0.0).rgb;
    // the light that comes back up out of deep water
    let deep = select(vec3(0.010, 0.030, 0.034), vec3(0.030, 0.045, 0.040), river);
    let body = deep * (amb * 1.2 + env.sun_color.rgb * sun * 0.12);
    var c = mix(body, back, fr);
    c += ggx(n, v, env.sun.xyz, max(sqrt(rough), 0.09), vec3(0.02)) * env.sun_color.rgb * sun;
    if pull > 0.0 {
        let streak = smoothstep(0.25, 0.8, rush.x + pull * 0.35);
        c = mix(c, vec3(0.75, 0.77, 0.76) / PI * (amb * PI + env.sun_color.rgb * sun * 0.4), streak * pull * 0.35);
    }
    if river {
        // white water below the falls
        let bend = noise2(p.xz / 19.0).yz * 7.0;
        let q = p.xz + bend;
        let f = noise2(vec2(q.x * 0.10 - t * 1.1, q.y * 0.17)).x + 0.6 * noise2(vec2(q.x * 0.33 - t * 2.0, q.y * 0.45)).x + 0.4 * noise2(vec2(p.x * 1.1 - t * 3.0, p.z * 1.6)).x * (1.0 - smoothstep(0.2, 0.7, px));
        // rapids under the dam, only a riffle here and there by the town
        let near = 1.0 - smoothstep(130.0, 420.0, p.x);
        let calm = smoothstep(420.0, 800.0, p.x) * (0.75 - 0.55 * smoothstep(0.1, 0.5, noise2(p.xz / 60.0 + 4.0).x));
        let k = smoothstep(0.25 - near * 0.45 + calm * 0.6, 0.75 - near * 0.3 + calm * 0.6, f);
        c = mix(c, vec3(0.78, 0.8, 0.8) / PI * (amb * PI + env.sun_color.rgb * sun * 0.5), k * 0.85);
    }
    return vec4(c, moves);
}
