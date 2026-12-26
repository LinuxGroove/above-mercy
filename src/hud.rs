//! What's written over the picture: the clock, how many are out of Mercy,
//! what the dam has left and the grout in the tank. Nothing else.

use bevy::prelude::*;

use crate::cracks::Wall;
use crate::pilot::Pilot;
use crate::story::Flying;

/// How many people live in Mercy, and how long it takes to get them all out.
pub const PEOPLE: f32 = 2140.0;
const ALL_OUT: f32 = 900.0;

#[derive(Component)]
enum Says {
    Clock,
    People,
    Dam,
    End,
}
#[derive(Component)]
enum Fills {
    Dam,
    Tank,
}
#[derive(Component)]
struct Sight;

/// The two bars' corners, which make room for the sticks on a phone (`touch`).
#[derive(Component)]
pub enum Corner {
    Left,
    Right,
}

#[derive(Resource, Clone)]
pub struct Fonts {
    pub bold: Handle<Font>,
    pub plain: Handle<Font>,
}

pub fn plugin(app: &mut App) {
    let mut fonts = app.world_mut().resource_mut::<Assets<Font>>();
    let bold = fonts.add(Font::from_bytes(include_bytes!("../assets/fonts/Barlow-SemiBold.ttf").to_vec()));
    let plain = fonts.add(Font::from_bytes(include_bytes!("../assets/fonts/Barlow-Medium.ttf").to_vec()));
    app.insert_resource(Fonts { bold, plain }).add_systems(Startup, build).add_systems(Update, tell);
}

/// How many are out after this long: slow to start, then most of the town.
pub fn out(time: f32) -> u32 {
    let f = (time / ALL_OUT).clamp(0.0, 1.0);
    (PEOPLE * f * f * (3.0 - 2.0 * f)) as u32
}

/// What became of the people of Mercy.
#[derive(Debug, PartialEq)]
pub struct Toll {
    /// By road, before it went.
    pub out: u32,
    /// Up the hillsides, in time.
    pub high: u32,
    pub lost: u32,
}

/// How many had got where when the dam went. The longer it held, the more of
/// those still in town had been told, and were already climbing.
pub fn toll(time: f32) -> Toll {
    let out = out(time);
    let rest = PEOPLE as u32 - out;
    let f = (time / 720.0).clamp(0.0, 1.0);
    let high = (rest as f32 * (0.30 + 0.60 * f * f * (3.0 - 2.0 * f))) as u32;
    Toll { out, high, lost: rest - high }
}

pub fn clock(t: f32) -> String {
    format!("{}:{:02}.{}", t as u32 / 60, t as u32 % 60, (t * 10.0) as u32 % 10)
}

/// Words over the picture.
pub fn words(s: &str, font: &Handle<Font>, size: f32) -> impl Bundle {
    (Text::new(s), TextFont { font: font.clone().into(), font_size: FontSize::Vh(size), ..default() }, TextColor(Color::srgb(0.97, 0.95, 0.91)), TextShadow { offset: Vec2::new(0.0, 2.0), color: Color::srgba(0.0, 0.0, 0.0, 0.55) })
}

fn build(mut commands: Commands, fonts: Res<Fonts>) {
    let white = Color::srgb(0.97, 0.95, 0.91);
    let soft = Color::srgba(0.97, 0.95, 0.91, 0.75);
    let shadow = TextShadow { offset: Vec2::new(0.0, 2.0), color: Color::srgba(0.0, 0.0, 0.0, 0.55) };
    let text = |s: &str, font: &Handle<Font>, size: f32, color: Color| (Text::new(s), TextFont { font: font.clone().into(), font_size: FontSize::Vh(size), ..default() }, TextColor(color), shadow);
    let bar = |w: f32, fill: Fills, color: Color| {
        (
            Node { width: vh(w), height: vh(0.7), margin: UiRect::top(vh(0.6)), ..default() },
            BackgroundColor(Color::srgba(0.0, 0.0, 0.0, 0.45)),
            children![(fill, Node { width: percent(100), height: percent(100), ..default() }, BackgroundColor(color))],
        )
    };
    commands.spawn((
        Flying,
        Node { position_type: PositionType::Absolute, width: percent(100), top: vh(3), flex_direction: FlexDirection::Column, align_items: AlignItems::Center, ..default() },
        children![(Says::Clock, text("0:00.0", &fonts.bold, 9.0, white)), (Says::People, text("", &fonts.plain, 2.7, soft))],
    ));
    commands.spawn((
        Flying,
        Corner::Left,
        Node { position_type: PositionType::Absolute, left: vh(5), bottom: vh(5), flex_direction: FlexDirection::Column, ..default() },
        children![(Says::Dam, text("", &fonts.plain, 2.5, soft)), bar(36.0, Fills::Dam, Color::srgb(0.90, 0.87, 0.80))],
    ));
    commands.spawn((
        Flying,
        Corner::Right,
        Node { position_type: PositionType::Absolute, right: vh(5), bottom: vh(5), flex_direction: FlexDirection::Column, align_items: AlignItems::End, ..default() },
        children![text("Grout", &fonts.plain, 2.5, soft), bar(36.0, Fills::Tank, Color::srgb(0.96, 0.52, 0.14))],
    ));
    commands.spawn((
        Flying,
        Node { position_type: PositionType::Absolute, width: percent(100), height: percent(100), align_items: AlignItems::Center, justify_content: JustifyContent::Center, ..default() },
        children![(
            Sight,
            Node { width: vh(2.4), height: vh(2.4), border: UiRect::all(vh(0.22)), border_radius: BorderRadius::MAX, ..default() },
            BorderColor::all(Color::srgba(1.0, 1.0, 1.0, 0.35)),
        )],
    ));
    commands.spawn((
        Flying,
        Node { position_type: PositionType::Absolute, width: percent(100), bottom: percent(12), justify_content: JustifyContent::Center, ..default() },
        children![(Says::End, text("", &fonts.bold, 5.0, white), TextLayout::justify(Justify::Center))],
    ));
}

fn tell(wall: Res<Wall>, pilot: Res<Pilot>, mut says: Query<(&Says, &mut Text)>, mut fills: Query<(&Fills, &mut Node)>, mut sight: Query<&mut BorderColor, With<Sight>>, mut corners: Query<&mut Node, (With<Corner>, Without<Fills>)>) {
    // once it's gone there's nothing left to hold, or to aim at
    let shown = if wall.over() { Display::None } else { Display::Flex };
    for mut n in &mut corners {
        if n.display != shown {
            n.display = shown;
        }
    }
    for (s, mut t) in &mut says {
        let new = match s {
            Says::Clock => clock(wall.time),
            Says::People => format!("{} of {} people out of Mercy", out(wall.time), PEOPLE as u32),
            Says::Dam => format!("Dam strength {}%", wall.strength.ceil() as u32),
            Says::End if wall.over() => {
                format!("The dam gave way\nYou held it for {}", clock(wall.time))
            }
            Says::End => String::new(),
        };
        if t.0 != new {
            t.0 = new;
        }
    }
    for (f, mut n) in &mut fills {
        let v = match f {
            Fills::Dam => wall.strength,
            Fills::Tank => pilot.tank * 100.0,
        };
        n.width = percent(v);
    }
    for mut b in &mut sight {
        // brighter when the lance can reach what's under it
        *b = BorderColor::all(Color::srgba(1.0, 1.0, 1.0, if wall.over() { 0.0 } else if pilot.aim.is_some() { 0.9 } else { 0.3 }));
    }
}
