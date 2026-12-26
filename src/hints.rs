//! How to fly, at the bottom of the screen for whatever's in the player's
//! hands: each hint goes once they've done it. The whole list is on the pause
//! page. With fingers (`touch`) the buttons say what they are themselves.

use bevy::input::gamepad::GamepadEvent;
use bevy::input::mouse::AccumulatedMouseMotion;
use bevy::prelude::*;

use crate::cracks::Wall;
use crate::hud::Fonts;
use crate::pause::{ByTouch, Paused};
use crate::pilot::Sticks;
use crate::story::Flying;

/// What the player last used.
#[derive(Resource, Default, Clone, Copy, PartialEq, Eq)]
pub enum Hands {
    #[default]
    Keys,
    Pad,
}

/// What each does, on the keyboard and mouse, and on a pad.
const HOW: [(&str, &[&str], &[&str]); 5] = [
    ("Fly", &["W", "A", "S", "D"], &["Left stick"]),
    ("Look", &["Mouse"], &["Right stick"]),
    ("Rise", &["Space"], &["A", "LT"]),
    ("Sink", &["Ctrl", "Shift"], &["B", "LB"]),
    ("Spray grout", &["Left click"], &["RT"]),
];
/// How long a player does something before they know how, in seconds.
const KNOWN: f32 = 1.2;

#[derive(Resource, Default)]
struct Learned([f32; 5]);

/// What's shown for one kind of hands.
#[derive(Component)]
struct For(Hands);
/// One hint, and how much it shows.
#[derive(Component)]
struct Hint(usize, f32);
/// Something drawn in a hint, and its colors when it shows fully.
#[derive(Component)]
struct Ink(f32);

pub fn plugin(app: &mut App) {
    app.init_resource::<Hands>().init_resource::<Learned>().add_systems(Startup, build).add_systems(Update, (hands, learn, show).chain());
}

const WHITE: Color = Color::srgb(0.97, 0.95, 0.91);

fn text(s: &str, font: &Handle<Font>, size: f32) -> impl Bundle {
    (Text::new(s), TextFont { font: font.clone().into(), font_size: FontSize::Vh(size), ..default() }, TextColor(WHITE), TextShadow { offset: Vec2::new(0.0, 1.5), color: Color::srgba(0.0, 0.0, 0.0, 0.6) }, Ink(1.0))
}

/// Keys and buttons as little caps in a row.
pub fn caps(to: &mut ChildSpawnerCommands, names: &[&str], fonts: &Fonts) {
    to.spawn(Node { column_gap: vh(0.6), ..default() }).with_children(|row| {
        for n in names {
            row.spawn((
                Node { min_width: vh(3.9), padding: UiRect::axes(vh(1.0), vh(0.35)), border: UiRect::all(vh(0.18)), border_radius: BorderRadius::all(vh(0.7)), justify_content: JustifyContent::Center, ..default() },
                BorderColor::all(WHITE.with_alpha(0.6)),
                BackgroundColor(Color::srgba(0.02, 0.03, 0.04, 0.55)),
                Ink(0.6),
            ))
            .with_child(text(n, &fonts.bold, 2.3));
        }
    });
}

fn build(mut commands: Commands, fonts: Res<Fonts>, touch: Option<Res<ByTouch>>) {
    if touch.is_some() {
        return;
    }
    for hands in [Hands::Keys, Hands::Pad] {
        let row = Node { position_type: PositionType::Absolute, width: percent(100), bottom: vh(14), justify_content: JustifyContent::Center, column_gap: vh(4.4), ..default() };
        commands.spawn((For(hands), Flying, row)).with_children(|row| {
            for (k, (what, keys, pad)) in HOW.iter().enumerate() {
                row.spawn((Hint(k, 1.0), Node { flex_direction: FlexDirection::Column, align_items: AlignItems::Center, row_gap: vh(0.5), ..default() })).with_children(|h| {
                    caps(h, if hands == Hands::Keys { keys } else { pad }, &fonts);
                    h.spawn(text(what, &fonts.plain, 2.5));
                });
            }
        });
    }
}

