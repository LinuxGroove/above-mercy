//! Reading what `tools/bake` worked out: the canyon's meshes with their
//! light, the light in the air, the sky, and the photo scans.

use bevy::asset::RenderAssetUsages;
use bevy::image::{ImageAddressMode, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::mesh::{Indices, MeshVertexAttribute, PrimitiveTopology, VertexAttributeValues, VertexFormat};
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat, TextureViewDescriptor, TextureViewDimension};
#[cfg(not(target_os = "android"))]
use std::path::PathBuf;

/// The way a corner faces, and how much of the sun reaches it.
pub const FACING: MeshVertexAttribute = MeshVertexAttribute::new("Facing", 988_540_101, VertexFormat::Snorm16x4);
/// Its colour (square rooted), and how much of it is soil.
pub const TINT: MeshVertexAttribute = MeshVertexAttribute::new("Tint", 988_540_102, VertexFormat::Unorm8x4);
/// The light from the sky and the rock round it, and how open it is.
pub const LIGHT: MeshVertexAttribute = MeshVertexAttribute::new("Light", 988_540_103, VertexFormat::Unorm8x4);
/// Which way most of that light comes from.
pub const BENT: MeshVertexAttribute = MeshVertexAttribute::new("Bent", 988_540_104, VertexFormat::Snorm8x4);
/// Roughness, metal, glow and which scan.
pub const MAKE: MeshVertexAttribute = MeshVertexAttribute::new("Make", 988_540_105, VertexFormat::Unorm8x4);

