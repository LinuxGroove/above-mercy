// The river from the foot of the dam to past the town: brown green water over
// stones, clear at its edges, smooth in some reaches and ruffled in others,
// with the canyon and the town standing in it.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var sky: texture_2d<f32>;
@group(3) @binding(2) var sky_sampler: sampler;
// the canyon from above, then the valley: what it looks like and how high
@group(3) @binding(3) var above: texture_2d<f32>;
@group(3) @binding(4) var smp: sampler;
@group(3) @binding(5) var sun_map: texture_3d<f32>;
@group(3) @binding(6) var light_map: texture_3d<f32>;
@group(3) @binding(7) var valley: texture_2d<f32>;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;

struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
};
@vertex
fn vertex(@location(0) position: vec3<f32>) -> Out {
    var o: Out;
    o.p = position;
    // what's left of the lake stands over the town once the worst has gone by
    if env.broke.x > 60.0 { o.p.y = low(position.x) + 19.5 * fallen(env.broke.x); }
    o.clip = view.clip_from_world * vec4(o.p, 1.0);
    return o;
}
fn land(p: vec2<f32>) -> vec4<f32> {
    if p.x > 500.0 { return textureSampleLevel(valley, smp, vec2((p.x - 480.0) / 1280.0, (p.y + 400.0) / 800.0), 0.0); }
    return textureSampleLevel(above, smp, vec2((p.x + 1700.0) / 2200.0, (p.y + 1100.0) / 2200.0), 0.0);
}
// ripples going down with the water: how they lean it, and how much lean is in
// ones too small to see. Two lots take turns, so they never stretch
fn ripples(p: vec2<f32>, t: f32, wide: vec2<f32>, flow: vec2<f32>, ruffled: f32) -> vec3<f32> {
    var g = vec2(0.0);
    var lost = 0.0;
    for (var k = 0; k < 2; k++) {
        let a = fract(t / 5.0 + f32(k) * 0.5);
        let w = 1.0 - abs(a * 2.0 - 1.0);
        let at = p - flow * (a - 0.5) * 5.0 + f32(k) * 37.0;
        var f = 0.16;
        var h = 0.020;
        for (var i = 0; i < 6; i++) {
            // each size turned from the last, and on its way at its own speed
            let r = f32(i) * 2.399 + 0.4;
            let c = cos(r);
            let s = sin(r);
            let q = vec2(c * at.x - s * at.y, s * at.x + c * at.y) * f + vec2(t * sqrt(f) * 0.42, 0.0) + r * 9.0;
            let n = noise2(q);
            // seen at a slant, a spot is long one way and short the other
            let keep = 1.0 - smoothstep(0.25, 0.9, f * min(wide.x * 1.6, wide.y));
            let size = h * mix(1.0, ruffled, smoothstep(0.3, 1.2, f));
            g += vec2(c * n.y + s * n.z, -s * n.y + c * n.z) * size * keep * w;
            lost += size * size * 0.30 * (1.0 - keep) * w;
            f *= 2.1;
            h *= 1.08;
        }
    }
    return vec3(g, lost);
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    let t = env.sun.w;
    let to = view.world_position.xyz - p;
    let dist = length(to);
    let v = to / dist;
    // how big a dot is on the water, across and away
    let size = length(fwidth(p)) * 0.7;
    let wide = vec2(max(size * abs(v.y), 1e-4), max(size, 1e-4));

    let flooded = env.broke.x > 60.0;
    var here = land(p.xz);
    // the town is still on the map, and most of it has gone
    let town = flooded && p.x > 860.0;
    let stands = here.a;
    if town { here.a = min(here.a, low(p.x)); }
    let deep = max(p.y - here.a, 0.0);
    // rapids under the dam, a steady glide by the town
    let near = 1.0 - smoothstep(130.0, 460.0, p.x);
    let shoal = 1.0 - smoothstep(0.25, 1.1, deep);
    let gust = smoothstep(-0.25, 0.45, noise2(p.xz / vec2(95.0, 38.0) - vec2(t * 0.02, 0.0)).x + 0.45 * noise2(p.xz / 21.0 + t * 0.03).x);
    var ruffled = mix(0.25, 1.35, gust) + 1.6 * near + 0.9 * shoal;
    if flooded { ruffled += 0.7; }
    let flow = vec2(1.7 + 3.0 * near + select(0.0, 1.6, flooded), 0.0) * (0.35 + 0.65 * smoothstep(0.0, 2.0, deep));
    let w = ripples(p.xz, t, wide, flow, ruffled);
    // slow water welling up from below, which bends what's seen in it
    let well = noise2((p.xz - vec2(t * 1.2, 0.0)) / vec2(17.0, 9.0)).yz * vec2(0.010, 0.014);
    let n = normalize(vec3(-w.x - well.x, 1.0, -w.y - well.y));
    let rough = sqrt(0.0006 + w.z * 2.0);

    var r = reflect(-v, n);
    // the backs of waves can't be seen at a slant, only their near faces
    r.y = max(r.y, 0.015) + rough * 1.5 * (1.0 - v.y);
    r = normalize(r);
    let nv = max(dot(n, v), 0.02);
    let fr = 0.02 + 0.98 * pow(1.0 - nv, 5.0) / (1.0 + 11.0 * rough);
    var back = sky_at(sky, sky_sampler, r, 1.0 + rough * 16.0);
    var s = 2.5 + dist * 0.006;
    var was = 0.0;
    var over = 1.0;
    for (var k = 0; k < 24; k++) {
        let q = p + r * s;
        if q.y > 420.0 || q.x > 1750.0 { break; }
        let m = land(q.xz);
        if m.a > q.y {
            // part way back to where it was still over it
            let mid = p + r * mix(was, s, saturate(over / (over + m.a - q.y)));
            let c = land(mid.xz).rgb;
            back = mix(back, mix(c, m.rgb, 0.4) * vec3(0.62, 0.66, 0.70), smoothstep(0.0, 1.5 + s * rough * 0.5, m.a - q.y + 0.6));
            break;
        }
        was = s;
        over = q.y - m.a;
        s = s * 1.26 + 0.8;
    }

    // the sun, and the light of everything else
    let g = (p + vec3(0.0, 3.0, 0.0) - env.grid.xyz) / env.grid.w / env.cells.xyz;
    var sun = 1.0;
    if all(g > vec3(0.0)) && all(g < vec3(1.0)) { sun = textureSampleLevel(sun_map, smp, g, 0.0).r; }
    else { sun = sunlit(p, vec3(0.0, 1.0, 0.0), size); }
    let amb = mix(textureSampleLevel(light_map, smp, clamp(g, vec3(0.0), vec3(1.0)), 0.0).rgb, vec3(1.15, 1.25, 1.45), smoothstep(600.0, 760.0, p.x));
    let day = amb * 1.2 + env.sun_color.rgb * sun * 0.13;

    // stones on the bottom, wet and dark, going green and then brown with depth
    let look = p.xz - v.xz / max(v.y, 0.25) * deep * 0.7 + w.xy * deep * 3.0;
    let stones = 0.55 + 0.9 * (0.5 + noise2(look * 0.9).x * 0.5 + noise2(look * 2.7).x * 0.45 * saturate(1.0 - size * 3.0) + noise2(look * 7.0).x * 0.35 * saturate(1.0 - size * 8.0));
    let bottom = min(here.rgb, vec3(2.0)) * 0.42 * stones * vec3(0.95, 1.0, 0.88);
    let clear = exp(-deep * (1.0 + 0.5 / max(v.y, 0.2)) * vec3(0.95, 0.62, 0.80));
    var silt = vec3(0.010, 0.046, 0.038) * (0.85 + 0.3 * gust);
    // the flood is the valley's own earth, thicker in some coils than others
    let coil = noise2((p.xz + noise2(p.xz / 31.0 - vec2(t * 0.05, 0.0)).yz * 26.0 - vec2(t * 2.2, 0.0)) / vec2(34.0, 13.0)).x;
    if flooded { silt = vec3(0.128, 0.097, 0.066) * (0.95 + 0.35 * coil); }
    let body = mix(silt * day, bottom, select(clear, pow(clear, vec3(6.0)), flooded));
    var c = mix(body, back, fr);
    c += ggx(n, v, env.sun.xyz, max(sqrt(rough), 0.10), vec3(0.02)) * env.sun_color.rgb * sun;

    // broken water: under the dam nearly all over, by the town only where it
    // runs thin over stones, and a line of bubbles along the edge
    let bend = noise2(p.xz / 19.0).yz * 6.0;
    let q = p.xz + bend;
    let fine = 1.0 - smoothstep(0.15, 0.6, size);
    let f = noise2(vec2(q.x * 0.13 - t * 0.9, q.y * 0.20)).x + 0.55 * noise2(vec2(q.x * 0.41 - t * 1.9, q.y * 0.52)).x + 0.40 * noise2(vec2(p.x * 1.5 - t * 3.2, p.z * 1.8)).x * fine + 0.30 * noise2(vec2(p.x * 4.1 - t * 6.0, p.z * 4.6)).x * fine;
    let riffle = smoothstep(0.75, 0.30, deep) * smoothstep(0.06, 0.25, deep) * smoothstep(-0.1, 0.35, noise2(p.xz / 41.0 + 4.0).x);
    let much = max(near * 0.62, riffle * 0.34);
    let white = smoothstep(0.80 - much, 1.15 - much, f + 0.25) * step(0.02, much);
    // scum the flood carries, drawn out in lines that fold round each other,
    // and torn water behind and in front of whatever still stands
    var scum = 0.0;
    if flooded {
        let fold = noise2(p.xz / 23.0 - vec2(t * 0.07, 0.0)).yz * 11.0 + noise2(p.xz / 7.0 - vec2(t * 0.16, 0.0)).yz * 2.2;
        let u = p.xz + fold - vec2(t * 2.4, 0.0);
        let line = 1.0 - abs(noise2(u / vec2(29.0, 8.0)).x * 2.4);
        let bits = 0.55 + 0.45 * noise2(u * 0.9).x + 0.5 * noise2(u * 2.7).x * fine + 0.35 * noise2(u * 7.0).x * fine;
        scum = smoothstep(0.62, 1.0, line) * smoothstep(0.35, 0.95, bits) * 0.62;
        // how long since it went round something, felt out up the valley, each
        // way a little to the side as eddies wander
        var wake = 0.0;
        let wander = noise2(p.xz / 6.0 - vec2(t * 0.35, 0.0)).x * 2.6 + noise2(p.xz / 1.9 - vec2(t * 0.9, 0.0)).x * 0.8;
        for (var k = 0; k < 6; k++) {
            let back_ = 0.8 + f32(k) * 2.3;
            let q_ = p.xz - vec2(back_ + wander * 0.4, wander * (0.25 + 0.16 * f32(k)));
            wake = max(wake, smoothstep(-0.8, 1.2, land(q_).a - p.y) * (1.0 - back_ / 15.5));
        }
        wake = max(wake, smoothstep(-0.8, 1.2, land(p.xz + vec2(1.6 + 0.5 * wander, 0.0)).a - p.y));
        wake *= mix(0.45, 1.0, smoothstep(0.10, 0.75, noise2(p.xz / vec2(9.0, 3.0) - vec2(t * 0.25, 0.0)).x + 0.30 * noise2(p.xz / vec2(2.6, 1.1) - vec2(t * 0.6, 0.0)).x + 0.45));
        scum = max(scum, 0.66 * wake * smoothstep(0.25, 1.15, bits + 0.30 * wake));
    }
    let edge = smoothstep(0.16, 0.03, abs(deep - 0.10)) * smoothstep(0.1, 0.55, noise2(p.xz * 1.1 - vec2(t * 0.4, 0.0)).x + 0.45 * noise2(p.xz * 3.7).x) * 0.35 * fine;
    c = mix(c, vec3(0.70, 0.72, 0.70) / PI * (amb * PI + env.sun_color.rgb * sun * 0.5), saturate(white * 0.8 + edge) * select(1.0, 0.8, flooded));
    if flooded { c = mix(c, vec3(0.50, 0.44, 0.36) / PI * (amb * PI + env.sun_color.rgb * sun * 0.5), scum); }
    // no hard line where it meets the bank: it thins to wet stones
    c = mix(here.rgb * 0.45, c, smoothstep(0.0, 0.14 + size * 0.05, deep));
    return vec4(c, 0.35);
}