/// A key's cap, or a pad's button's, for whichever is in the player's hands.
pub fn either(to: &mut ChildSpawnerCommands, key: &str, pad: &str, fonts: &Fonts) {
    for (hands, cap) in [(Hands::Keys, key), (Hands::Pad, pad)] {
        to.spawn((For(hands), Node::default())).with_children(|r| caps(r, &[cap], fonts));
    }
}

/// The whole list, for the pause page.
pub fn list(page: &mut ChildSpawnerCommands, fonts: &Fonts) {
    for hands in [Hands::Keys, Hands::Pad] {
        page.spawn((For(hands), Node { flex_direction: FlexDirection::Column, row_gap: vh(1.1), ..default() })).with_children(|l| {
            for (what, keys, pad) in &HOW {
                l.spawn(Node { align_items: AlignItems::Center, ..default() }).with_children(|r| {
                    r.spawn(Node { width: vh(24), ..default() }).with_child(text(what, &fonts.plain, 3.0));
                    caps(r, if hands == Hands::Keys { keys } else { pad }, fonts);
                });
            }
        });
    }
}

fn hands(keys: Res<ButtonInput<KeyCode>>, mouse: Res<ButtonInput<MouseButton>>, moved: Res<AccumulatedMouseMotion>, mut pads: MessageReader<GamepadEvent>, mut hands: ResMut<Hands>, mut rows: Query<(&For, &mut Node)>) {
    let pad = pads.read().any(|e| match e {
        GamepadEvent::Button(b) => b.value > 0.3,
        GamepadEvent::Axis(a) => a.value.abs() > 0.3,
        // one plugged in from the start is there to be played with
        GamepadEvent::Connection(c) => c.connected(),
    });
    if pad {
        hands.set_if_neq(Hands::Pad);
    } else if keys.get_just_pressed().len() > 0 || mouse.get_just_pressed().len() > 0 || moved.delta.length() > 6.0 {
        hands.set_if_neq(Hands::Keys);
    }
    if hands.is_changed() {
        for (f, mut n) in &mut rows {
            n.display = if f.0 == *hands { Display::Flex } else { Display::None };
        }
    }
}

fn learn(time: Res<Time>, sticks: Res<Sticks>, mut known: ResMut<Learned>) {
    let dt = time.delta_secs();
    let go = sticks.go;
    let doing = [go.x.abs().max(go.z.abs()) > 0.3, sticks.turn.length() > 0.12 * dt, go.y > 0.3, go.y < -0.3, sticks.fire];
    for (k, on) in known.0.iter_mut().zip(doing) {
        *k += on as u32 as f32 * dt;
    }
}

/// Fades each hint out once it's known.
fn show(time: Res<Time>, known: Res<Learned>, paused: Res<Paused>, wall: Res<Wall>, mut hints: Query<(Entity, &mut Hint, &mut Visibility)>, kids: Query<&Children>, mut inks: Query<(&Ink, Option<&mut TextColor>, Option<&mut TextShadow>, Option<&mut BorderColor>, Option<&mut BackgroundColor>)>) {
    for (e, mut h, mut v) in &mut hints {
        let gone = known.0[h.0] > KNOWN || wall.over();
        let was = h.1;
        h.1 = if gone { (h.1 - time.delta_secs() / 0.7).max(0.0) } else { 1.0 };
        v.set_if_neq(if paused.0 || h.1 == 0.0 { Visibility::Hidden } else { Visibility::Inherited });
        if h.1 == was {
            continue;
        }
        for k in kids.iter_descendants(e) {
            let Ok((ink, text, shadow, border, back)) = inks.get_mut(k) else { continue };
            if let Some(mut t) = text {
                t.0.set_alpha(ink.0 * h.1);
            } else if let Some(mut b) = back {
                b.0.set_alpha(0.55 * h.1);
            }
            if let Some(mut s) = shadow {
                s.color.set_alpha(0.6 * h.1);
            }
            if let Some(mut b) = border {
                *b = BorderColor::all(WHITE.with_alpha(ink.0 * h.1));
            }
        }
    }
}