/// Where the game's files are: beside the program, in a Mac app's Resources,
/// or the source's own.
#[cfg(not(target_os = "android"))]
fn assets() -> PathBuf {
    if let Some(d) = std::env::var_os("ABOVE_MERCY_ASSETS") {
        return d.into();
    }
    let program = std::env::current_exe().ok();
    let beside = program.as_deref().and_then(|p| p.parent()).map(|p| [p.join("assets"), p.join("../Resources/assets")]);
    beside.into_iter().flatten().find(|p| p.join("bake").is_dir()).unwrap_or_else(|| PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/assets")))
}

/// A file of the game's, whole.
#[cfg(target_os = "android")]
pub fn bytes(name: &str) -> Vec<u8> {
    use std::io::Read;
    // packed in the app itself (android/app/build.gradle)
    let app = bevy::android::ANDROID_APP.get().expect("the app");
    let path = std::ffi::CString::new(name).expect("a plain name");
    let mut file = app.asset_manager().open(&path).unwrap_or_else(|| panic!("{name} isn't in the app"));
    let mut out = Vec::with_capacity(file.length());
    file.read_to_end(&mut out).unwrap_or_else(|e| panic!("{name}: {e}"));
    out
}

/// A file of the game's, whole.
#[cfg(not(target_os = "android"))]
pub fn bytes(name: &str) -> Vec<u8> {
    let path = assets().join(name);
    std::fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

/// One of the game's pictures.
pub fn picture(name: &str) -> image::DynamicImage {
    image::load_from_memory(&bytes(name)).unwrap_or_else(|e| panic!("{name}: {e}"))
}

fn u32_at(b: &[u8], at: &mut usize) -> usize {
    let v = u32::from_le_bytes(b[*at..*at + 4].try_into().unwrap());
    *at += 4;
    v as usize
}

/// Every mesh in one of the packed files.
pub fn meshes(name: &str) -> Vec<Mesh> {
    let packed = bytes(&format!("bake/{name}.mesh"));
    let raw = zstd::decode_all(&packed[..]).expect("a packed mesh");
    let mut at = 0;
    let count = u32_at(&raw, &mut at);
    (0..count)
        .map(|_| {
            let (n, k) = (u32_at(&raw, &mut at), u32_at(&raw, &mut at));
            let v = &raw[at..at + n * 36];
            at += n * 36;
            let i: Vec<u32> = raw[at..at + k * 4].chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect();
            at += k * 4;
            let mut pos = Vec::with_capacity(n);
            let mut facing = Vec::with_capacity(n);
            let (mut tint, mut light, mut bent, mut make) = (Vec::with_capacity(n), Vec::with_capacity(n), Vec::with_capacity(n), Vec::with_capacity(n));
            for c in v.chunks_exact(36) {
                let f = |o: usize| f32::from_le_bytes(c[o..o + 4].try_into().unwrap());
                let s = |o: usize| i16::from_le_bytes(c[o..o + 2].try_into().unwrap());
                let q = |o: usize| [c[o], c[o + 1], c[o + 2], c[o + 3]];
                pos.push([f(0), f(4), f(8)]);
                facing.push([s(12), s(14), s(16), s(18)]);
                tint.push(q(20));
                light.push(q(24));
                bent.push(q(28).map(|b| b as i8));
                make.push(q(32));
            }
            Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
                .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, pos)
                .with_inserted_attribute(FACING, VertexAttributeValues::Snorm16x4(facing))
                .with_inserted_attribute(TINT, VertexAttributeValues::Unorm8x4(tint))
                .with_inserted_attribute(LIGHT, VertexAttributeValues::Unorm8x4(light))
                .with_inserted_attribute(BENT, VertexAttributeValues::Snorm8x4(bent))
                .with_inserted_attribute(MAKE, VertexAttributeValues::Unorm8x4(make))
                .with_inserted_indices(Indices::U32(i))
        })
        .collect()
}

/// Two-byte numbers packed as how much each differs from the one before it in
/// its row, all the low bytes first.
pub fn from_steps(packed: &[u8], row: usize) -> Vec<u8> {
    let (low, high) = packed.split_at(packed.len() / 2);
    let mut out = Vec::with_capacity(packed.len());
    for (l, h) in low.chunks_exact(row).zip(high.chunks_exact(row)) {
        let mut v = 0u16;
        for (l, h) in l.iter().zip(h) {
            v = v.wrapping_add(u16::from_le_bytes([*l, *h]));
            out.extend_from_slice(&v.to_le_bytes());
        }
    }
    out
}

pub fn sampler(u: ImageAddressMode, v: ImageAddressMode, aniso: u16) -> ImageSampler {
    ImageSampler::Descriptor(ImageSamplerDescriptor {
        address_mode_u: u,
        address_mode_v: v,
        address_mode_w: ImageAddressMode::ClampToEdge,
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        mipmap_filter: ImageFilterMode::Linear.into(),
        anisotropy_clamp: aniso,
        ..default()
    })
}

/// A picture of numbers as it is on disk.
pub fn raw(data: Vec<u8>, w: u32, h: u32, d: u32, format: TextureFormat, mips: u32) -> Image {
    let dim = if d > 1 { TextureDimension::D3 } else { TextureDimension::D2 };
    // a bake that's grown must not be cut short: what goes round would jump
    if mips == 1 {
        assert_eq!(data.len(), (w * h * d * format.block_copy_size(None).unwrap()) as usize, "a bake of {w} by {h} by {d}");
    }
    let mut im = Image::new_uninit(Extent3d { width: w, height: h, depth_or_array_layers: d }, dim, format, RenderAssetUsages::RENDER_WORLD);
    im.data = Some(data);
    im.texture_descriptor.mip_level_count = mips;
    im.sampler = sampler(ImageAddressMode::ClampToEdge, ImageAddressMode::ClampToEdge, 1);
    im
}

/// Four bytes to a pixel and every smaller size of it, each a box of the last.
pub fn mips(mut a: Vec<u8>, mut w: usize, mut h: usize, normals: bool) -> (Vec<u8>, u32) {
    let mut out = a.clone();
    let mut n = 1;
    while w > 1 || h > 1 {
        let (nw, nh) = ((w / 2).max(1), (h / 2).max(1));
        let mut b = vec![0u8; nw * nh * 4];
        for y in 0..nh {
            for x in 0..nw {
                let (x0, y0) = ((x * 2).min(w - 1), (y * 2).min(h - 1));
                let (x1, y1) = ((x0 + 1).min(w - 1), (y0 + 1).min(h - 1));
                for c in 0..4 {
                    let s: u32 = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)].iter().map(|&(x, y)| a[(y * w + x) * 4 + c] as u32).sum();
                    b[(y * nw + x) * 4 + c] = ((s + 2) / 4) as u8;
                }
            }
        }
        out.extend_from_slice(&b);
        (a, w, h, n) = (b, nw, nh, n + 1);
    }
    let _ = normals;
    (out, n)
}

