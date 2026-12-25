// Rock, scree and everything built of plain concrete: light worked out once
// at every corner, colour a metre at a time, and photo scans for the rest.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var scan_color: texture_2d_array<f32>;
@group(3) @binding(2) var scan_sampler: sampler;
@group(3) @binding(3) var scan_shape: texture_2d_array<f32>;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
// when each bit of the wall goes
@group(3) @binding(6) var going: texture_2d<f32>;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    @location(1) normal: vec4<f32>,
    @location(2) color: vec4<f32>,
    @location(3) light: vec4<f32>,
    @location(4) bent: vec4<f32>,
    @location(5) aux: vec4<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) n: vec4<f32>,
    @location(2) color: vec4<f32>,
    @location(3) light: vec4<f32>,
    @location(4) bent: vec3<f32>,
    @location(5) aux: vec4<f32>,
    // whether it's part of the tower that goes over, and how far over it is
    @location(6) tower: vec2<f32>,
};
// the tower that stands where the gap ends leans out over it and goes
fn topple(p: vec3<f32>, n: vec3<f32>, turn: f32, drop: f32) -> array<vec3<f32>, 2> {
    let foot = place(env, 63.0, 184.0, 244.0);
    let phi = 65.67 * env.broke.y / 215.0;
    let out_ = vec3(cos(phi), 0.0, sin(phi));
    let side = vec3(-sin(phi), 0.0, cos(phi)) * -env.broke.y;
    let axis = normalize(cross(vec3(0.0, 1.0, 0.0), out_ * 0.8 - side * 0.6));
    let q = p - foot;
    let c = cos(turn);
    let s = sin(turn);
    let r = q * c + cross(axis, q) * s + axis * dot(axis, q) * (1.0 - c);
    return array(foot + r + out_ * drop * 0.35 - vec3(0.0, drop, 0.0), n * c + cross(axis, n) * s + axis * dot(axis, n) * (1.0 - c));
}

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    o.p = v.position;
    o.clip = view.clip_from_world * vec4(v.position, 1.0);
    o.n = v.normal;
    o.color = v.color;
    o.light = v.light;
    o.bent = v.bent.xyz;
    o.aux = v.aux;
    o.tower = vec2(0.0);
    if env.broke.x >= 0.0 {
        let c = vec2(260.0 - v.position.x, -v.position.z);
        let r = length(c);
        let u = (atan2(c.y, c.x) * env.broke.y - 0.305433) * 246.8;
        let y = v.position.y;
        let shell = abs(r - 246.8) > 4.6 || abs(u) > 4.6 || y < 205.0 || y > 213.0;
        if abs(u) < 5.2 && abs(r - 246.8) < 6.0 && y > 183.0 && shell {
            let a = max(env.broke.x - 3.4, 0.0);
            let f = max(a - 2.4, 0.0);
            let q = topple(v.position, v.normal.xyz, min(0.02 * a + 0.055 * a * a, 2.4), 4.9 * f * f);
            o.p = q[0];
            o.n = vec4(q[1], v.normal.w);
            o.clip = view.clip_from_world * vec4(o.p, 1.0);
            o.tower = vec2(1.0, a);
        }
    }
    return o;
}

