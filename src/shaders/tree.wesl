// The town's trees: limbs, and sprays of leaves cut out of a picture, moving
// a little in the wind and letting the sun through.
import bevy_pbr::render::mesh_view_bindings::view;
import bevy_pbr::render::mesh_functions;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(1) var leaves: texture_2d<f32>;
@group(3) @binding(2) var leaves_sampler: sampler;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
@group(3) @binding(11) var bark: texture_2d<f32>;
@group(3) @binding(12) var bark_sampler: sampler;
@group(3) @binding(13) var bark_shape: texture_2d<f32>;
@group(3) @binding(14) var twigs: texture_2d<f32>;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;

struct In {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    @location(1) normal: vec4<f32>,
    // its colour, and how much sky it sees through the crown
    @location(2) color: vec4<f32>,
    // where on the picture, whether it's trunk, twig or leaf, and dice
    @location(3) uv: vec4<f32>,
    @location(5) finer: vec4<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) n: vec3<f32>,
    @location(2) color: vec4<f32>,
    @location(3) uv: vec4<f32>,
    @location(4) @interpolate(flat) light: vec3<f32>,
    // where it stood, and how far gone it is
    @location(5) stood: vec4<f32>,
};

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let m = mesh_functions::get_world_from_local(v.instance);
    var p = (m * vec4(v.position, 1.0)).xyz;
    let t = env.sun.w;
    let foot = m[3].xyz;
    // the whole crown sways slowly and its sprays flutter
    let high = max(v.position.y, 0.0) / 11.0;
    let gust = 0.6 + 0.4 * sin(t * 0.37 + foot.x * 0.021 + foot.z * 0.013);
    p += vec3(1.0, 0.0, 0.35) * high * high * gust * (0.16 * sin(t * 0.9 + foot.x * 0.3) + 0.05 * sin(t * 2.3 + foot.z));
    p += step(0.9, v.uv.z) * gust * 0.022 * vec3(sin(t * 3.1 + v.uv.w * 60.0), sin(t * 3.7 + v.uv.w * 90.0) * 0.7, cos(t * 2.7 + v.uv.w * 40.0));
    var n = (m * vec4(v.normal.xyz, 0.0)).xyz;
    o.stood = vec4(p, 0.0);
    if env.broke.x > 20.0 {
        // torn up by the roots
        let c = foot + vec3(0.0, 3.5, 0.0);
        let to = carried(p, n, c, u32(m[3].x * 8.0) * 31u + u32((m[3].z + 2000.0) * 8.0), 1.5);
        p = to.p;
        n = to.n;
        o.stood.w = to.gone;
        if env.broke.x > 60.0 && to.gone < 0.5 {
            // the ones that held lean the way it went
            var s = pcg(u32(foot.x * 13.0) + u32((foot.z + 2000.0) * 17.0));
            let axis = normalize(vec3((rnd(&s) - 0.5) * 0.7, 0.0, -1.0));
            let a = mix(0.15, 0.75, rnd(&s)) * saturate(0.4 + high);
            p = foot + turned(p - foot, axis, a);
            n = turned(n, axis, a);
        }
    }
    o.p = p;
    o.clip = view.clip_from_world * vec4(p, 1.0);
    o.n = n;
    o.color = v.color;
    o.uv = vec4((v.uv.xy * 65280.0 + v.finer.xy * 255.0) / 65535.0, v.uv.zw);
    let tag = mesh_functions::get_tag(v.instance);
    let l = vec3(f32(tag & 255u), f32((tag >> 8u) & 255u), f32((tag >> 16u) & 255u)) / 255.0;
    o.light = l * l * 32.0;
    return o;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let tint = i.color.rgb * i.color.rgb;
    var c: vec3<f32>;
    var n = normalize(i.n);
    let leaf = i.uv.z > 0.9;
    let v = normalize(view.world_position.xyz - i.p);
    let px = max(length(dpdx(i.p)), length(dpdy(i.p)));
    let q = textureSample(leaves, leaves_sampler, i.uv.xy);
    // bark lies on it as it was scanned; twigs are too thin to have a place
    let b = textureSample(bark, bark_sampler, i.uv.xy).rgb;
    let lump = textureSample(bark_shape, bark_sampler, i.uv.xy).xy * 2.0 - 1.0;
    let t = textureSample(twigs, bark_sampler, vec2(i.stood.x * 0.7 + i.stood.z * 0.7, i.stood.y) * 1.3).rgb;
    let e = dpdx(i.p);
    let g = dpdy(i.p);
    let ux = dpdx(i.uv.xy);
    let uy = dpdy(i.uv.xy);
    if leaf {
        // smaller sizes thin out as they blur, so they're let in sooner
        if q.a < mix(0.5, 0.20, smoothstep(0.003, 0.03, px)) { discard; }
        // each a little its own green, and a few have turned
        c = q.rgb * q.rgb * tint * (0.70 + 0.65 * fract(i.uv.w * 7.0));
        c = mix(c, vec3(0.17, 0.13, 0.03) * (0.4 + q.g), 0.55 * smoothstep(0.86, 1.0, fract(i.uv.w * 13.0)));
        if env.broke.x > 60.0 {
            // the water has had most of its leaves, and what's left is brown with it
            if fract(i.uv.w * 29.0) < 0.62 { discard; }
            c = mix(c, vec3(0.135, 0.105, 0.066) * (0.5 + q.g), 0.62 + 0.3 * fract(i.uv.w * 5.0));
        }
        // a dry valley's green, a little gray and a little brown
        c = mix(vec3(dot(c, vec3(0.25, 0.68, 0.07))), c, 0.80) * vec3(1.06, 0.95, 0.90);
        // a leaf isn't flat: it's folded down its middle and curls
        n = normalize(n + (q.g - 0.40) * 0.5 * v);
    } else if i.uv.z > 0.2 {
        c = t * t * 0.85;
    } else {
        c = b * b * 0.80;
        let det = ux.x * uy.y - ux.y * uy.x;
        if abs(det) > 1e-14 {
            let along = normalize((e * uy.y - g * ux.y) / det);
            let down = normalize((g * ux.x - e * uy.x) / det);
            n = normalize(n + (along * lump.x - down * lump.y) * 0.9 * smoothstep(0.02, 0.004, px));
        }
    }
    if env.broke.x > 60.0 { c = mix(c, vec3(0.11, 0.085, 0.055), 0.4 * f32(!leaf)); }
    let sun = select(sunlit(i.stood.xyz, v * 1.2, px), 0.9, env.broke.x > 60.0) * pilot_shadow(env, i.p);
    let nl = dot(n, env.sun.xyz);
    var o = c / PI * env.sun_color.rgb * sun * saturate(nl);
    let sky_seen = pow(saturate(i.color.a), 0.8) * mix(0.65, 1.25, saturate(n.y * 0.5 + 0.5));
    // (in under the crown the sky's blue has been through other leaves first)
    o += c / PI * i.light * sky_seen * mix(vec3(1.0), vec3(1.05, 1.0, 0.76), f32(leaf) * (1.0 - 0.6 * saturate(i.color.a)));
    if leaf {
        // the sun through them, and a sheen off them
        let thru = c * vec3(1.55, 1.45, 0.50);
        o += thru / PI * env.sun_color.rgb * sun * saturate(-nl * 0.8 + 0.2) * 0.75 * (0.6 + 1.2 * pow(saturate(dot(-v, env.sun.xyz)), 4.0));
        o += ggx(n, v, env.sun.xyz, 0.45, vec3(0.04)) * env.sun_color.rgb * sun;
        o += env_brdf(0.5, max(dot(n, v), 0.0), vec3(0.04)) * i.light / PI * sky_seen;
    }
    return vec4(o, max(0.35 * f32(leaf), saturate(i.stood.w * 3.0) * 0.8));
}
