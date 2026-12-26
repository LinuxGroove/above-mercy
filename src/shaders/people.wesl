// The people of Mercy: skin the light goes a little way into, woven cloth,
// and hair in strands, on bones that move as real people did.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var bones: texture_2d<f32>;
@group(3) @binding(2) var who: texture_2d<f32>;
@group(3) @binding(3) var skin: texture_2d_array<f32>;
@group(3) @binding(4) var skin_sampler: sampler;
@group(3) @binding(5) var cloth: texture_2d_array<f32>;
@group(3) @binding(6) var weave: texture_2d_array<f32>;
@group(3) @binding(7) var hair: texture_2d_array<f32>;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;
@group(3) @binding(11) var bits: texture_2d<f32>;
@group(3) @binding(14) var street_air: texture_3d<f32>;
@group(3) @binding(15) var air_sampler: sampler;

const SKIN = 0u;
const CLOTH = 1u;
const HAIR = 2u;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    // and how open the spot is
    @location(1) normal: vec4<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) bones: vec4<u32>,
    @location(4) weights: vec4<f32>,
    // what it is, and which of the pictures
    @location(5) kind: vec4<u32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) n: vec4<f32>,
    @location(2) uv: vec2<f32>,
    // where on the body
    @location(3) q: vec3<f32>,
    @location(4) @interpolate(flat) kind: vec3<u32>,
    // how far through a stride
    @location(5) @interpolate(flat) stride: f32,
};

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let tag = mesh_functions::get_tag(v.instance);
    let world = mesh_functions::get_world_from_local(v.instance);
    let m = moment(i32(tag));
    var p = vec3(0.0);
    var n = vec3(0.0);
    for (var i = 0; i < 4; i++) {
        let w = v.weights[i];
        if w <= 0.004 { continue; }
        let b = bone(m, i32(v.bones[i]));
        p += moved(b, v.position) * w;
        n += vec3(dot(b.x.xyz, v.normal.xyz), dot(b.y.xyz, v.normal.xyz), dot(b.z.xyz, v.normal.xyz)) * w;
    }
    o.p = (world * vec4(p, 1.0)).xyz;
    o.n = vec4((world * vec4(n, 0.0)).xyz, v.normal.w);
    o.clip = view.clip_from_world * vec4(o.p, 1.0);
    o.uv = v.uv;
    o.q = v.position;
    o.kind = vec3(v.kind.xy, tag);
    o.stride = f32(m.rows.x) + m.f.x;
    return o;
}

// the weave's own way of facing, laid on by where the picture's sides go
fn woven(n: vec3<f32>, p: vec3<f32>, uv: vec2<f32>, t: vec2<f32>) -> vec3<f32> {
    let px = dpdx(p);
    let py = dpdy(p);
    let ux = dpdx(uv);
    let uy = dpdy(uv);
    let a = cross(py, n) * ux.x + cross(n, px) * uy.x;
    let b = cross(py, n) * ux.y + cross(n, px) * uy.y;
    let most = max(dot(a, a), dot(b, b));
    if most < 1e-20 { return n; }
    return normalize(n + (a * t.x + b * t.y) / sqrt(most));
}

// which way something on the picture lies in the world
fn laid(p: vec3<f32>, uv: vec2<f32>, d: vec2<f32>) -> vec3<f32> {
    let px = dpdx(p);
    let py = dpdy(p);
    let ux = dpdx(uv);
    let uy = dpdy(uv);
    let t = (px * uy.y - py * ux.y) * d.x + (py * ux.x - px * uy.x) * d.y;
    return t / (length(t) + 1e-20);
}

// a strand shines in a line across it: once off its skin, and again, deeper
// and in its own color, from inside
fn strand(t: vec3<f32>, n: vec3<f32>, v: vec3<f32>, l: vec3<f32>, shade: f32, c: vec3<f32>) -> vec3<f32> {
    let h = normalize(l + v);
    let a = dot(normalize(t + n * (0.10 + (shade - 0.6) * 0.5)), h);
    let b = dot(normalize(t - n * (0.16 - (shade - 0.6) * 0.6)), h);
    let one = pow(max(1.0 - a * a, 0.0), 45.0);
    let two = pow(max(1.0 - b * b, 0.0), 9.0);
    return (vec3(0.034) * one + (c + 0.004) * two * 0.55) * shade;
}