/// The scans in the order the shaders number them (tools/pack-assets.sh reads
/// this line for what to ship).
const SCANS: [&str; 7] = ["rock_face_03", "rock_boulder_dry", "cliff_side", "dry_ground_rocks", "coast_sand_rocks_02", "concrete_wall_008", "rock_face"];

/// The scans as two stacks: colour against each one's middle tone (half is
/// the middle), and shape (which way it leans, height and roughness).
pub fn scans(size: u32) -> (Image, Image) {
    let open = |id: &str, what: &str, ext: &str| {
        let im = picture(&format!("scans/{id}_{what}.{ext}"));
        if im.width() == size { im } else { im.resize_exact(size, size, image::imageops::FilterType::Triangle) }
    };
    let layers: Vec<(Vec<u8>, Vec<u8>, u32)> = std::thread::scope(|s| {
        let jobs: Vec<_> = SCANS
            .iter()
            .map(|id| {
                let open = &open;
                s.spawn(move || {
                    let (c, n) = (open(id, "col", "jpg").to_rgb8(), open(id, "nor", "jpg").to_rgb8());
                    let (d, r) = (open(id, "disp", "png").to_luma8(), open(id, "rough", "jpg").to_luma8());
                    let lin = |v: u8| (v as f32 / 255.0).powf(2.2);
                    let count = (size * size) as f32;
                    let mut mid = [0.0f32; 3];
                    for p in c.pixels() {
                        (0..3).for_each(|k| mid[k] += lin(p.0[k]) / count);
                    }
                    let grey = (mid[0] + mid[1] + mid[2]) / 3.0;
                    // heights fill the whole range
                    let mut h: Vec<u8> = d.pixels().map(|p| p.0[0]).collect();
                    h.sort_unstable();
                    let (lo, hi) = (h[h.len() / 50] as f32, h[h.len() - h.len() / 50 - 1] as f32);
                    let mut a = Vec::with_capacity((size * size * 4) as usize);
                    let mut b = Vec::with_capacity((size * size * 4) as usize);
                    for (((p, n), d), r) in c.pixels().zip(n.pixels()).zip(d.pixels()).zip(r.pixels()) {
                        let v = [0, 1, 2].map(|k| lin(p.0[k]) / mid[k]);
                        let g = (0..3).map(|k| lin(p.0[k])).sum::<f32>() / 3.0 / grey;
                        // half its own hues, so the canyon's colours lead
                        for v in v {
                            a.push(((v * 0.55 + g * 0.45) * 0.5).clamp(0.0, 1.0).sqrt().mul_add(255.0, 0.5) as u8);
                        }
                        a.push(255);
                        b.extend_from_slice(&[n.0[0], n.0[1], (((d.0[0] as f32 - lo) / (hi - lo).max(1.0)).clamp(0.0, 1.0) * 255.0) as u8, r.0[0]]);
                    }
                    let (a, m) = mips(a, size as usize, size as usize, false);
                    let (b, _) = mips(b, size as usize, size as usize, true);
                    (a, b, m)
                })
            })
            .collect();
        jobs.into_iter().map(|j| j.join().unwrap()).collect()
    });
    let m = layers[0].2;
    let of = |pick: fn(&(Vec<u8>, Vec<u8>, u32)) -> &Vec<u8>| stack(layers.iter().map(pick), size, size, m, 8);
    (of(|l| &l.0), of(|l| &l.1))
}