// colours are kept square rooted
fn sq(c: vec3<f32>) -> vec3<f32> { return c * c; }
struct Look {
    color: vec3<f32>,
    n: vec3<f32>,
    height: f32,
    rough: f32,
};
// a scan laid on from three sides, `size` metres across; its colour comes
// back as how it differs from its own middle tone
fn wrap(p: vec3<f32>, n: vec3<f32>, w: vec3<f32>, layer: i32, size: f32, dx: vec3<f32>, dy: vec3<f32>) -> Look {
    var o: Look;
    let q = p / size;
    let gx = dx / size;
    let gy = dy / size;
    var c = vec3(0.0);
    var hr = vec2(0.0);
    var d = vec3(0.0);
    if w.x > 0.02 {
        let uv = vec2(-q.z, -q.y);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(-gx.z, -gx.y), vec2(-gy.z, -gy.y));
        c += w.x * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(-gx.z, -gx.y), vec2(-gy.z, -gy.y)).rgb);
        hr += w.x * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.x * vec3(0.0, t.y, -t.x);
    }
    if w.y > 0.02 {
        let uv = vec2(q.x, q.z);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(gx.x, gx.z), vec2(gy.x, gy.z));
        c += w.y * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(gx.x, gx.z), vec2(gy.x, gy.z)).rgb);
        hr += w.y * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.y * vec3(t.x, 0.0, -t.y);
    }
    if w.z > 0.02 {
        let uv = vec2(q.x, -q.y);
        let s = textureSampleGrad(scan_shape, scan_sampler, uv, layer, vec2(gx.x, -gx.y), vec2(gy.x, -gy.y));
        c += w.z * sq(textureSampleGrad(scan_color, scan_sampler, uv, layer, vec2(gx.x, -gx.y), vec2(gy.x, -gy.y)).rgb);
        hr += w.z * s.zw;
        let t = s.xy * 2.0 - 1.0;
        d += w.z * vec3(t.x, t.y, 0.0);
    }
    o.color = c;
    o.n = d;
    o.height = hr.x;
    o.rough = hr.y;
    return o;
}