// the same from how high it is, by how that changes from dot to dot
fn raised(n: vec3<f32>, p: vec3<f32>, h: f32) -> vec3<f32> {
    let px = dpdx(p);
    let py = dpdy(p);
    let a = cross(py, n);
    let d = dot(px, a);
    if abs(d) < 1e-16 { return n; }
    return normalize(abs(d) * n - sign(d) * (dpdx(h) * a + dpdy(h) * cross(n, px)));
}

// where a spot on a shirt is up and round it; sleeves go by the arm
fn on_shirt(q: vec3<f32>) -> vec2<f32> {
    let x = abs(q.x);
    let sleeve = x > 0.185 + 0.10 * smoothstep(0.45, 0.2, q.y);
    return select(vec2(q.y, q.x), vec2(x * 0.72 - q.y * 0.69, q.z), sleeve);
}

// how a loose shirt creases: down and round to the sides on the body, across
// the arm on a sleeve, and never the same from one step to the next
fn creases(q: vec3<f32>, stride: f32, dice: f32) -> f32 {
    let s = on_shirt(q);
    let sleeve = abs(s.x - q.y) > 1e-6;
    let sway = vec3(0.0, sin(stride * 0.28) * 0.35, cos(stride * 0.28) * 0.2) + dice * 17.0;
    let a = select(vec3(q.x * 7.0, q.y * 11.0 + abs(q.x) * 13.0, q.z * 6.0), vec3(s.x * 19.0, q.y * 4.0, q.z * 8.0), sleeve);
    let bend = noise3(a * 0.6 + sway * 0.5) * 1.6;
    let u = noise3(a + bend + sway) * 2.0 - 1.0;
    let w = noise3(a * vec3(2.1, 1.9, 2.1) + bend * 1.7 - sway) * 2.0 - 1.0;
    // round along the top, not sharp
    let one = 1.14 - sqrt(u * u + 0.02);
    let two = 1.14 - sqrt(w * w + 0.02);
    return one * one * 0.7 + two * two * 0.3;
}

// what's printed or woven into it: stripes, checks, or nothing
fn pattern(dye: vec3<f32>, q: vec3<f32>, dice: f32, px: f32) -> vec3<f32> {
    let s = on_shirt(q);
    let light = mix(vec3(0.62, 0.60, 0.55), dye, 0.12);
    let e = px * 1.2;
    if dice < 0.16 {
        let w = abs(fract(s.x / 0.036) - 0.5) * 0.036;
        return mix(light, dye, smoothstep(0.009 - e, 0.009 + e, w));
    }
    if dice < 0.34 {
        let a = abs(fract(s.x / 0.085) - 0.5) * 0.085;
        let b = abs(fract(s.y / 0.085 + 0.5) - 0.5) * 0.085;
        let bands = smoothstep(0.013 + e, 0.013 - e, a) + smoothstep(0.013 + e, 0.013 - e, b);
        let line = max(smoothstep(0.0016 + e, 0.0012, abs(a - 0.030)), smoothstep(0.0016 + e, 0.0012, abs(b - 0.030))) * saturate(0.003 / (px + 0.001));
        return mix(dye * mix(1.25, 0.22, bands * 0.5), light, line * 0.6);
    }
    return dye;
}

