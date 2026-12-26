// What flies off a street full of cars that can't stop: tire smoke, steam out
// of burst radiators, dust, broken glass, sparks, and the rubber they leave on
// the road. One mesh of squares, each put where it is by the time.
import bevy_pbr::render::mesh_view_bindings::view;

@group(3) @binding(0) var<uniform> env: Env;
@group(3) @binding(4) var sky: texture_2d<f32>;
@group(3) @binding(5) var sky_sampler: sampler;
@group(3) @binding(8) var shadow: texture_depth_2d;
@group(3) @binding(9) var shadow_sampler: sampler_comparison;
@group(3) @binding(10) var<uniform> from_sun: FromSun;
@group(3) @binding(14) var street_air: texture_3d<f32>;
@group(3) @binding(15) var air_sampler: sampler;

const SMOKE = 0;
const STEAM = 1;
const DUST = 2;
const GLASS = 3;
const SPARK = 4;
const SKID = 5;

struct In {
    // which corner, and how long it lasts
    @location(0) corner: vec3<f32>,
    // where from, and when
    @location(1) start: vec4<f32>,
    // how fast, and how big
    @location(2) speed: vec4<f32>,
    // what it is, and dice
    @location(3) sort: vec4<f32>,
};
struct Out {
    @builtin(position) clip: vec4<f32>,
    @location(0) p: vec3<f32>,
    @location(1) uv: vec2<f32>,
    // how much of it there is, how old, dice, how high over the road
    @location(2) much: vec4<f32>,
    @location(3) @interpolate(flat) kind: i32,
    @location(4) @interpolate(flat) light: vec3<f32>,
    @location(5) @interpolate(flat) sun: f32,
    @location(6) n: vec3<f32>,
};

@vertex
fn vertex(v: In) -> Out {
    var o: Out;
    let kind = i32(v.sort.x + 0.5);
    let dice = v.sort.y;
    let age = env.broke.x - v.start.w;
    let life = v.corner.z;
    o.kind = kind;
    o.uv = v.corner.xy;
    o.clip = vec4(0.0, 0.0, -1.0, 1.0);
    // the water takes it all
    if age < 0.0 || age > life || env.broke.x > reaches(v.start.x - 6.0, v.start.z) + 0.2 { return o; }
    let eye = view.world_position.xyz;
    let f = age / life;
    var c = v.start.xyz;
    var p: vec3<f32>;
    var size = v.speed.w;
    var much = 1.0;
    let floor_ = low(c.x) + 0.02;
    if kind == SKID {
        let along = normalize(v.speed.xyz + vec3(1e-4, 0.0, 0.0));
        let over = normalize(vec3(-along.z, 0.0, along.x));
        p = c + v.speed.xyz * (v.corner.x * 0.52 + 0.5) + over * v.corner.y * size * 0.5;
        o.n = vec3(0.0, 1.0, 0.0);
    } else {
        var right: vec3<f32>;
        var up: vec3<f32>;
        let back = normalize(eye - c);
        if kind <= DUST {
            // slowed by the air, then only drifting up and down the street
            let drag = select(1.6, 3.2, kind == DUST);
            c += v.speed.xyz * (1.0 - exp(-age * drag)) / drag;
            c += vec3(-0.5, select(0.25, 0.9, kind == STEAM), 0.15) * age * smoothstep(0.0, 1.5, age);
            size *= select(0.35 + 1.5 * sqrt(f), 0.30 + 1.9 * sqrt(f), kind == STEAM);
            much = smoothstep(0.0, 0.10, f) * (1.0 - f) * (1.0 - f);
            let turn = dice * 6.28 + (dice - 0.5) * age * 0.7;
            let r = normalize(cross(vec3(0.0, 1.0, 0.0), back));
            let u = cross(back, r);
            right = r * cos(turn) + u * sin(turn);
            up = u * cos(turn) - r * sin(turn);
            // never right in the lens
            much *= smoothstep(size * 0.4, size * 1.6, distance(eye, c));
        } else {
            // thrown, and once it's down it stays there
            let g = 9.8;
            let h = max(c.y - floor_, 0.0);
            let lands = (v.speed.y + sqrt(max(v.speed.y * v.speed.y + 2.0 * g * h, 0.0))) / g;
            let t = min(age, lands);
            c += v.speed.xyz * t - vec3(0.0, 0.5 * g * t * t, 0.0);
            if kind == GLASS {
                size *= 0.16 + 0.34 * dice * dice;
                // tumbling, and then flat on the road
                let slid = 1.0 - exp(-max(age - lands, 0.0) * 6.0);
                c += vec3(v.speed.x, 0.0, v.speed.z) * 0.06 * slid;
                c.y = max(c.y, floor_ + 0.006);
                let spin = select(age * (9.0 + dice * 20.0), 0.0, age > lands);
                let axis = normalize(vec3(sin(dice * 40.0), 0.4, cos(dice * 57.0)));
                let lie = dice * 6.28;
                right = turned(vec3(cos(lie), 0.0, sin(lie)), axis, spin);
                up = turned(vec3(-sin(lie), 0.0, cos(lie)), axis, spin);
                much = 1.0 - smoothstep(0.9, 1.0, f);
            } else {
                // a streak along the way it's going
                let way = v.speed.xyz - vec3(0.0, g * t, 0.0);
                up = normalize(way) * (1.0 + length(way) * 0.9);
                right = normalize(cross(way, back));
                c.y = max(c.y, floor_);
                much = (1.0 - f) * select(1.0, 0.0, age > lands + 0.1);
            }
        }
        p = c + (right * v.corner.x + up * v.corner.y) * size;
        o.n = normalize(cross(right, up));
    }
    o.p = p;
    o.much = vec4(much, age, dice, p.y - floor_);
    let at = vec3(c.x, max(c.y, floor_ + 0.3), c.z);
    o.light = (air_from(at, 0.0) + air_from(at, 1.0) + air_from(at, 2.0) * 1.5 + air_from(at, 3.0) * 0.5 + air_from(at, 4.0) + air_from(at, 5.0)) / 6.0;
    // what's bounced about inside a puff isn't the sky's blue any more
    if kind <= DUST { o.light = mix(o.light, dot(o.light, vec3(0.30, 0.55, 0.15)) * vec3(1.08, 1.0, 0.88), 0.7); }
    o.sun = sunlit(at, vec3(0.0, 1.0, 0.0), 0.05);
    o.clip = view.clip_from_world * vec4(p, 1.0);
    // rubber lies on the road, not in it
    if kind == SKID || kind == GLASS { o.clip.z *= 1.0008; }
    return o;
}

