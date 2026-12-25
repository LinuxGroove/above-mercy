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
};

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

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let ng = normalize(i.n.xyz);
    let p = i.p;
    let dx = dpdx(p);
    let dy = dpdy(p);
    var w = pow(abs(ng), vec3(6.0));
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
        // rock: one scan at its own size, one blown up to fill in between it
        // and the shape, both told apart by where they are
        let which = noise3(p / 19.0);
        let la = select(0, 1, which > 0.5);
        let a = wrap(p + vec3(3.1, 7.7, 1.3), ng, w, la, 3.4, dx, dy);
        let b = wrap(p.zyx * vec3(1.0, 1.0, -1.0), ng.zyx, w.zyx, 2, 17.0, dx.zyx * vec3(1.0, 1.0, -1.0), dy.zyx * vec3(1.0, 1.0, -1.0));
        let bn = vec3(-b.n.z, b.n.y, b.n.x);
        var c = a.color * b.color * 4.0;
        var dn = a.n * 0.9 + bn * 1.25;
        hollow = mix(1.0, smoothstep(-0.05, 0.55, a.height) , 0.65) * mix(1.0, smoothstep(0.0, 0.6, b.height), 0.7);
        if soil > 0.02 {
            let g = wrap(p, ng, w, 3, 9.0, dx, dy);
            let g2 = wrap(p, ng, w, 4, 41.0, dx, dy);
            // soil settles in the hollows first
            let k = smoothstep(0.35, 0.65, soil + (0.5 - a.height) * 0.5 + (0.5 - b.height) * 0.4);
            c = mix(c, g.color * g2.color * 4.0, k);
            dn = mix(dn, g.n * 0.9 + g2.n * 0.7, k);
            hollow = mix(hollow, mix(0.55, 1.0, smoothstep(0.1, 0.5, g.height)), k);
        }
        base *= pow(max(c, vec3(0.0)), vec3(1.15));
        n = normalize(ng + dn);
        s.rough = 0.88;
    } else if kind == 1 {
        let a = wrap(p, ng, w, 5, 2.6, dx, dy);
        base *= mix(vec3(1.0), a.color * 2.0, 0.7);
        n = normalize(ng + a.n * 0.6);
        hollow = mix(0.8, 1.0, a.height);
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
    return vec4(c, 1.0);
}
