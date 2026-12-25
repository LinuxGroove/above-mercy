//! The glass the touch controls are made of, drawn from numbers when the game
//! starts, as Potluck's are: pieces of a ring round a stick, and the marks on them. A white edge
//! over a thin dark one shows on snow and in a cave alike, so the glass
//! itself can stay clear.

use bevy::asset::RenderAssetUsages;
use bevy::image::ImageSampler;
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};

/// How solid each part is: its edge, its tint, and a stick's knob.
pub const LINE: f32 = 0.85;
pub const TINT: f32 = 0.24;
pub const KNOB: f32 = 0.42;

pub const INK: Color = Color::srgb(1.0, 0.976, 0.925);
pub const MINT: Color = Color::srgb(0.357, 0.89, 0.753);
pub const DARK: Color = Color::srgb(0.055, 0.075, 0.114);
/// Behind every white line.
pub const EDGE: Color = Color::srgb(0.02, 0.027, 0.047);

/// Pixels drawn for each line of the screen.
const FINE: f32 = 2.0;

/// A picture `size` lines square, from what's at each spot off its middle.
fn drawn(size: f32, at: impl Fn(Vec2) -> [f32; 4]) -> Image {
    let n = (size * FINE) as u32;
    let mut data = Vec::with_capacity((n * n * 4) as usize);
    for y in 0..n {
        for x in 0..n {
            let p = (Vec2::new(x as f32, y as f32) + 0.5) / FINE - size / 2.0;
            data.extend(at(p).map(|v| (v.clamp(0.0, 1.0) * 255.0).round() as u8));
        }
    }
    let mut img = Image::new(Extent3d { width: n, height: n, depth_or_array_layers: 1 }, TextureDimension::D2, data, TextureFormat::Rgba8UnormSrgb, RenderAssetUsages::RENDER_WORLD);
    img.sampler = ImageSampler::linear();
    img
}

/// One colour, this solid, over another.
fn over(under: [f32; 4], c: Color, a: f32) -> [f32; 4] {
    let c = c.to_srgba();
    let all = a + under[3] * (1.0 - a);
    if all <= 0.0 {
        return [0.0; 4];
    }
    let mix = |new: f32, old: f32| (new * a + old * under[3] * (1.0 - a)) / all;
    [mix(c.red, under[0]), mix(c.green, under[1]), mix(c.blue, under[2]), all]
}

/// How much of a pixel a line this wide covers, this far from its middle.
fn cover(d: f32, wide: f32) -> f32 {
    ((wide / 2.0 - d) * FINE + 0.5).clamp(0.0, 1.0)
}

/// How round a piece's corners are.
const CORNER: f32 = 14.0;