fn hash33(p: vec3<f32>) -> vec3<f32> {
    var a = pcg(bitcast<u32>(i32(p.x)) + pcg(bitcast<u32>(i32(p.y)) + pcg(bitcast<u32>(i32(p.z)))));
    let x = f32(a >> 8u);
    a = pcg(a);
    let y = f32(a >> 8u);
    a = pcg(a);
    return vec3(x, y, f32(a >> 8u)) / 16777216.0;
}
// how rock breaks: into blocks, each with a face of its own. Gives the way
// the block here leans and how far in from its joints this is.
fn blocks(p: vec3<f32>) -> vec4<f32> {
    let c = floor(p - 0.5);
    var d1 = 9.0;
    var d2 = 9.0;
    var lean = vec3(0.0);
    for (var i = 0; i < 8; i++) {
        let g = c + vec3(f32(i & 1), f32((i >> 1u) & 1), f32(i >> 2u));
        let h = hash33(g);
        let r = g + 0.5 + (h - 0.5) * 0.72 - p;
        // squarish blocks rather than round ones
        let a = abs(r);
        let d = max(a.x, max(a.y, a.z)) * 0.6 + dot(a, vec3(0.28));
        if d < d1 {
            d2 = d1;
            d1 = d;
            lean = hash33(g + 71.0) - 0.5;
        } else if d < d2 {
            d2 = d;
        }
    }
    return vec4(lean * 2.0, d2 - d1);
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let ng = normalize(i.n.xyz);
    let p = i.p;
    var moves = 0.0;
    let ring = length(vec2(260.0 - p.x, p.z));
    if env.broke.x >= 0.0 && ring > 238.0 && ring < 264.0 {
        if i.tower.x > 0.99 {
            moves = 0.7 * saturate(i.tower.y);
        } else if i.tower.x > 0.01 {
            // what joined the tower to the road
            if env.broke.x > 3.5 { discard; }
        } else if p.y > 195.0 {
            let b = vec2((round_wall(env, p) + 54.0) / 128.0, (216.0 - min(p.y, 208.0)) / 144.0);
            if all(b > vec2(0.0)) && all(b < vec2(1.0)) {
                let g = textureLoad(going, vec2<i32>(b * vec2<f32>(textureDimensions(going))), 0);
                if g.r < 0.999 && g.r * 8.0 < env.broke.x { discard; }
            }
        }
    }
    let dx = dpdx(p);
    let dy = dpdy(p);
    var w = pow(abs(ng), vec3(10.0));
    w /= w.x + w.y + w.z;
    let dist = length(view.world_position.xyz - p);
    var base = i.color.rgb * i.color.rgb;
    let soil = i.color.a;
    var s: Surface;
    s.p = p;
    s.ng = ng;
    s.metal = i.aux.y;
    s.rough = i.aux.x;
    var n = ng;
    var hollow = 1.0;
    let kind = i32(i.aux.w * 8.0 + 0.5);
    if kind == 0 && i.aux.x > 0.7 {
        // rock: a scan at its own size, one blown up to break the shape into
        // slabs, and one between them, each told apart by where it is
        // the biggest scan only stands up from far away
        let far_off = mix(0.25, 1.0, smoothstep(60.0, 220.0, dist));
        let which = noise3(p / 19.0);
        let la = select(0, 1, which > 0.5);
        let a = wrap(p + vec3(3.1, 7.7, 1.3), ng, w, la, 3.1, dx, dy);
        let b = wrap(p.zyx * vec3(1.0, 1.0, -1.0), ng.zyx, w.zyx, 2, 12.5, dx.zyx * vec3(1.0, 1.0, -1.0), dy.zyx * vec3(1.0, 1.0, -1.0));
        let e = wrap(p + vec3(11.0, 4.0, 23.0), ng, w, 6, 43.0, dx, dy);
        let bn = vec3(-b.n.z, b.n.y, b.n.x);
        // joints: big slabs lying with the beds, broken into blocks
        let bend = vec3(noise3(p / 3.1), noise3(p / 3.1 + 17.0), noise3(p / 3.1 + 41.0)) - 0.5;
        let k1 = blocks((p + bend * 1.6) / vec3(9.0, 4.2, 9.0));
        let k2 = blocks((p + bend * 0.7) / vec3(2.3, 1.25, 2.3) + 13.0);
        let k3 = blocks((p + bend * 0.3) / vec3(0.62, 0.40, 0.62) + 29.0);
        let px = max(length(dx), length(dy));
        let f1 = 1.0 - smoothstep(0.7, 2.5, px);
        let f2 = 1.0 - smoothstep(0.18, 0.6, px);
        let f3 = 1.0 - smoothstep(0.05, 0.16, px);
        // not everywhere is as broken as everywhere else
        let shattered = smoothstep(0.30, 0.65, noise3(p / 13.0 + 7.0));
        let joints = (1.0 - f1 * 0.5 * (1.0 - smoothstep(0.0, 0.035, k1.w)))
            * (1.0 - f2 * mix(0.2, 0.55, shattered) * (1.0 - smoothstep(0.0, 0.05, k2.w)))
            * (1.0 - f3 * 0.45 * shattered * (1.0 - smoothstep(0.0, 0.08, k3.w)));
        let lean = k1.xyz * 0.30 * f1 + k2.xyz * mix(0.18, 0.36, shattered) * f2 + k3.xyz * 0.20 * shattered * f3;
        let shade_of = 1.0 + (k1.x * 0.16 * f1 + k2.y * 0.20 * f2 + k3.x * 0.10 * f3 * shattered);
        // the scans' own colours are only hinted at, so no one hue runs riot
        let ka = mix(vec3(dot(a.color, vec3(0.3333))), a.color, 0.45) * 2.0;
        let kb = mix(vec3(dot(b.color, vec3(0.3333))), b.color, 0.35) * 2.0;
        let ke = mix(vec3(dot(e.color, vec3(0.3333))), e.color, 0.35) * 2.0;
        var c = ka * mix(vec3(1.0), kb, 0.45) * mix(vec3(1.0), ke, 0.75 * far_off);
        var dn = a.n * 1.1 + bn * 0.6 + e.n * 1.25 * far_off;
        hollow = mix(1.0, smoothstep(-0.05, 0.55, a.height), 0.7) * mix(1.0, smoothstep(0.0, 0.6, b.height), 0.75) * mix(1.0, smoothstep(0.05, 0.55, e.height), 0.6);
        hollow *= joints;
        c *= shade_of * mix(0.55, 1.0, joints);
        dn += lean;
        // and the rock's own: a tired red brown, whatever the beds say
        let mid = dot(base, vec3(0.3, 0.5, 0.2));
        base = mix(base, mid * vec3(1.26, 0.95, 0.72), 0.45) * 0.80;
        if soil > 0.02 {
            let g = wrap(p, ng, w, 3, 7.0, dx, dy);
            let g2 = wrap(p, ng, w, 4, 31.0, dx, dy);
            // soil settles in the hollows first
            let k = smoothstep(0.40, 0.62, soil + (0.5 - a.height) * 0.6 + (0.5 - b.height) * 0.6 + (0.5 - e.height) * 0.3);
            c = mix(c, g.color * g2.color * 4.0, k);
            dn = mix(dn, g.n * 1.0 + g2.n * 0.9, k);
            hollow = mix(hollow, mix(0.45, 1.0, smoothstep(0.1, 0.5, g.height)), k);
        }
        base *= pow(max(c, vec3(0.0)), vec3(1.1));
        n = normalize(ng + dn);
        s.rough = 0.88;
    } else if kind == 1 {
        let a = wrap(p, ng, w, 5, 2.6, dx, dy);
        let b = wrap(p + 5.3, ng, w, 5, 0.9, dx, dy);
        base *= mix(vec3(1.0), a.color * 2.0, 0.7) * mix(vec3(1.0), b.color * 2.0, 0.5);
        n = normalize(ng + a.n * 0.6 + b.n * 0.5);
        hollow = mix(0.8, 1.0, a.height) * mix(0.8, 1.0, b.height);
        // poured in lengths round the arch, and rained on for ninety years
        let round = atan2(-p.z, 260.0 - p.x) * 246.0;
        let px = max(length(dx), length(dy));
        let joint = abs(fract(round / 5.8) - 0.5) * 5.8;
        let line = (1.0 - smoothstep(0.012, 0.03 + px, 2.9 - joint)) * saturate(0.05 / max(px, 0.02));
        hollow *= 1.0 - 0.6 * line;
        let up = saturate(ng.y);
        let runs = noise2(vec2(round * 1.9, p.y * 0.10)).x + 0.7 * noise2(vec2(round * 6.3, p.y * 0.22 + 9.0)).x;
        base *= 1.0 - 0.42 * smoothstep(0.02, 0.55, runs) * (1.0 - up);
        base *= 1.0 - 0.30 * smoothstep(0.0, 0.5, noise2(p.xz * 0.9).x + 0.5 * noise2(p.xz * 3.7).x) * up;
    } else if kind == 2 {
        // the road over the top: worn asphalt, patched, with its paint
        let c = vec2(260.0 - p.x, -p.z);
        let r = length(c);
        let round = atan2(c.y, c.x) * r;
        let a = wrap(p, ng, w, 5, 0.55, dx, dy);
        let px = max(length(dx), length(dy));
        let wear = noise2(vec2(round * 0.35, r * 1.7)).x * 0.6 + noise2(vec2(round, r) * 2.9).x * 0.5;
        // wheels polish two tracks in each lane
        let lane = abs(abs(r - 252.9) - 2.9);
        let track = exp(-pow((lane - 0.85) / 0.45, 2.0));
        base *= (1.15 + 0.7 * wear + 0.35 * track) * mix(vec3(1.0), a.color * 2.0, 0.8);
        let old = smoothstep(0.02, 0.05, abs(noise2(vec2(round, r) * 0.42).x) + px * 0.4);
        base *= mix(0.45, 1.0, old);
        let to_mid = abs(abs(r - 252.9) - 0.16);
        let to_edge = abs(abs(r - 252.9) - 5.35);
        let keep = smoothstep(-0.55, 0.05, 0.35 - wear);
        let e = max(px * 0.6, 0.008);
        base = mix(base, vec3(0.55, 0.33, 0.05), (1.0 - smoothstep(0.055 - e, 0.055 + e, to_mid)) * keep * 0.85);
        base = mix(base, vec3(0.52, 0.51, 0.48), (1.0 - smoothstep(0.06 - e, 0.06 + e, to_edge)) * keep * 0.85);
        n = normalize(ng + a.n * 0.5);
        s.rough = 0.78 - 0.15 * track;
        hollow = mix(0.7, 1.0, a.height);
    }
    s.albedo = base;
    s.n = n;
    s.sun = i.n.w;
    let l = i.light.rgb;
    s.ambient = l * l * 32.0;
    s.ao = i.light.a;
    s.bent = normalize(i.bent + vec3(1e-4));
    s.hollow = hollow;
    var c = shade(env, sky, sky_sampler, s, view.world_position.xyz);
    c += base * i.aux.z * 16.0;
    return vec4(c, moves);
}