/// Pictures of the same size, one behind the other.
pub fn sheets(names: &[String], size: u32) -> Image {
    let layers: Vec<(Vec<u8>, u32)> = std::thread::scope(|s| {
        let jobs: Vec<_> = names
            .iter()
            .map(|n| {
                s.spawn(move || {
                    let im = picture(n);
                    let im = if im.width() == size { im } else { im.resize_exact(size, size, image::imageops::FilterType::Triangle) };
                    mips(im.to_rgba8().into_raw(), size as usize, size as usize, false)
                })
            })
            .collect();
        jobs.into_iter().map(|j| j.join().unwrap()).collect()
    });
    let m = layers[0].1;
    stack(layers.iter().map(|l| &l.0), size, size, m, 4)
}

/// The rooms behind the town's windows, one to a layer, with how deep each dot
/// is where a picture keeps what's see-through.
pub fn rooms(small: bool) -> Image {
    const HIGH: u32 = 466;
    let (mut color, mut deep) = (picture("bake/rooms.jpg").to_rgb8(), picture("bake/rooms_deep.png").to_luma8());
    let count = color.height() / HIGH;
    let (mut w, mut h) = (color.width(), HIGH);
    if small {
        (w, h) = (w / 2, h / 2);
        color = image::imageops::resize(&color, w, h * count, image::imageops::FilterType::Triangle);
        deep = image::imageops::resize(&deep, w, h * count, image::imageops::FilterType::Nearest);
    }
    let all: Vec<u8> = color.pixels().zip(deep.pixels()).flat_map(|(c, d)| [c.0[0], c.0[1], c.0[2], d.0[0]]).collect();
    let layers: Vec<(Vec<u8>, u32)> = all.chunks_exact((w * h * 4) as usize).map(|l| mips(l.to_vec(), w as usize, h as usize, false)).collect();
    let mut im = stack(layers.iter().map(|l| &l.0), w, h, layers[0].1, 1);
    im.sampler = sampler(ImageAddressMode::ClampToEdge, ImageAddressMode::ClampToEdge, 1);
    im
}

/// Pictures of one size as the layers of one.
fn stack<'a>(layers: impl ExactSizeIterator<Item = &'a Vec<u8>>, w: u32, h: u32, mips: u32, aniso: u16) -> Image {
    let n = layers.len() as u32;
    let mut im = raw(layers.flatten().copied().collect(), w, h, 1, TextureFormat::Rgba8Unorm, mips);
    im.texture_descriptor.size.depth_or_array_layers = n;
    im.texture_view_descriptor = Some(TextureViewDescriptor { dimension: Some(TextureViewDimension::D2Array), ..default() });
    im.sampler = sampler(ImageAddressMode::Repeat, ImageAddressMode::Repeat, aniso);
    im
}

/// The dam's concrete close up (tools/bake/concrete.py): three panels and
/// the wall broken open, twice as wide as tall, as their colour and shape.
pub fn panels(high: u32) -> (Image, Image) {
    let mut both = ["col", "shape"].map(|what| {
        let layers: Vec<(Vec<u8>, u32)> = std::thread::scope(|s| {
            let jobs: Vec<_> = (0..4)
                .map(|k| {
                    s.spawn(move || {
                        let im = picture(&format!("bake/panel{k}_{what}.jpg"));
                        let im = if im.height() == high { im } else { im.resize_exact(high * 2, high, image::imageops::FilterType::Triangle) };
                        mips(im.to_rgba8().into_raw(), high as usize * 2, high as usize, false)
                    })
                })
                .collect();
            jobs.into_iter().map(|j| j.join().unwrap()).collect()
        });
        Some(stack(layers.iter().map(|l| &l.0), high * 2, high, layers[0].1, 16))
    });
    (both[0].take().unwrap(), both[1].take().unwrap())
}
