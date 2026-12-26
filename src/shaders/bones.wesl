// ---- where someone's bones are (people.rs lays out the pictures: `bones` is
// two moments side by side, three rows to a bone, and `who` a line to a person
// with the moment they're at for every step, then their colors)
const BEGINS = 24.0;
const RATE = 30.0;

struct Moment {
    // two rows of each of two motions, how far between them, and how much of
    // the second motion
    rows: vec4<i32>,
    f: vec3<f32>,
};
fn moment(who_: i32) -> Moment {
    let steps = i32(textureDimensions(who).x) - 2;
    let w = textureLoad(who, vec2(0, who_), 0);
    if w.w > 0.5 {
        // back and forth
        let x = (env.sun.w + w.z) * RATE / (w.y - 1.0) * 0.5;
        let r = abs(fract(x) * 2.0 - 1.0) * (w.y - 1.01);
        let a = i32(w.x) + i32(r);
        return Moment(vec4(a, a + 1, a, a), vec3(fract(r), 0.0, 0.0));
    }
    let s = clamp((env.broke.x - BEGINS) * RATE, 0.0, f32(steps) - 1.01);
    let p = textureLoad(who, vec2(i32(s), who_), 0);
    let q = textureLoad(who, vec2(i32(s) + 1, who_), 0);
    let near = select(q, p, fract(s) < 0.5);
    // a motion starting again isn't run through backwards
    let at = select(near.xy, mix(p.xy, q.xy, fract(s)), abs(q.xy - p.xy) < vec2(3.0));
    let a = vec2<i32>(at);
    return Moment(vec4(a.x, a.x + 1, a.y, a.y + 1), vec3(fract(at), mix(p.z, q.z, fract(s))));
}
fn bone_row(row: i32, k: i32) -> vec4<f32> {
    return textureLoad(bones, vec2((row & 1) * 66 + k, row >> 1u), 0);
}
struct Bone {
    x: vec4<f32>,
    y: vec4<f32>,
    z: vec4<f32>,
};
fn bone(m: Moment, b: i32) -> Bone {
    var o: Bone;
    o.x = mix(bone_row(m.rows.x, b * 3), bone_row(m.rows.y, b * 3), m.f.x);
    o.y = mix(bone_row(m.rows.x, b * 3 + 1), bone_row(m.rows.y, b * 3 + 1), m.f.x);
    o.z = mix(bone_row(m.rows.x, b * 3 + 2), bone_row(m.rows.y, b * 3 + 2), m.f.x);
    if m.f.z > 0.002 {
        o.x = mix(o.x, mix(bone_row(m.rows.z, b * 3), bone_row(m.rows.w, b * 3), m.f.y), m.f.z);
        o.y = mix(o.y, mix(bone_row(m.rows.z, b * 3 + 1), bone_row(m.rows.w, b * 3 + 1), m.f.y), m.f.z);
        o.z = mix(o.z, mix(bone_row(m.rows.z, b * 3 + 2), bone_row(m.rows.w, b * 3 + 2), m.f.y), m.f.z);
    }
    return o;
}
fn moved(b: Bone, p: vec3<f32>) -> vec3<f32> {
    let q = vec4(p, 1.0);
    return vec3(dot(b.x, q), dot(b.y, q), dot(b.z, q));
}