@fragment
fn fragment(i: Out, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    let v = normalize(view.world_position.xyz - i.p);
    var ng = normalize(i.n.xyz);
    if dot(ng, v) < -0.05 && !front { ng = -ng; }
    var n = ng;
    var ao = saturate(i.n.w);
    let dice = fract(f32(i.kind.z) * 0.7548777);
    let kind = i.kind.x;
    let layer = i32(i.kind.y);
    let dye = textureLoad(who, vec2(i32(textureDimensions(who).x) - 2, i32(i.kind.z)), 0);
    let locks = textureLoad(who, vec2(i32(textureDimensions(who).x) - 1, i32(i.kind.z)), 0).rgb;
    let c_skin = textureSample(skin, skin_sampler, i.uv, layer);
    let c_cloth = textureSample(cloth, skin_sampler, i.uv, layer);
    let c_weave = textureSample(weave, skin_sampler, i.uv, layer);
    let c_hair = textureSample(hair, skin_sampler, i.uv, layer);
    let c_bits = textureSample(bits, skin_sampler, i.uv);
    let px = max(length(dpdx(i.p)), length(dpdy(i.p)));
    var c: vec3<f32>;
    var rough = 0.85;
    var f0 = vec3(0.03);
    // light that goes in and comes out again close by, and a sheen of fibers
    var deep = 0.0;
    var fuzz = 0.0;
    var along = vec3(0.0);
    // what's thin is thinned by dice rather than cut, which the frames
    // gathered smooth
    let d = fract(52.9829189 * fract(dot(floor(i.clip.xy) + 5.588238 * fract(env.sun.w * 60.0), vec2(0.06711056, 0.00583715))));
    if kind == SKIN {
        // inside the mouth
        if i.n.w < -0.02 { return vec4(vec3(0.050, 0.012, 0.009) * air_on(i.p, n) * saturate(1.0 + i.n.w * 0.85), 0.30); }
        c = c_skin.rgb * c_skin.rgb;
        let gray = dot(c, vec3(0.3, 0.55, 0.15));
        // the darker the skin, the less red it is in this light
        c = mix(vec3(gray), c, mix(0.56, 0.80, smoothstep(0.06, 0.40, gray)));
        let lip = smoothstep(0.50, 0.62, c_skin.r / (c_skin.g + c_skin.b + 0.02) * 0.8) ;
        n = raised(ng, i.p, dot(c_skin.rgb, vec3(0.2, 0.6, 0.2)) * 0.0022 * smoothstep(0.0045, 0.0015, px) + noise3(i.q * 700.0) * 0.00012 * smoothstep(0.0009, 0.0004, px));
        rough = mix(0.56, 0.42, lip);
        f0 = vec3(0.024);
        deep = 1.0;
    } else if kind == CLOTH {
        c = c_cloth.rgb * c_cloth.rgb;
        let mark = c_weave.b;
        var dyed = dye.rgb;
        if i.q.y > select(-0.07, 0.03, abs(dye.w - 6.0) < 1.5) || dye.w > 10.5 {
            dyed = pattern(dyed, i.q, dice, px);
        } else {
            // trousers of their own, in khaki, gray or navy
            let k = fract(dice * 7.3);
            dyed = select(select(vec3(0.045, 0.055, 0.085), vec3(0.085, 0.085, 0.088), k > 0.35), vec3(0.23, 0.17, 0.10), k > 0.65);
        }
        c *= mix(mix(vec3(1.0), mix(vec3(0.036, 0.038, 0.043), vec3(0.030, 0.037, 0.060), step(0.5, fract(dice * 5.1))) * (0.8 + 1.2 * dot(dye.rgb, vec3(0.33))), smoothstep(0.2, 0.35, mark)), dyed * 1.15, smoothstep(0.65, 0.85, mark));
        n = woven(ng, i.p, i.uv, (c_weave.rg * 2.0 - 1.0) * vec2(1.0, -1.0) * 0.9);
        let loose = smoothstep(0.65, 0.85, mark) * smoothstep(0.020, 0.006, px);
        if loose > 0.01 {
            let h = creases(i.q, i.stride, dice);
            n = normalize(n + raised(ng, i.p, h * 0.013 * loose) - ng);
            ao *= mix(1.0, 0.62 + 0.5 * h, loose);
        }
        // threads
        c *= 1.0 + (noise3(i.q * vec3(700.0, 160.0, 700.0)) - 0.5) * 0.45 * smoothstep(0.004, 0.0012, px);
        fuzz = 0.6;
    } else if kind == HAIR {
        if c_hair.a * mix(1.15, 1.6, smoothstep(0.002, 0.012, px)) < 0.25 + 0.5 * d { discard; }
        let lie = normalize(c_hair.gb * 2.0 - 1.0 + vec2(1e-4, 0.0));
        let half_way = vec2(sqrt(max(0.5 + 0.5 * lie.x, 0.0)), sqrt(max(0.5 - 0.5 * lie.x, 0.0)) * sign(lie.y + 1e-5));
        along = laid(i.p, i.uv, half_way);
        along = normalize(along - ng * dot(along, ng) + vec3(1e-5));
        n = raised(ng, i.p, c_hair.r * 0.006);
        c = locks * mix(0.22, 1.35, c_hair.r * c_hair.r);
        // no two strands quite alike
        let across_ = cross(along, ng);
        let q = vec3(dot(i.q, across_) * 900.0, dot(i.q, along) * 14.0, 0.0);
        c *= 1.0 + (noise3(q) + noise3(q * vec3(0.23, 0.6, 1.0) + 9.0) - 1.0) * 0.9 * smoothstep(0.004, 0.0010, px) + (noise3(i.q * vec3(60.0, 9.0, 60.0)) - 0.5) * 0.5;
        ao *= mix(0.55, 1.0, c_hair.r);
    } else {
        // brows, and lashes after the teeth
        let brow = i.uv.y > 0.25 && i.uv.y < 0.5;
        let lash = i.uv.y > 0.75 && i.uv.x > 0.25;
        if c_bits.a < select(select(0.02, 0.25 + 0.6 * d, lash), 0.20 + 0.95 * d, brow) { discard; }
        c = c_bits.rgb * c_bits.rgb;
        // eyes are wet
        rough = 0.16;
        if brow || lash {
            c = select(vec3(0.008), locks * 0.55 + 0.004, brow);
            rough = 0.9;
        } else if i.uv.y > 0.75 {
            c *= 0.42 * saturate(ao * 3.0 + 0.25);
            rough = 0.45;
        }
        if i.q.y < -0.4 {
            // and shoes come in black, brown and white
            let sole = dot(c, vec3(0.3, 0.5, 0.2));
            let k = fract(f32(i.kind.z) * 0.618);
            // and only in black under a suit
            let smart = abs(dye.w - 5.0) < 0.5 || dye.w > 10.5;
            c = sole * select(select(vec3(0.16, 0.15, 0.15), vec3(1.5, 1.45, 1.4), k > 0.45 && !smart), vec3(0.75, 0.48, 0.30), k > 0.75 && !smart);
            rough = 0.6;
        }
    }
    // mud from the way up the hill
    let up_there = i.p.y > 40.0;
    if up_there && kind != HAIR {
        let mud = smoothstep(0.35, 0.75, smoothstep(-0.15, -0.85, i.q.y) * 0.75 + (noise3(i.q * 9.0 + f32(i.kind.z)) - 0.4) * 0.75);
        c = mix(c, vec3(0.075, 0.052, 0.034), mud * 0.9);
        rough = mix(rough, 0.6, mud);
    }

    let sun = sunlit(i.p, ng, px);
    let lit = env.sun_color.rgb * sun;
    let raw = dot(n, env.sun.xyz);
    // under the skin the light carries on round the corner, redder as it goes
    let wrap = mix(vec3(saturate(raw)), saturate((vec3(raw) + vec3(0.32, 0.12, 0.07)) / vec3(1.32, 1.12, 1.07)), deep);
    // a body is in the way of its own far side
    let own = smoothstep(-0.10, 0.18, dot(ng, env.sun.xyz) + 0.18 * deep) * smoothstep(0.05, 0.55, ao + 0.25);
    let around = air_on(i.p, n) * mix(ao, sqrt(ao), 0.35 * deep);
    let bounce = 1.0 + vec3(0.10, 0.02, 0.0) * deep;
    var o = c / PI * (lit * wrap * own + around * bounce);
    let nv = saturate(dot(n, v));
    if kind == HAIR {
        let up = normalize(vec3(-0.25, 1.0, 0.1));
        o += strand(along, n, v, env.sun.xyz, c_hair.r, c) * lit * own;
        o += strand(along, n, v, up, c_hair.r, c) * air_on(i.p, up) * ao * 0.5;
    } else {
        o += ggx(n, v, env.sun.xyz, rough, f0) * lit * own;
        let r = reflect(-v, n);
        o += env_brdf(rough, nv, f0) * air_on(i.p, normalize(mix(r, n, rough * rough))) / PI * ao;
    }
    o += c * fuzz * pow(1.0 - nv, 3.0) * (around + lit * own * 0.4) / PI * 0.6;
    // the sun through the edges of hair, and round the edges of everything
    // that stands in front of it
    let through = pow(saturate(dot(-v, env.sun.xyz)), 6.0) * pow(1.0 - nv, 2.0);
    o += lit * through * select(0.05, 0.9, kind == HAIR) * (c + 0.02) * 1.5;
    // someone running hasn't been where they are long enough to be smoothed
    return vec4(o, select(0.30, 0.0, up_there));
}