@fragment
fn fragment(i: Out) -> @location(0) vec4<f32> {
    let v = normalize(view.world_position.xyz - i.p);
    let dice = i.much.z;
    if i.kind == SKID {
        let across = abs(i.uv.y);
        let tread = 0.75 + 0.25 * smoothstep(0.1, 0.3, abs(fract(across * 2.5) - 0.5));
        let a = 0.5 * (1.0 - smoothstep(0.7, 1.0, across)) * tread * (0.6 + 0.5 * noise3(i.p * 5.0));
        return vec4(vec3(0.012) / PI * (i.light + env.sun_color.rgb * env.sun.y * i.sun) * a, a);
    }
    if i.kind == SPARK {
        let a = (1.0 - abs(i.uv.x)) * (1.0 - abs(i.uv.y)) * i.much.x;
        return vec4(vec3(160.0, 62.0, 14.0) * a, 0.0);
    }
    if i.kind == GLASS {
        // little cubes of it, each flashing as it turns
        var n = normalize(i.n);
        if dot(n, v) < 0.0 { n = -n; }
        let r = reflect(-v, n);
        let f = 0.06 + 0.94 * pow(1.0 - saturate(dot(n, v)), 5.0);
        let edge = max(abs(i.uv.x), abs(i.uv.y));
        var c = sky_at(sky, sky_sampler, r, 3.0) * f + i.light * vec3(0.10, 0.13, 0.12) * (0.6 + 0.8 * smoothstep(0.55, 0.95, edge));
        c += ggx(n, v, env.sun.xyz, 0.12, vec3(0.05)) * env.sun_color.rgb * i.sun;
        return vec4(c, 0.55) * i.much.x;
    }
    // puffs: lumpy, thin at the edge, lit from the side the light's on
    let r = length(i.uv);
    if r > 1.0 { discard; }
    let q = vec3(i.uv * 1.7, dice * 40.0 + i.much.y * 0.5);
    let lump = noise3(q) * 0.55 + noise3(q * 2.3 + 9.0) * 0.30 + noise3(q * 5.1 + 3.0) * 0.15;
    var a = saturate((1.0 - r * r) * 1.5 + (lump - 0.55) * 1.7 - 0.25) * i.much.x;
    a *= smoothstep(-0.05, 0.45, i.much.w) * select(select(0.5, 0.42, i.kind == SMOKE), 0.55, i.kind == STEAM);
    var c = select(vec3(0.62, 0.63, 0.65), vec3(0.42, 0.34, 0.25), i.kind == DUST);
    if i.kind == STEAM { c = vec3(0.85); }
    let glow = 0.5 + 1.6 * pow(saturate(dot(-v, env.sun.xyz)), 5.0);
    let o = c * (i.light * (0.75 + 0.5 * lump) / PI * 1.3 + env.sun_color.rgb * i.sun * glow / (PI * 2.2));
    return vec4(o * a, a);
}
