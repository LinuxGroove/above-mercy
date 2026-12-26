// What people and moving cars take away from the light on the road under them:
// the sun, in the shape of whoever's in its way, and the sky close to their
// feet or under the car. It only darkens the picture that's there.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var bones: texture_2d<f32>;
@group(3) @binding(2) var who: texture_2d<f32>;
@group(3) @binding(3) var cars: texture_2d<f32>;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;
@group(3) @binding(14) var street_air: texture_3d<f32>;
@group(3) @binding(15) var air_sampler: sampler;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    // for people, where the shadows of their joints fall, as the way across
    // the road from the middle: head and neck, chest and hips, then knees,
    // feet, elbows and hands, left and right
    @location(1) @interpolate(flat) a: vec4<f32>,
    @location(2) @interpolate(flat) b: vec4<f32>,
    @location(3) @interpolate(flat) c: vec4<f32>,
    @location(4) @interpolate(flat) d: vec4<f32>,
    @location(5) @interpolate(flat) e: vec4<f32>,
    @location(6) @interpolate(flat) f: vec4<f32>,
    // under each foot, and how high they are
    @location(7) @interpolate(flat) feet: vec4<f32>,
    @location(8) @interpolate(flat) high: vec4<f32>,
    @location(9) @interpolate(flat) tag: u32,
    // for cars, the way into their own places
    @location(10) @interpolate(flat) x: vec4<f32>,
    @location(11) @interpolate(flat) y: vec4<f32>,
    @location(12) @interpolate(flat) z: vec4<f32>,
    // across the road from the middle of them
    @location(13) off: vec2<f32>,
    @location(14) @interpolate(flat) lean: vec2<f32>,
};

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = mesh_functions::get_world_from_local(v.instance);
    o.tag = mesh_functions::get_tag(v.instance);
    let slope = -env.sun.xz / env.sun.y;
    let at = m[3].xyz;
    o.lean = vec2(0.0);
    var lo = vec2(0.0);
    var hi = vec2(0.0);
    var ground = at.y;
    if (o.tag >> 31u) == 1u {
        ground = low(at.x) + 0.02 + select(0.0, 0.14, abs(at.z + 96.0) > 6.0);
        let size = vec2(textureLoad(cars, vec2(i32(o.tag & 127u), 4), 0).w, textureLoad(cars, vec2(i32(o.tag & 127u), 5), 0).w);
        let far = length(size) + 0.9;
        let top = max(at.y + 1.5 - ground, 0.5);
        lo = min(vec2(-far), vec2(-far) + slope * top);
        hi = max(vec2(far), vec2(far) + slope * top);
        // a turn and a move turned back
        o.x = vec4(m[0].xyz, -dot(m[0].xyz, at));
        o.y = vec4(m[1].xyz, -dot(m[1].xyz, at));
        o.z = vec4(m[2].xyz, -dot(m[2].xyz, at));
        o.high = vec4(size, 0.0, 0.0);
        if env.broke.x > reaches(at.x - 6.0, at.z) { o.clip = vec4(0.0, 0.0, -1.0, 1.0); return o; }
    } else {
        let t = moment(i32(o.tag));
        let steps = i32(textureDimensions(who).x) - 2;
        let joints = i32(textureLoad(who, vec2(steps + 1, i32(o.tag)), 0).w);
        // up on the hill the ground isn't level
        var rise = vec2(0.0);
        if at.y > 40.0 { rise = textureLoad(who, vec2(1, i32(o.tag)), 0).xy; }
        var on = array(5, 3, 0, 15, 19, 17, 21, 8, 12, 9, 13);
        var fall: array<vec2<f32>, 11>;
        var feet: array<vec3<f32>, 2>;
        for (var k = 0; k < 11; k++) {
            var j = bone_row(joints, on[k] * 3).xyz;
            if k == 0 { j += vec3(0.0, 0.09, 0.01); }
            let p = (m * vec4(moved(bone(t, on[k]), j), 1.0)).xyz;
            if k == 5 || k == 6 { feet[k - 5] = p; }
            let h = max(p.y - ground - dot(rise, p.xz - at.xz) - 0.02, 0.0) / max(1.0 + dot(rise, slope), 0.3);
            fall[k] = p.xz - at.xz + slope * h;
            lo = min(lo, min(fall[k], p.xz - at.xz) - 0.32);
            hi = max(hi, max(fall[k], p.xz - at.xz) + 0.32);
        }
        o.a = vec4(fall[0], fall[1]);
        o.b = vec4(fall[2], 0.0, 0.0);
        o.c = vec4(fall[3], fall[4]);
        o.d = vec4(fall[5], fall[6]);
        o.e = vec4(fall[7], fall[8]);
        o.f = vec4(fall[9], fall[10]);
        o.feet = vec4(feet[0].xz - at.xz, feet[1].xz - at.xz);
        let hips = (m * vec4(moved(bone(t, 0), bone_row(joints, 0).xyz), 1.0)).xyz;
        o.high = vec4(feet[0].y - ground, feet[1].y - ground, hips.y - ground, 0.0);
        o.b.z = hips.x - at.x;
        o.b.w = hips.z - at.z;
        ground += 0.012;
        o.lean = rise;
    }
    let k = v.position.xz * 0.5 + 0.5;
    let off = mix(lo, hi, k);
    o.off = off;
    o.p = vec3(at.x + off.x, ground + dot(o.lean, off), at.z + off.y);
    o.clip = view.clip_from_world * vec4(o.p, 1.0);
    // the hill is rougher than the road
    o.clip.z *= select(1.0006, 1.012, at.y > 40.0);
    return o;
}

