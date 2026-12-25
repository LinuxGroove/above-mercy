//! Flying by touch: a stick under the left thumb, a drag on the right to look,
//! and buttons for the grout, up and down. They show on a phone or tablet from
//! the start, and anywhere else once a screen is touched. Everything the
//! fingers ask for goes into `Touch`, which `pilot::read` adds to the pad's and
//! the keyboard's.

use bevy::input::InputSystems;
use bevy::prelude::*;
use bevy::window::PrimaryWindow;
use std::collections::HashMap;

/// How far a thumb moves the stick all the way, and how far a drag turns the view.
const REACH: f32 = 0.13;
const TURN: f32 = 0.0042;

/// The buttons: how far from the right edge and from the top their middle is,
/// and their radius, all in hundredths of the screen's height.
const BUTTONS: [(Pad, f32, f32, f32, &str); 3] = [(Pad::Grout, 28.0, 68.0, 11.0, "Grout"), (Pad::Up, 10.0, 30.0, 6.5, "Up"), (Pad::Down, 10.0, 47.0, 6.5, "Down")];

#[derive(Clone, Copy, PartialEq, Eq, Component)]
enum Pad {
    Grout,
    Up,
    Down,
}

/// What the fingers are asking for.
#[derive(Resource, Default, Clone, Copy)]
pub struct Touch {
    /// Across and ahead, each -1 to 1.
    pub go: Vec2,
    /// How far to turn this frame, round and up, in radians.
    pub turn: Vec2,
    pub up: bool,
    pub down: bool,
    pub fire: bool,
    /// Where the stick's thumb came down, while it's on the screen.
    stick: Option<Vec2>,
    /// Controls show (set by the first touch, or from the start on Android).
    shown: bool,
}

enum Job {
    /// Moves; the stick's middle is where this finger came down.
    Stick(Vec2),
    Look,
    Button(Pad),
}

impl Touch {
    pub fn show(&mut self) {
        self.shown = true;
    }
}

#[derive(Component)]
struct Base;
#[derive(Component)]
struct Knob;
#[derive(Component)]
struct Group;

pub fn plugin(app: &mut App) {
    app.insert_resource(Touch { shown: cfg!(target_os = "android"), ..default() })
        .add_systems(Startup, build)
        .add_systems(PreUpdate, input.after(InputSystems))
        .add_systems(Update, show);
}

fn build(mut commands: Commands, mut fonts: ResMut<Assets<Font>>) {
    let font = fonts.add(Font::from_bytes(include_bytes!("../assets/fonts/Barlow-SemiBold.ttf").to_vec()));
    let ring = Color::srgba(1.0, 1.0, 1.0, 0.45);
    let fill = Color::srgba(0.0, 0.0, 0.0, 0.25);
    let circle = |r: f32| Node { width: vh(r * 2.0), height: vh(r * 2.0), position_type: PositionType::Absolute, border: UiRect::all(vh(0.35)), border_radius: BorderRadius::MAX, align_items: AlignItems::Center, justify_content: JustifyContent::Center, ..default() };
    commands.spawn((Group, Node { position_type: PositionType::Absolute, width: percent(100), height: percent(100), ..default() }, Visibility::Hidden, Pickable::IGNORE)).with_children(|g| {
        for (pad, from_right, top, r, label) in BUTTONS {
            let tint = if pad == Pad::Grout { Color::srgba(0.96, 0.52, 0.14, 0.22) } else { fill };
            g.spawn((pad, Node { right: vh(from_right - r), top: vh(top - r), ..circle(r) }, BackgroundColor(tint), BorderColor::all(ring), Pickable::IGNORE)).with_child((
                Text::new(label),
                TextFont { font: font.clone().into(), font_size: FontSize::Vh(2.6), ..default() },
                TextColor(Color::srgba(0.97, 0.95, 0.91, 0.85)),
            ));
        }
        g.spawn((Base, Node { display: Display::None, ..circle(REACH * 100.0) }, BackgroundColor(fill), BorderColor::all(ring), Pickable::IGNORE));
        g.spawn((Knob, Node { display: Display::None, ..circle(4.5) }, BackgroundColor(Color::srgba(1.0, 1.0, 1.0, 0.35)), BorderColor::all(ring), Pickable::IGNORE));
    });
}

fn input(touches: Res<Touches>, windows: Query<&Window, With<PrimaryWindow>>, mut touch: ResMut<Touch>, mut jobs: Local<HashMap<u64, Job>>) {
    let Ok(window) = windows.single() else { return };
    let (w, h) = (window.width(), window.height());
    if touches.iter().next().is_some() {
        touch.shown = true;
    }
    let reach = REACH * h;
    let mut now = Touch { shown: touch.shown, ..default() };
    jobs.retain(|id, _| touches.get_pressed(*id).is_some());
    for t in touches.iter_just_pressed() {
        let p = t.position();
        let button = BUTTONS.iter().find(|(_, from_right, top, r, _)| p.distance(Vec2::new(w - from_right * h / 100.0, top * h / 100.0)) <= r * h / 100.0 * 1.25);
        let job = if let Some((pad, ..)) = button {
            Job::Button(*pad)
        } else if p.x < w * 0.45 && !jobs.values().any(|j| matches!(j, Job::Stick(_))) {
            Job::Stick(p)
        } else {
            Job::Look
        };
        jobs.insert(t.id(), job);
    }
    for t in touches.iter() {
        match jobs.get(&t.id()) {
            Some(Job::Stick(from)) => {
                let d = (t.position() - *from) / reach;
                let d = d.clamp_length_max(1.0);
                // up the screen is ahead
                now.go = Vec2::new(d.x, -d.y);
                now.stick = Some(*from);
            }
            Some(Job::Look) => now.turn += Vec2::new(-t.delta().x, -t.delta().y) * TURN,
            Some(Job::Button(Pad::Grout)) => now.fire = true,
            Some(Job::Button(Pad::Up)) => now.up = true,
            Some(Job::Button(Pad::Down)) => now.down = true,
            None => {}
        }
    }
    *touch = now;
}

fn show(
    touch: Res<Touch>,
    windows: Query<&Window, With<PrimaryWindow>>,
    mut group: Query<&mut Visibility, With<Group>>,
    mut pads: Query<(&Pad, &mut BorderColor)>,
    mut base: Query<&mut Node, (With<Base>, Without<Knob>)>,
    mut knob: Query<&mut Node, (With<Knob>, Without<Base>)>,
) {
    for mut v in &mut group {
        *v = if touch.shown { Visibility::Inherited } else { Visibility::Hidden };
    }
    for (pad, mut b) in &mut pads {
        let held = match pad {
            Pad::Grout => touch.fire,
            Pad::Up => touch.up,
            Pad::Down => touch.down,
        };
        *b = BorderColor::all(Color::srgba(1.0, 1.0, 1.0, if held { 0.95 } else { 0.45 }));
    }
    // the stick shows where it came down, while a thumb is on it
    let Ok(window) = windows.single() else { return };
    let (Ok(mut base), Ok(mut knob)) = (base.single_mut(), knob.single_mut()) else { return };
    let h = window.height();
    match touch.stick {
        Some(from) => {
            let (r, k) = (REACH * h, 0.045 * h);
            let pos = from + Vec2::new(touch.go.x, -touch.go.y) * r;
            base.display = Display::Flex;
            base.left = px(from.x - r);
            base.top = px(from.y - r);
            knob.display = Display::Flex;
            knob.left = px(pos.x - k);
            knob.top = px(pos.y - k);
        }
        None => {
            base.display = Display::None;
            knob.display = Display::None;
        }
    }
}