/// How far a spot is inside (less than 0) or outside a piece of a ring: from
/// the ring's middle, between two distances and two angles in degrees.
pub fn piece_at(p: Vec2, [near, far]: [f32; 2], [from, to]: [f32; 2]) -> f32 {
    let r = p.length();
    let off = ((-p.y).atan2(p.x) - ((from + to) / 2.0).to_radians() + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
    let half = ((to - from) / 2.0).to_radians();
    let q = Vec2::new((r - (near + far) / 2.0).abs() - (far - near) / 2.0, (off.abs() - half) * r) + CORNER;
    q.max(Vec2::ZERO).length() + q.x.max(q.y).min(0.0) - CORNER
}

/// How big a piece's picture is.
pub const PIECE: f32 = 220.0;

/// A piece of a ring, its picture's middle at `mid` from the ring's.
pub fn piece(rings: [f32; 2], angles: [f32; 2], mid: Vec2, lit: bool) -> Image {
    let (edge, tint, line, fill) = if lit { (1.0, 0.34, MINT, MINT) } else { (LINE, TINT, Color::WHITE, DARK) };
    drawn(PIECE, |p| {
        let d = piece_at(p + mid, rings, angles);
        let c = over([0.0; 4], fill, tint * (0.5 - d * FINE).clamp(0.0, 1.0));
        let c = over(c, EDGE, edge * 0.5 * cover(d.abs(), 5.0));
        over(c, line, edge * cover(d.abs(), 2.4))
    })
}

/// The marks, on a 48 by 48 sheet: M starts a line, L, H and V go on, Q
/// bends and T bends on, Z closes and O is a circle.
pub const MARKS: [(&str, &str); 4] = [
    ("rise", "M24 6L10 20M24 6L38 20M24 6V24M16 30V40M24 30V43M32 30V40"),
    ("sink", "M24 42L10 28M24 42L38 28M24 42V24M16 18V8M24 18V5M32 18V8"),
    ("grout", "M6 41L15 32M12 29L18 35M16 31L30 17M35 12L41 6M37 17H44M31 11V4M36 22L41 27M26 12L21 7"),
    ("menu", "M10 14H38M10 24H38M10 34H38"),
];

/// A mark's lines, end to end.
fn lines(marks: &str) -> Vec<(Vec2, Vec2)> {
    let mut out = vec![];
    let (mut at, mut start, mut bend) = (Vec2::ZERO, Vec2::ZERO, Vec2::ZERO);
    let mut rest = marks;
    while let Some(what) = rest.chars().next() {
        let end = rest[1..].find(|c: char| c.is_ascii_uppercase()).map_or(rest.len(), |i| i + 1);
        let n: Vec<f32> = rest[1..end].split_whitespace().map(|n| n.parse().expect("a number in a mark")).collect();
        rest = &rest[end..];
        let to = match what {
            'H' => Vec2::new(n[0], at.y),
            'V' => Vec2::new(at.x, n[0]),
            'Q' => Vec2::new(n[2], n[3]),
            'Z' => start,
            _ => Vec2::new(n[0], n[1]),
        };
        match what {
            'M' => start = to,
            'O' => {
                let spot = |i: u32| to + Vec2::from_angle(i as f32 * std::f32::consts::TAU / 20.0) * n[2];
                out.extend((0..20).map(|i| (spot(i), spot(i + 1))));
            }
            'Q' | 'T' => {
                bend = if what == 'Q' { Vec2::new(n[0], n[1]) } else { at * 2.0 - bend };
                let spot = |i: u32| {
                    let t = i as f32 / 8.0;
                    at.lerp(bend, t).lerp(bend.lerp(to, t), t)
                };
                out.extend((0..8).map(|i| (spot(i), spot(i + 1))));
            }
            _ => out.push((at, to)),
        }
        at = to;
    }
    out
}

/// A mark's picture is this much bigger than its sheet, for its dark edge.
pub const ROOM: f32 = 56.0 / 48.0;

/// A mark, white with a thin dark edge.
pub fn mark(marks: &str) -> Image {
    let lines = lines(marks);
    drawn(48.0 * ROOM, |p| {
        let p = p + 24.0;
        let d = lines.iter().map(|(a, b)| {
            let along = ((p - a).dot(b - a) / (b - a).length_squared().max(0.001)).clamp(0.0, 1.0);
            p.distance(a.lerp(*b, along))
        }).fold(f32::MAX, f32::min);
        over(over([0.0; 4], EDGE, 0.5 * cover(d, 7.8)), INK, cover(d, 4.2))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn marks_are_lines_on_their_sheet() {
        for (name, m) in MARKS {
            let l = lines(m);
            assert!(l.len() > 2, "{name}");
            for p in l.iter().flat_map(|(a, b)| [a, b]) {
                assert!(p.min_element() >= 0.0 && p.max_element() <= 48.0, "{name} goes off its sheet at {p}");
            }
        }
        assert_eq!(lines("M1 2H5V9Z").last(), Some(&(Vec2::new(5.0, 9.0), Vec2::new(1.0, 2.0))));
    }
}