fn limb(p: vec2<f32>, a: vec2<f32>, b: vec2<f32>, ra: f32, rb: f32) -> f32 {
    let d = b - a;
    let f = saturate(dot(p - a, d) / max(dot(d, d), 1e-5));
    return length(p - a - d * f) - mix(ra, rb, f);
}
// how much of a way toward the sun is inside a box, in metres
fn inside(p: vec3<f32>, r: vec3<f32>, lo: vec3<f32>, hi: vec3<f32>) -> f32 {
    let a = (lo - p) / r;
    let b = (hi - p) / r;
    let n = min(a, b);
    let f = max(a, b);
    return min(f.x, min(f.y, f.z)) - max(max(n.x, max(n.y, n.z)), 0.0);
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    var sun = 1.0;
    var sky = 1.0;
    if (i.tag >> 31u) == 1u {
        let p = vec4(i.p, 1.0);
        let q = vec3(dot(i.x, p), dot(i.y, p), dot(i.z, p));
        let s = vec3(dot(i.x.xyz, env.sun.xyz), dot(i.y.xyz, env.sun.xyz), dot(i.z.xyz, env.sun.xyz)) + 1e-4;
        let l = i.high.x;
        let w = i.high.y;
        let body = inside(q, s, vec3(-l * 0.97, 0.22, -w * 0.94), vec3(l * 0.97, 0.88, w * 0.94));
        let cab = inside(q, s, vec3(-l * 0.72, 0.85, -w * 0.76), vec3(l * 0.32, 1.38, w * 0.76));
        sun = 1.0 - smoothstep(-0.03, 0.12, max(body, cab));
        // the same shade a parked one has under it, less when it's in the air
        let e = (abs(q.xz) - vec2(l, w) * vec2(0.97, 0.90)) / 0.42;
        let out = length(max(e, vec2(0.0))) + min(max(e.x, e.y), 0.0);
        let air = saturate(-q.y / 1.2);
        sky = mix(mix(0.07, 1.0, smoothstep(-0.7, 1.7, out)), 1.0, air);
    } else {
        let q = i.off;
        // softer the further it falls
        let head = limb(q, i.a.xy, i.a.zw, 0.10, 0.06);
        let trunk = limb(q, i.a.zw, i.b.xy, 0.17, 0.15);
        let legs = min(min(limb(q, i.b.xy, i.c.xy, 0.10, 0.06), limb(q, i.b.xy, i.c.zw, 0.10, 0.06)), min(limb(q, i.c.xy, i.d.xy, 0.065, 0.05), limb(q, i.c.zw, i.d.zw, 0.065, 0.05)));
        let arms = min(min(limb(q, i.a.zw, i.e.xy, 0.09, 0.045), limb(q, i.a.zw, i.e.zw, 0.09, 0.045)), min(limb(q, i.e.xy, i.f.xy, 0.045, 0.045), limb(q, i.e.zw, i.f.zw, 0.045, 0.045)));
        sun = smoothstep(-0.02, 0.05, min(min(head, trunk), min(legs, arms)));
        let a = q - i.feet.xy;
        let b = q - i.feet.zw;
        let near = 0.62 * exp(-dot(a, a) / 0.018) * exp(-max(i.high.x - dot(i.lean, i.feet.xy) - 0.05, 0.0) * 9.0) + 0.62 * exp(-dot(b, b) / 0.018) * exp(-max(i.high.y - dot(i.lean, i.feet.zw) - 0.05, 0.0) * 9.0);
        let h = q - i.b.zw;
        sky = saturate(1.0 - near) * (1.0 - 0.30 * exp(-dot(h, h) / 0.22) * saturate(1.5 - i.high.z));
    }
    let up = air_from(i.p + vec3(0.0, 0.1, 0.0), 2.0);
    let full = env.sun_color.rgb * env.sun.y * sunlit(i.p, vec3(0.0, 1.0, 0.0), 0.03);
    return vec4((full * sun + up * sky) / (full + up), 1.0);
}
