// The lake coming through: the thick of the falling water as one sheet that
// tears into billows, and the canyon's floor under it, all white water.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var sky: texture_2d<f32>;
@group(3) @binding(2) var sky_sampler: sampler;
@group(3) @binding(3) var sun_map: texture_3d<f32>;
@group(3) @binding(4) var light_map: texture_3d<f32>;
@group(3) @binding(5) var smp: sampler;
@group(3) @binding(6) var foam: texture_2d<f32>;
@group(3) @binding(7) var foam_sampler: sampler;

struct In {
    // the fall: round the wall, and seconds since it went over. The floor:
    // along the canyon and across it. The front: across the valley, and along
    // its shape from the foot. z is 1 for the floor and 2 for the front.
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) @invariant clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) n: vec3<f32>,
    // the water's own place, which it carries with it, and its foam
    @location(2) q: vec3<f32>,
    // how deep in the billows it is, and whether it's there at all
    @location(3) h: vec2<f32>,
    @location(4) @interpolate(flat) floor_: f32,
};
fn fbm3(p: vec3<f32>, n: i32) -> f32 {
    var s = 0.0;
    var a = 0.5;
    var q = p;
    for (var i = 0; i < n; i++) {
        s += a * (noise3(q) * 2.0 - 1.0);
        q = q * 2.1 + 13.1;
        a *= 0.55;
    }
    return s;
}
// one round lump after another, 0 in the creases between them
fn lump(q: vec3<f32>) -> f32 {
    return 1.0 - exp(-abs(noise3(q) * 2.0 - 1.0) * 3.4);
}
struct Bit {
    p: vec3<f32>,
    foam: f32,
    high: f32,
    here: f32,
};
fn falling(w: f32, a: f32) -> Bit {
    var o: Bit;
    let since = env.broke.x;
    let tt = max(a, 0.0);
    // when this bit of it went over
    let left = since - tt;
    let b = brim(w, left);
    o.here = min(b.y - b.x - 1.0, left * 4.0);
    // lumps go over together and stay together as they fall, slowly turning
    let lump = vec3(w / 14.0, left * 1.15, tt * 0.33);
    let bil = abs(fbm3(lump, 4)) * 1.5;
    let fine = abs(fbm3(vec3(w / 4.2, left * 3.1, tt * 0.8) + 9.0, 3)) * 1.5;
    let much = saturate(tt / 2.2);
    let edge = saturate(min(w + 47.5, 66.0 - w) / 9.0);
    let speed = 23.0 * (1.0 + 0.22 * (noise2(vec2(w / 16.0, left * 0.25)).x * 2.0));
    var r = 260.0 - speed * tt * (0.55 + 0.45 * edge);
    if a < 0.0 { r = 260.0 - a * 20.0; }
    let y = b.y - 1.5 - 4.9 * tt * tt;
    let lift = much * (bil * 13.0 + fine * 4.0 - 2.0);
    o.p = place(env, w * (1.0 + 0.10 * tt), y + much * bil * 5.0, r);
    let phi = w * env.broke.y / 215.0;
    o.p += vec3(cos(phi), 0.0, sin(phi)) * lift;
    o.foam = clamp(-0.25 + tt * 0.9 + (fine - 0.2) * 1.5, -0.4, 1.2);
    // a front that has only just broken out is all torn
    o.foam += 0.9 * (1.0 - smoothstep(0.2, 2.5, left));
    o.high = saturate(bil * 1.4 + fine * 0.5);
    return o;
}
fn running(x: f32, z: f32) -> Bit {
    var o: Bit;
    // the first of it lands about four seconds after, then runs
    let since = env.broke.x - 3.6;
    let front = 100.0 + since * 34.0 + 16.0 * noise2(vec2(z / 30.0, since * 0.3)).x;
    let back = 100.0 - max(since, 0.0) * 40.0;
    let full = saturate((front - x) / 45.0) * saturate((x - back) / 25.0 + 0.2) * step(0.0, since);
    let t = env.sun.w;
    let base = 26.0 * exp(-(x - 60.0) * (x - 60.0) / 22500.0) + 6.0 - x * 0.008;
    // it all goes one way, the big waves slower than what rides on them
    let w1 = abs(fbm3(vec3((x - t * 17.0) / 34.0, z / 24.0, t * 0.22), 5)) * 1.5;
    let w2 = fbm3(vec3((x - t * 25.0) / 6.0, z / 5.0, t * 0.6), 3);
    let rush = 1.0 + 0.7 * smoothstep(60.0, 0.0, front - x);
    let lift = (w1 * 17.0 * rush + w2 * 2.2);
    let y = -8.6 + (base + 8.0 + lift) * pow(full, 0.6);
    o.p = vec3(x, y, z);
    o.foam = clamp(1.15 - (x - 60.0) / 330.0 + lift / 22.0 - 0.2, 0.0, 1.3);
    o.high = saturate(w1 * 1.6 + w2 * 0.4 + 0.1);
    o.here = full * 20.0 - 0.1;
    return o;
}
// the front of it going down the valley, a wall of lumps rolling over
fn rolling(z: f32, s: f32) -> Bit {
    var o: Bit;
    let t = env.broke.x;
    let c = ridden(t, z, s);
    let mid = front_x(t);
    let grown = smoothstep(6.5, 13.0, t);
    // further back it only runs, brown and streaked
    let run = smoothstep(55.0, 150.0, s);
    let amp = saturate(s / 6.0) * (1.0 - 0.72 * run);
    // lumps are left behind slowly and climb the face as they go
    let g = vec3(c.p.x - mid * 0.80, c.p.y - t * 3.2, z);
    // rolled over on itself: round lumps with sharp creases between them, big
    // ones carrying smaller ones, all of it bent by slower eddies
    let e = g / 26.0 + vec3(0.0, 0.0, t * 0.07);
    let bend = vec3(noise3(e), noise3(e + 31.0), noise3(e + 67.0)) - 0.5;
    let h = g + bend * vec3(14.0, 14.0, 14.0);
    let q1 = lump(h / vec3(19.0, 15.0, 19.0) + vec3(0.0, 0.0, t * 0.05));
    let q2 = lump(h / vec3(7.4, 6.0, 7.4) + vec3(3.0, 0.0, t * 0.12));
    let q3 = lump(h / vec3(3.1, 2.6, 3.1) + vec3(0.0, 5.0, t * 0.26));
    let q4 = lump(h / vec3(1.5, 1.3, 1.5) + vec3(7.0, 0.0, t * 0.5));
    let d = (q1 * 6.6 + q2 * 3.0 * (0.35 + q1) + q3 * 1.25 * (0.3 + q2) + q4 * 0.5 * q3 - 4.6) * amp;
    o.p = c.p + c.n * d;
    o.p.y -= (1.0 - grown) * 30.0;
    let hollow = saturate(1.0 - q1 * 1.7) * 0.45 + saturate(1.0 - q2 * 1.6) * 0.40 + saturate(1.0 - q3 * 1.5) * 0.25;
    o.foam = clamp(0.36 + s / 60.0 * 0.12 - hollow * 0.75 + mix(0.75, 1.1, run) * fbm3(vec3(z / 11.0, (s - t * 5.0) * 0.30 / 11.0, 4.0), 4) - 0.66 * run, -0.6, 1.2);
    o.high = 1.0 - hollow;
    // where the lake is still landing it's its own water
    o.here = select(-1.0, min(c.p.x - 130.0, 20.0), t > 6.5);
    return o;
}
// well outside the picture, with room for how far the lumps and the next
// corner along can be from here
fn unseen(p: vec3<f32>, room: f32) -> bool {
    let c = view.clip_from_world * vec4(p, 1.0);
    let m = view.clip_from_world;
    let w = c.w + room;
    let x = room * length(vec3(m[0].x, m[1].x, m[2].x));
    let y = room * length(vec3(m[0].y, m[1].y, m[2].y));
    return w < 0.0 || abs(c.x) > w + x || abs(c.y) > w + y;
}
fn front_unseen(at: vec2<f32>) -> bool {
    let t = env.broke.x;
    return t <= 6.5 || unseen(ridden(t, at.x, at.y).p, 18.0 + 0.05 * at.y + 30.0 * (1.0 - smoothstep(6.5, 13.0, t)));
}
struct Depth {
    @builtin(position) @invariant clip: vec4<f32>,
};
// only how far off the front is, before anything is coloured, so what it
// covers never is. The sums have to be the same as `vertex`'s.
@vertex
fn depth(v: In) -> Depth {
    var o: Depth;
    o.clip = vec4(0.0, 0.0, -1.0, 1.0);
    if env.broke.x < 0.0 || v.position.z < 1.5 || front_unseen(v.position.xy) { return o; }
    let a = rolling(v.position.x, v.position.y);
    o.clip = view.clip_from_world * vec4(a.p, 1.0);
    // where it's still tearing, with holes in it, it hides nothing: endlessly
    // far off, and what's between here and there behind the real thing
    if a.here < 6.0 { o.clip.z = 0.0; }
    return o;
}
@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    if env.broke.x < 0.0 {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    // the sums below are dear, so no corner does them that can't be seen: what's
    // beside or behind the camera, or hasn't come down the canyon yet
    let since = env.broke.x;
    var skip = v.position.z < 0.5 && v.position.y > since + 1.3;
    if v.position.z > 1.5 { skip = front_unseen(v.position.xy); }
    if skip {
        o.clip = vec4(0.0, 0.0, -1.0, 1.0);
        return o;
    }
    var a: Bit;
    var b: Bit;
    var c: Bit;
    if v.position.z < 0.5 {
        a = falling(v.position.x, v.position.y);
        b = falling(v.position.x + 0.7, v.position.y);
        c = falling(v.position.x, v.position.y + 0.03);
        o.n = normalize(cross(c.p - a.p, b.p - a.p) * env.broke.y);
        o.q = vec3(v.position.x, env.broke.x - v.position.y, a.foam);
        // it's what runs off the land after, not a lid on it
        if v.position.y < 0.0 { o.q.z = -0.4; }
    } else if v.position.z > 1.5 {
        a = rolling(v.position.x, v.position.y);
        b = rolling(v.position.x + 0.45, v.position.y);
        c = rolling(v.position.x, v.position.y + 0.45);
        o.n = normalize(cross(b.p - a.p, c.p - a.p));
        o.q = vec3(v.position.x, v.position.y, a.foam);
    } else {
        a = running(v.position.x, v.position.y);
        b = running(v.position.x + 0.9, v.position.y);
        c = running(v.position.x, v.position.y + 0.9);
        o.n = normalize(cross(c.p - a.p, b.p - a.p));
        o.q = vec3(v.position.x, v.position.y, a.foam);
    }
    o.p = a.p;
    o.h = vec2(a.high, a.here);
    o.floor_ = v.position.z;
    o.clip = view.clip_from_world * vec4(a.p, 1.0);
    return o;
}
// a tile of froth `size` metres across: how much foam, which way it leans and
// how high it stands
fn froth(q: vec2<f32>, size: f32) -> vec4<f32> {
    let f = textureSample(foam, foam_sampler, q / size);
    return vec4(f.r, (f.gb * 2.0 - 1.0), f.a);
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    let eye = view.world_position.xyz;
    let t = env.sun.w;
    let floor_ = i.floor_ > 0.5 && i.floor_ < 1.5;
    let front = i.floor_ > 1.5;
    // its own coordinates in metres: across, and along the way it goes
    var q = vec2(i.q.x, -i.q.y * 14.0);
    if floor_ { q = vec2(i.q.y, i.q.x - t * 20.0); }
    if front { q = vec2(i.q.x, i.q.y - t * 5.0); }
    let edge = noise2(q * 0.35).x + 0.5 * noise2(q * 1.1).x;
    if i.h.y < edge * 3.0 + 0.4 { discard; }
    let px = max(length(dpdx(p)), length(dpdy(p)));
    // drawn out along the fall, and always folding into itself: big curls,
    // with smaller ones sliding over them
    let l = q * vec2(1.0, select(0.55, 0.85, front || floor_));
    let bend = noise2(l * 0.11 + t * 0.15).yz * 1.4;
    let f1 = froth(l + bend, 23.0);
    let f2 = froth(vec2(l.y, -l.x) + bend * 0.6 + vec2(t * 0.9, t * -0.6), 7.3);
    let f3 = froth(l + f1.yz * 0.5 + vec2(t * -0.5, t * 0.8), 2.1);
    let more = f1.x * 0.5 + f2.x * 0.32 + f3.x * 0.18;
    let high = f1.w * 0.4 + f2.w * 0.36 + f3.w * 0.24;
    let r = vec3(more, f1.yz * 0.7 + vec2(-f2.z, f2.y) * 0.75 + f3.yz * 0.6);
    var ng = normalize(i.n);
    if dot(ng, eye - p) < 0.0 && !floor_ { ng = -ng; }
    let up = select(vec3(0.0, 1.0, 0.0), vec3(1.0, 0.0, 0.0), floor_ || (front && abs(ng.y) > 0.75));
    let tu = normalize(cross(up, ng));
    let tv = cross(ng, tu);
    let k = i.q.z + (r.x - 0.42) * select(1.5, 2.3, front);
    let white = smoothstep(0.02, 0.62, k);
    var s: Surface;
    s.p = p;
    s.ng = ng;
    s.n = normalize(ng - (tu * r.y + tv * r.z) * mix(0.12, 0.62, white));
    s.albedo = mix(vec3(0.030, 0.056, 0.046), vec3(0.78, 0.775, 0.75), white);
    s.rough = mix(0.10, 0.70, white);
    if front {
        // brown with the valley's own earth
        s.albedo = mix(vec3(0.085, 0.068, 0.050), vec3(0.60, 0.575, 0.53), white);
        s.rough = mix(0.32, 0.75, white);
    }
    s.metal = 0.0;
    let at = outside(env, p);
    let g = (at - env.grid.xyz) / env.grid.w / env.cells.xyz;
    s.sun = textureSampleLevel(sun_map, smp, g, 0.0).r;
    s.ambient = textureSampleLevel(light_map, smp, g, 0.0).rgb * PI * (0.85 + 0.35 * s.n.y);
    s.ao = 0.8;
    s.bent = normalize(ng + vec3(0.0, 0.6, 0.0));
    // the troughs between billows see less of the sky
    let trough = mix(0.42, 1.0, smoothstep(0.0, 0.65, i.h.x)) * mix(0.40, 1.0, smoothstep(0.30, 0.66, high));
    s.hollow = mix(1.0, trough, 0.4 + 0.6 * white);
    var c = shade(env, sky, sky_sampler, s, eye);
    // foam is lit through as well as on
    c += s.albedo / PI * env.sun_color.rgb * s.sun * white * 0.10 * trough;
    return vec4(c, 0.85);
}
