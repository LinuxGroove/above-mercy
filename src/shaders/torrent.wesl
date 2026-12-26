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
// the front as it was worked out by tools/bake/front_sim.py: how far each spot
// stands off a slanted plane, and how torn, how fast and whether it's there
@group(3) @binding(8) var shape: texture_3d<f32>;
@group(3) @binding(9) var shape_sampler: sampler;
@group(3) @binding(10) var churn: texture_3d<f32>;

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
    // the front: how much sky and sun its own water lets by
    @location(5) over: vec2<f32>,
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
    // level with the lake where it leaves it, so the one becomes the other
    let y = b.y + 0.9 + a * select(0.0, 6.0, a < 0.0) - 4.9 * tt * tt;
    let lift = much * (bil * 13.0 + fine * 4.0 - 2.0);
    o.p = place(env, w * (1.0 + 0.10 * tt), y + much * bil * 5.0, r);
    let phi = w * env.broke.y / 215.0;
    o.p += vec3(cos(phi), 0.0, sin(phi)) * lift;
    o.foam = clamp(-0.75 + tt * 1.25 + (fine - 0.2) * 1.5 * saturate(tt), -0.75, 1.2);
    // a front that has only just broken out is all torn
    o.foam += 1.5 * (1.0 - smoothstep(0.6, 3.2, left));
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
    // further down it's the front's own water that's seen, and this is under it
    let under = 34.0 * smoothstep(200.0, 340.0, x) * smoothstep(9.0, 13.5, env.broke.x);
    let y = -8.6 + (base + 8.0 + lift) * pow(full, 0.6) - under;
    o.p = vec3(x, y, z);
    o.foam = clamp(1.15 - (x - 60.0) / 330.0 + lift / 22.0 - 0.2, 0.0, 1.3);
    o.high = saturate(w1 * 1.6 + w2 * 0.4 + 0.1);
    o.here = full * 20.0 - 0.1;
    return o;
}
// ---- the front of it going down the valley
// what a spot on it is like: how far off the slanted plane, and how torn it is,
// how fast it goes down the valley and up, and whether there's water at all
fn sheet(z: f32, a: f32) -> vec3<f32> {
    return vec3((z + 96.0) / FRONT_WIDE + 0.5, (a - FRONT_FROM) / FRONT_TALL, env.broke.x / FRONT_LONG);
}
fn off_plane(z: f32, a: f32) -> f32 {
    return textureSampleLevel(shape, shape_sampler, sheet(z, a), 0.0).r;
}
// how much of it is the water that only runs, behind the front
fn runs(a: f32) -> f32 {
    return smoothstep(FRONT_FROM + FRONT_TALL - 16.0, FRONT_FROM + FRONT_TALL - 3.0, a);
}
fn rolling(z: f32, a: f32) -> Bit {
    var o: Bit;
    let t = env.broke.x;
    let mid = front_x(t);
    let run = runs(a);
    var h = 0.0;
    var c = vec4(0.12, 0.45, 0.5, 1.0);
    if run < 1.0 {
        h = off_plane(z, a);
        c = textureSampleLevel(churn, shape_sampler, sheet(z, a), 0.0);
    }
    if run > 0.0 {
        // flat, but for the waves it's left with
        let level = mix(19.8, 24.0, smoothstep(100.0, 400.0, a));
        let x = a * FRONT_UP.x - (max((mid - 645.0) / 525.0, 1.0) - 0.4) * max(a - 62.0, 0.0);
        let g = vec3((x + t * 6.0) / 24.0, z / 17.0, t * 0.16);
        let w = (noise3(g) + 0.5 * noise3(g * 2.3 + 7.0) + 0.28 * noise3(g * 5.1 + 3.0) + 0.14 * noise3(g * 11.0) - 0.96) * 2.6;
        h = mix(h, (level + w - a * FRONT_UP.y) / FRONT_OUT.y, run);
        c = mix(c, vec4(0.10 + 0.20 * saturate(w), 0.45, 0.5, 1.0), run);
    }
    // what's smaller than its cells: little lumps that ride along
    let r = front_at(t, mid, z, a, h);
    let g = vec3(r.x - mid * 0.93, r.y - t * 1.5, z);
    let n1 = noise3(g / vec3(2.6, 2.1, 2.6) + vec3(0.0, 0.0, t * 0.5));
    let n2 = noise3(g / vec3(1.15, 1.0, 1.15) + vec3(7.0, 0.0, t * 0.9));
    let fine = (n1 - 0.5) * 1.1 + (n2 - 0.5) * 0.55 * (0.4 + n1);
    h += fine * (0.25 + 0.75 * saturate(c.r * 1.3)) * (1.0 - 0.6 * run);
    o.p = front_at(t, mid, z, a, h);
    o.p.y -= (1.0 - smoothstep(6.5, 13.0, t)) * 26.0;
    o.foam = c.r + fine * 0.10;
    o.high = 1.0;
    // where the lake is still landing it's its own water
    o.here = select(-1.0, min(o.p.x - 130.0, c.a * 9.0 - 1.5), t > 6.5);
    return o;
}
// how much of the sky the hollows see, and whether the sun gets to them past
// the water itself
fn over(z: f32, a: f32) -> vec2<f32> {
    let run = runs(a);
    if run >= 1.0 { return vec2(1.0); }
    let h = off_plane(z, a);
    var round_ = 0.0;
    for (var i = 0; i < 6; i++) {
        let d = f32(i) * 1.0472;
        let far = select(2.0, 4.5, (i & 1) == 1);
        round_ += clamp((off_plane(z + cos(d) * far, a + sin(d) * far) - h) / far, -0.6, 1.4);
    }
    let sky_ = 1.0 - 0.62 * smoothstep(-0.05, 0.9, round_ / 6.0);
    let to = vec3(env.sun.z, dot(env.sun.xy, FRONT_UP), dot(env.sun.xy, FRONT_OUT));
    var lit = 1.0;
    var s = 1.1;
    for (var i = 0; i < 7; i++) {
        let g = off_plane(z + to.x * s, a + to.y * s) - (h + to.z * s);
        lit = min(lit, 1.0 - smoothstep(-0.10 * s, 0.35 + 0.10 * s, g));
        s *= 1.55;
    }
    return mix(vec2(sky_, lit), vec2(1.0), run);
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
    // once it has gone down it's the river's to draw
    if env.broke.x > 60.0 { return true; }
    let t = env.broke.x;
    return t <= 6.5 || unseen(front_at(t, front_x(t), at.x, at.y, front_side(at.y)), 17.0 + 0.05 * at.y + 26.0 * (1.0 - smoothstep(6.5, 13.0, t)));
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
        b = rolling(v.position.x + 0.4, v.position.y);
        c = rolling(v.position.x, v.position.y + 0.4);
        o.n = normalize(cross(b.p - a.p, c.p - a.p));
        o.over = over(v.position.x, v.position.y);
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
// froth that goes where the water under it goes: two of it, each carried along
// for a while and then begun again while the other is at its clearest
struct Froth {
    much: f32,
    lean: vec2<f32>,
    high: f32,
};
fn carried_froth(q: vec2<f32>, go: vec2<f32>, size: f32, long: f32, seed: f32) -> Froth {
    var o = Froth(0.0, vec2(0.0), 0.0);
    for (var k = 0; k < 2; k++) {
        let f = env.broke.x / long + f32(k) * 0.5 + seed;
        let u = fract(f);
        let at = q - go * (u - 0.5) * long + vec2(floor(f) * 3.7, floor(f) * 5.3 + f32(k) * 9.1);
        let w = 1.0 - abs(u * 2.0 - 1.0);
        let r = froth(at, size);
        o.much += r.x * w;
        o.lean += r.yz * w;
        o.high += r.w * w;
    }
    return o;
}
fn front_look(i: Out, eye: vec3<f32>) -> vec4<f32> {
    let p = i.p;
    let z = i.q.x;
    let a = i.q.y;
    let run = runs(a);
    let edge = noise2(vec2(z, a) * 0.35).x + 0.5 * noise2(vec2(z, a) * 1.1).x + 0.35 * noise2(vec2(z, a) * 3.3).x;
    if i.h.y < edge * 2.0 + 2.5 { discard; }
    let c = mix(textureSampleLevel(churn, shape_sampler, sheet(z, a), 0.0), vec4(0.0, 0.40, 0.5, 1.0), run);
    // how fast it goes along the sheet, seen from the front's own place
    let go = vec2(c.g * 40.0 + 8.0 - front_speed(env.broke.x), c.b * 40.0 - 20.0);
    let v = vec2(0.0, clamp(dot(go, FRONT_UP), -16.0, 16.0));
    let q = vec2(z, a * 1.15);
    let bend = noise2(q * 0.10).yz * 1.6;
    let f1 = carried_froth(q + bend, v, 17.0, 1.7, 0.0);
    let f2 = carried_froth(vec2(q.y, -q.x) + bend * 0.7, vec2(v.y, -v.x), 5.3, 0.9, 0.37);
    let f3 = froth(q * 1.0 + f2.lean * 0.3 - v * fract(env.broke.x) * 0.0, 1.9);
    var ng = normalize(i.n);
    if dot(ng, eye - p) < 0.0 { ng = -ng; }
    let more = f1.much * 0.5 + f2.much * 0.34 + f3.x * 0.16;
    let high = f1.high * 0.4 + f2.high * 0.38 + f3.w * 0.22;
    // white where it's been knocked about: it boils at its foot and breaks
    // along its top, and is dark as the ground it has torn up between the two,
    // with froth sliding down it in long threads
    let face = 1.0 - smoothstep(1.0, 17.0, a + 9.0 * edge);
    let top = smoothstep(26.0, 36.0, a + 7.0 * edge) * (1.0 - run);
    let px = max(length(dpdx(p)), length(dpdy(p)));
    let zz = z + f2.lean.x * 0.8 + bend.y * 0.5;
    let thread = noise2(vec2(zz / 1.7 + bend.x, (a + env.broke.x * 5.0) / 15.0)).x + 0.6 * smoothstep(0.35, 0.08, px) * noise2(vec2(zz / 0.7, (a + env.broke.x * 6.0) / 7.0)).x;
    let k = i.q.z * 0.95 - 0.42 + 0.62 * face + 0.42 * top + (more - 0.42) * 1.5 + 0.42 * thread * (1.0 - face) * (1.0 - run);
    // seen along its back, what's thrown up on it closes over the slicks
    let along = 1.0 - smoothstep(0.08, 0.50, dot(ng, normalize(eye - p)));
    let white = smoothstep(-0.05, 0.85, k + (0.20 + 0.85 * more) * along * (1.0 - run));
    let up = select(vec3(0.0, 1.0, 0.0), vec3(1.0, 0.0, 0.0), abs(ng.y) > 0.75);
    let tu = normalize(cross(up, ng));
    let tv = cross(ng, tu);
    let lean = f1.lean * 0.7 + vec2(-f2.lean.y, f2.lean.x) * 0.75 + f3.yz * 0.55;
    var s: Surface;
    s.p = p;
    s.ng = ng;
    s.n = normalize(ng - (tu * lean.x + tv * lean.y) * mix(0.26, 0.62, white));
    // a wave seen along its own back shows a thousand small ones, never a
    // mirror's edge
    let vv = normalize(eye - p);
    s.n = normalize(s.n + vv * max(0.27 - dot(s.n, vv), 0.0));
    // thick with the valley's own earth: what's whipped up is paler, never white
    s.albedo = mix(vec3(0.066, 0.050, 0.035), vec3(0.66, 0.615, 0.55), white);
    s.albedo *= mix(0.75, 1.15, saturate(noise2(q * 0.06 + 3.0).x + 0.5));
    s.rough = mix(0.42, 0.80, white);
    s.metal = 0.0;
    let at = outside(env, p);
    let g = (at - env.grid.xyz) / env.grid.w / env.cells.xyz;
    s.sun = textureSampleLevel(sun_map, smp, g, 0.0).r * i.over.y;
    let trough = i.over.x * mix(0.55, 1.0, smoothstep(0.30, 0.66, high));
    s.ambient = textureSampleLevel(light_map, smp, g, 0.0).rgb * PI * (0.70 + 0.45 * s.n.y);
    s.ao = trough;
    s.bent = normalize(ng + vec3(0.0, 0.6, 0.0));
    s.hollow = mix(0.6, 1.0, trough);
    var o = shade(env, sky, sky_sampler, s, eye);
    // the sun comes through thin crests and the foam on them
    let through = pow(saturate(dot(normalize(p - eye), env.sun.xyz)), 3.0) * 0.5 + 0.12;
    o += s.albedo / PI * env.sun_color.rgb * s.sun * through * mix(0.35, 1.0, white) * trough;
    // the air round it is full of its own spray, so its slicks give back that
    // and never a clear blue sky
    let gray = dot(o, vec3(0.3, 0.5, 0.2));
    o = mix(o, gray * vec3(1.10, 1.0, 0.88) * 0.72, saturate((o.b - o.r * 0.80) / (gray + 1e-4) * 5.0));
    return vec4(o, 0.85);
}
@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let p = i.p;
    let eye = view.world_position.xyz;
    let t = env.sun.w;
    let floor_ = i.floor_ > 0.5 && i.floor_ < 1.5;
    let front = i.floor_ > 1.5;
    if front { return front_look(i, eye); }
    // its own coordinates in metres: across, and along the way it goes
    var q = vec2(i.q.x, -i.q.y * 14.0);
    if floor_ { q = vec2(i.q.y, i.q.x - t * 20.0); }
    let edge = noise2(q * 0.35).x + 0.5 * noise2(q * 1.1).x;
    if i.h.y < edge * 3.0 + 0.4 { discard; }
    let px = max(length(dpdx(p)), length(dpdy(p)));
    // drawn out along the fall, and always folding into itself: big curls,
    // with smaller ones sliding over them
    let l = q * vec2(1.0, select(0.55, 0.85, floor_));
    let bend = noise2(l * 0.11 + t * 0.15).yz * 1.4;
    let f1 = froth(l + bend, 23.0);
    let f2 = froth(vec2(l.y, -l.x) + bend * 0.6 + vec2(t * 0.9, t * -0.6), 7.3);
    let f3 = froth(l + f1.yz * 0.5 + vec2(t * -0.5, t * 0.8), 2.1);
    let more = f1.x * 0.5 + f2.x * 0.32 + f3.x * 0.18;
    let high = f1.w * 0.4 + f2.w * 0.36 + f3.w * 0.24;
    let r = vec3(more, f1.yz * 0.7 + vec2(-f2.z, f2.y) * 0.75 + f3.yz * 0.6);
    var ng = normalize(i.n);
    if dot(ng, eye - p) < 0.0 && !floor_ { ng = -ng; }
    let up = select(vec3(0.0, 1.0, 0.0), vec3(1.0, 0.0, 0.0), floor_);
    let tu = normalize(cross(up, ng));
    let tv = cross(ng, tu);
    var k = i.q.z + (r.x - 0.42) * 1.5;
    if !floor_ {
        // the first of the white is threads, drawn out the way it's going
        let tt = env.broke.x - i.q.y;
        let thread = noise2(vec2(q.x / 1.3 + bend.x * 0.4, q.y / 19.0)).x + 0.6 * noise2(vec2(q.x / 0.5, q.y / 8.0 + 3.0)).x;
        k += thread * 0.9 * (1.0 - smoothstep(1.0, 2.4, tt));
    }
    let white = smoothstep(0.02, 0.62, k);
    var s: Surface;
    s.p = p;
    s.ng = ng;
    s.n = normalize(ng - (tu * r.y + tv * r.z) * mix(0.12, 0.62, white));
    s.albedo = mix(select(vec3(0.080, 0.155, 0.130), vec3(0.030, 0.056, 0.046), floor_), vec3(0.78, 0.775, 0.75), white);
    s.rough = mix(0.10, 0.70, white);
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
    if !floor_ {
        // where it leaves the lake it's the lake still, as lake.wesl has it, and
        // not a bright rim of flat water with the sky in it
        let lip = 1.0 - smoothstep(0.02, 0.50, env.broke.x - i.q.y);
        let lines = noise2(vec2(q.x / 3.4, t * 0.27)).x + 0.7 * noise2(vec2(q.x / 1.2, t * 0.53)).x;
        let lake = vec3(0.040, 0.078, 0.066) * (1.0 + 0.6 * lines) * (s.ambient * 0.70 + env.sun_color.rgb * s.sun * 0.30);
        c = mix(c, lake, lip);
    }
    return vec4(c, 0.85);
}
