//! Playing by touch, as in Potluck: two sticks, flying under the left thumb
//! and looking under the right, with glass buttons in a ring round them. On
//! for phones and tablets, and anywhere with `--touch`, where a mouse stands
//! in for one finger.
//!
//! What the fingers come to goes into `Sticks`, as the keyboard's, the
//! mouse's and the pad's do, so nothing past there knows about touch.

use std::collections::BTreeMap;

use bevy::input::touch::{TouchInput, TouchPhase};
use bevy::prelude::*;
use bevy::window::{AppLifecycle, PrimaryWindow};

use crate::hud::{Corner, Fonts};
use crate::pause::{ByTouch, Paused};
use crate::pilot::{self, Sticks};
use crate::story::Story;

mod glass;

/// How tall the screen counts as, whatever its pixels.
const LINES: f32 = 720.0;
/// How far a thumb goes from a stick's middle to push it all the way, and how
/// far the knob is drawn from there, which keeps it inside its ring.
const STICK: f32 = 64.0;
const KNOB: f32 = 46.0;
/// A stick's ring, and how near its middle a finger is on it.
const RING: f32 = 77.0;
const ON_STICK: f32 = 84.0;
/// The buttons round a stick: from this far from its middle to this far, a
/// little further while pressed, and further again for a finger.
const PIECE: [f32; 2] = [86.0, 176.0];
const SWELL: f32 = 8.0;
const REACH: f32 = 26.0;
/// Pushed this far, a thumb on a stick has slid onto the button there.
const SLID: f32 = 116.0;
/// How far from its screen edge and the bottom each stick's middle is.
const REST: Vec2 = Vec2::new(196.0, 168.0);
/// Radians turned for each line dragged.
const TURN: f32 = 0.0042;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Button {
    Grout,
    Rise,
    Sink,
    Menu,
}

/// Where a button is.
#[derive(Clone, Copy, Debug)]
enum Spot {
    /// Round a stick's middle, between two angles (0 to the right, 90 up).
    Piece(Vec2, [f32; 2]),
    Round(Vec2, f32),
}

impl Spot {
    /// How far outside it a finger is (less than 0 inside).
    fn off(&self, p: Vec2) -> f32 {
        match *self {
            Spot::Piece(c, [a, b]) => glass::piece_at(p - c, [PIECE[0], PIECE[1] + REACH], [a - 3.0, b + 3.0]),
            Spot::Round(c, r) => c.distance(p) - r - 8.0,
        }
    }

    /// The middle of what's drawn.
    fn mid(&self) -> Vec2 {
        match *self {
            Spot::Piece(c, [a, b]) => {
                let m = ((a + b) / 2.0).to_radians();
                c + Vec2::new(m.cos(), -m.sin()) * (PIECE[0] + PIECE[1]) / 2.0
            }
            Spot::Round(c, _) => c,
        }
    }
}

impl Button {
    const PIECES: [Button; 3] = [Button::Grout, Button::Rise, Button::Sink];
    const ALL: [Button; 4] = [Button::Grout, Button::Rise, Button::Sink, Button::Menu];

    /// Rising is under the other thumb from the grout, and pushing the stick
    /// out onto it climbs, so a crack can be followed up the wall.
    fn spot(self, win: Vec2) -> Spot {
        let [left, right] = rests(win);
        match self {
            Button::Grout => Spot::Piece(right, [62.0, 120.0]),
            Button::Rise => Spot::Piece(left, [58.0, 122.0]),
            Button::Sink => Spot::Piece(left, [127.0, 185.0]),
            Button::Menu => Spot::Round(Vec2::new(50.0, 46.0), 28.0),
        }
    }

    /// The button under a finger, with a little room round each.
    fn at(win: Vec2, p: Vec2) -> Option<Button> {
        let off = |b: &Button| b.spot(win).off(p);
        Button::ALL.into_iter().filter(|b| off(b) <= 0.0).min_by(|a, b| off(a).total_cmp(&off(b)))
    }

    fn word(self) -> (&'static str, &'static str) {
        match self {
            Button::Grout => ("grout", "Grout"),
            Button::Rise => ("rise", "Rise"),
            Button::Sink => ("sink", "Sink"),
            Button::Menu => ("menu", ""),
        }
    }
}

/// Where the sticks rest: Fly, then Look.
fn rests(win: Vec2) -> [Vec2; 2] {
    let y = win.y - REST.y - ((1400.0 - win.x) * 0.15).clamp(0.0, 60.0);
    [Vec2::new(REST.x, y), Vec2::new(win.x - REST.x, y)]
}

/// What a finger is doing, from where it came down until it lifts.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Job {
    /// Flying the pilot, from the stick's middle: where it rests, or where
    /// the thumb came down if that was elsewhere on the left.
    Stick(Vec2),
    /// On the Look stick: the view turns for as long as it's pushed.
    Turn(Vec2),
    /// Dragging the view round, on the right clear of the stick.
    Look,
    /// On a button; a drag from Grout turns the view too, to aim with it.
    Press(Button),
}

#[derive(Resource, Default)]
struct Fingers {
    down: BTreeMap<u64, (Job, Vec2)>,
    /// Buttons pressed since `controls` last looked.
    pressed: Vec<Button>,
    /// How far the view was dragged.
    turned: Vec2,
}

/// How far a stick is pushed from its middle to a thumb, y up.
fn pushed((from, at): (Vec2, Vec2)) -> Vec2 {
    let d = (at - from) / STICK;
    let d = Vec2::new(d.x, -d.y).clamp_length_max(1.0);
    if d.length() < 0.12 { Vec2::ZERO } else { d }
}

impl Fingers {
    fn holds(&self, b: Button) -> bool {
        self.down.values().any(|(j, _)| *j == Job::Press(b))
    }

    fn stick_at(&self) -> Option<(Vec2, Vec2)> {
        self.down.values().find_map(|(j, at)| if let Job::Stick(from) = j { Some((*from, *at)) } else { None })
    }

    fn turn_at(&self) -> Option<(Vec2, Vec2)> {
        self.down.values().find_map(|(j, at)| if let Job::Turn(from) = j { Some((*from, *at)) } else { None })
    }

    /// Whether the Fly stick is pushed out onto Rise, which climbs without
    /// lifting the thumb.
    fn pushed_to_rise(&self) -> bool {
        let Spot::Piece(_, angles) = Button::Rise.spot(Vec2::ZERO) else { return false };
        self.stick_at().is_some_and(|(from, at)| from.distance(at) > SLID && glass::piece_at(at - from, [PIECE[0], 1000.0], angles) <= 0.0)
    }

    fn press(&mut self, id: u64, b: Button, p: Vec2) {
        self.pressed.push(b);
        self.down.insert(id, (Job::Press(b), p));
    }

    /// One finger's news, at `p` on a screen `win` big.
    fn hear(&mut self, phase: TouchPhase, id: u64, p: Vec2, win: Vec2) {
        match phase {
            TouchPhase::Started => {
                let [left, right] = rests(win);
                if let Some(b) = Button::at(win, p) {
                    self.press(id, b, p);
                    return;
                }
                let job = if p.x < win.x * 0.42 && self.stick_at().is_none() {
                    Job::Stick(if left.distance(p) <= ON_STICK { left } else { p })
                } else if right.distance(p) <= ON_STICK && self.turn_at().is_none() {
                    Job::Turn(right)
                } else {
                    Job::Look
                };
                self.down.insert(id, (job, p));
            }
            TouchPhase::Moved => {
                let Some((job, at)) = self.down.get_mut(&id) else { return };
                let was = std::mem::replace(at, p);
                match *job {
                    // a thumb pushed out from the Look stick onto Grout
                    // presses it, and aims with it from there
                    Job::Turn(from) if from.distance(p) > SLID && Button::at(win, p) == Some(Button::Grout) => self.press(id, Button::Grout, p),
                    Job::Look | Job::Press(Button::Grout) => self.turned += p - was,
                    _ => {}
                }
            }
            TouchPhase::Ended | TouchPhase::Canceled => {
                self.down.remove(&id);
            }
        }
    }
}

fn fingers(mut f: ResMut<Fingers>, mut news: MessageReader<TouchInput>, windows: Query<&Window, With<PrimaryWindow>>, scale: Res<Scale>) {
    let Ok(win) = windows.single().map(|w| w.size()) else { return };
    for t in news.read() {
        f.hear(t.phase, t.id, t.position * scale.0, win);
    }
}

/// How many of the picture's lines a finger's are: Android draws the game's
/// picture smaller than the screen fingers are on (MainActivity).
#[derive(Resource)]
pub struct Scale(pub f32);

/// A mouse as one finger, to try all this at a desk (`--touch`).
fn mouse_finger(buttons: Res<ButtonInput<MouseButton>>, windows: Query<(Entity, &Window), With<PrimaryWindow>>, mut news: MessageWriter<TouchInput>, mut last: Local<Option<Vec2>>) {
    let Ok((window, w)) = windows.single() else { return };
    let send = |phase, position| TouchInput { phase, position, window, force: None, id: 99 };
    match (*last, w.cursor_position(), buttons.pressed(MouseButton::Left)) {
        (None, Some(p), true) => {
            news.write(send(TouchPhase::Started, p));
            *last = Some(p);
        }
        (Some(was), Some(p), true) if was != p => {
            news.write(send(TouchPhase::Moved, p));
            *last = Some(p);
        }
        (Some(p), _, false) => {
            news.write(send(TouchPhase::Ended, p));
            *last = None;
        }
        _ => {}
    }
}

/// What the fingers come to, on top of the pad's. A mouse that stands in for
/// a finger isn't a mouse as well.
fn controls(mut f: ResMut<Fingers>, mut sticks: ResMut<Sticks>, mut paused: ResMut<Paused>, time: Res<Time>, keys: Res<ButtonInput<KeyCode>>) {
    let pressed = std::mem::take(&mut f.pressed);
    let turned = std::mem::take(&mut f.turned);
    // Android's own Back pauses too
    if pressed.contains(&Button::Menu) || keys.just_pressed(KeyCode::BrowserBack) {
        paused.0 = !paused.0;
    }
    if !cfg!(target_os = "android") {
        (sticks.turn, sticks.fire) = (Vec2::ZERO, false);
    }
    if paused.0 {
        return;
    }
    // a tap can begin and end between two frames, so a press counts as held
    let held = |b| f.holds(b) || pressed.contains(&b);
    let fly = f.stick_at().map_or(Vec2::ZERO, pushed);
    let up = (held(Button::Rise) || f.pushed_to_rise()) as i32 - held(Button::Sink) as i32;
    sticks.go += Vec3::new(fly.x, up as f32, fly.y);
    // gentle near the middle, to aim
    let push = f.turn_at().map_or(Vec2::ZERO, pushed);
    let push = push * push.length();
    sticks.turn += Vec2::new(-push.x * 2.3, push.y * 1.6) * time.delta_secs().min(0.05) - turned * TURN;
    sticks.fire |= held(Button::Grout);
}

/// Everything drawn for touch.
#[derive(Component)]
struct Pad;
#[derive(Component)]
struct Piece(Button);
#[derive(Component)]
struct StickPart {
    look: bool,
    knob: bool,
}
#[derive(Component)]
struct Dot;

/// Each piece as it is, and pressed.
#[derive(Resource)]
struct Pictures(Vec<[Handle<Image>; 2]>);

fn square(at: Vec2, r: f32) -> Node {
    Node { position_type: PositionType::Absolute, left: px(at.x - r), top: px(at.y - r), width: px(r * 2.0), height: px(r * 2.0), justify_content: JustifyContent::Center, align_items: AlignItems::Center, ..default() }
}

fn round(at: Vec2, r: f32) -> Node {
    Node { border: UiRect::all(px(2.4)), border_radius: BorderRadius::all(px(r)), ..square(at, r) }
}

fn spawn(mut commands: Commands, fonts: Res<Fonts>, mut images: ResMut<Assets<Image>>) {
    let mark = |images: &mut Assets<Image>, name: &str| {
        let lines = glass::MARKS.iter().find(|m| m.0 == name).expect("a mark").1;
        images.add(glass::mark(lines))
    };
    let pictures = Button::PIECES
        .iter()
        .map(|b| {
            let spot = b.spot(Vec2::ZERO);
            let Spot::Piece(c, angles) = spot else { unreachable!("pieces go round a stick") };
            [false, true].map(|lit| images.add(glass::piece([PIECE[0], PIECE[1] + if lit { SWELL } else { 0.0 }], angles, spot.mid() - c, lit)))
        })
        .collect();
    let rim = |edge: f32| Outline::new(px(1.3), px(0), glass::EDGE.with_alpha(edge * 0.5));
    let shadow = TextShadow { offset: Vec2::new(0.0, 1.5), color: Color::srgba(0.0, 0.0, 0.0, 0.6) };
    let marks = Button::ALL.map(|b| mark(&mut images, b.word().0));
    commands.spawn((Pad, Node { width: percent(100), height: percent(100), position_type: PositionType::Absolute, ..default() })).with_children(|p| {
        for (b, m) in Button::PIECES.into_iter().zip(&marks) {
            p.spawn((Piece(b), ImageNode::default(), square(Vec2::ZERO, 1.0))).with_children(|t| {
                t.spawn((ImageNode::new(m.clone()), Node { width: px(50.0 * glass::ROOM), height: px(50.0 * glass::ROOM), margin: UiRect::bottom(px(24)), ..default() }));
                t.spawn(Node { position_type: PositionType::Absolute, top: px(glass::PIECE / 2.0 + 18.0), width: percent(100), justify_content: JustifyContent::Center, ..default() }).with_child((
                    Text::new(b.word().1),
                    TextFont { font: fonts.bold.clone().into(), font_size: FontSize::Px(20.0), ..default() },
                    TextColor(glass::INK),
                    shadow,
                ));
            });
        }
        for look in [false, true] {
            for knob in [false, true] {
                p.spawn((StickPart { look, knob }, round(Vec2::ZERO, 1.0), BorderColor::default(), BackgroundColor(Color::NONE), rim(glass::LINE)));
            }
        }
        p.spawn((Dot, round(Vec2::ZERO, 1.0), BorderColor::default(), BackgroundColor(Color::NONE), rim(glass::LINE))).with_child((ImageNode::new(marks[3].clone()), Node { width: px(29.0 * glass::ROOM), ..default() }));
    });
    commands.insert_resource(Pictures(pictures));
}

/// The bars go up beside the clock, out from under the thumbs.
fn make_room(mut corners: Query<(&Corner, &mut Node)>) {
    for (c, mut n) in &mut corners {
        n.bottom = auto();
        n.top = px(26);
        match c {
            Corner::Left => n.left = px(104),
            Corner::Right => n.right = px(40),
        }
    }
}

/// Lays the controls out for the screen, and shows what's held.
#[allow(clippy::type_complexity)]
fn draw(
    f: Res<Fingers>,
    paused: Res<Paused>,
    story: Option<Res<Story>>,
    pictures: Res<Pictures>,
    windows: Query<&Window, With<PrimaryWindow>>,
    mut pieces: Query<(&Piece, &mut Node, &mut ImageNode)>,
    mut glasses: Query<(Option<&StickPart>, &mut Node, &mut BorderColor, &mut BackgroundColor), (Or<(With<StickPart>, With<Dot>)>, Without<Piece>)>,
) {
    let Ok(win) = windows.single().map(|w| w.size()) else { return };
    let away = story.is_some_and(|s| !s.scene.flies());
    let show = |n: Node| if paused.0 || away { Node { display: Display::None, ..n } } else { n };
    for (p, mut node, mut img) in &mut pieces {
        node.set_if_neq(show(square(p.0.spot(win).mid(), glass::PIECE / 2.0)));
        let which = Button::PIECES.iter().position(|b| *b == p.0).unwrap_or(0);
        let lit = f.holds(p.0) || p.0 == Button::Rise && f.pushed_to_rise();
        let want = &pictures.0[which][lit as usize];
        if img.image != *want {
            img.image = want.clone();
        }
    }
    for (stick, mut node, mut line, mut fill) in &mut glasses {
        let (shape, edge, color, tint) = if let Some(part) = stick {
            let rest = rests(win)[part.look as usize];
            let held = if part.look { f.turn_at() } else { f.stick_at() };
            let (from, at) = held.unwrap_or((rest, rest));
            if part.knob {
                let color = if held.is_some() { glass::MINT } else { Color::WHITE };
                (show(round(from + ((at - from) / STICK).clamp_length_max(1.0) * KNOB, 33.0)), 1.0, color, color.with_alpha(glass::KNOB))
            } else {
                (show(round(from, RING)), glass::LINE * 0.62, Color::WHITE, glass::DARK.with_alpha(glass::TINT * 0.8))
            }
        } else {
            let Spot::Round(c, r) = Button::Menu.spot(win) else { continue };
            let on = f.holds(Button::Menu) || paused.0;
            let color = if on { glass::MINT } else { Color::WHITE };
            (round(c, r), glass::LINE, color, if on { color.with_alpha(0.34) } else { glass::DARK.with_alpha(glass::TINT) })
        };
        node.set_if_neq(shape);
        line.set_if_neq(BorderColor::all(color.with_alpha(edge)));
        fill.set_if_neq(BackgroundColor(tint));
    }
}

/// Counts the screen as `LINES` tall.
fn fit(mut windows: Query<&mut Window, With<PrimaryWindow>>) {
    let Ok(mut w) = windows.single_mut() else { return };
    let tall = w.physical_height().min(w.physical_width()) as f32;
    if tall > 0.0 && w.resolution.scale_factor_override() != Some(tall / LINES) {
        w.resolution.set_scale_factor_override(Some(tall / LINES));
    }
}

/// Tells the app round the game that there's something to see, so it takes
/// its loading screen away (android/'s Loading), and writes down how fast it
/// goes for the first two minutes: a phone has no other way to say.
fn first_pictures(time: Res<Time<Real>>, mut frames: Local<(u32, u32, f32)>, mut life: MessageReader<AppLifecycle>, mut back: Local<u32>) {
    // a few words when it's drawing again after being away
    if life.read().any(|l| matches!(l, AppLifecycle::WillResume | AppLifecycle::Running)) {
        *back = 1;
    } else if *back > 0 {
        *back += 1;
        info!("Back for {} pictures, the last in {:.1} s", *back - 1, time.delta_secs());
        if *back == 4 {
            info!("Drawing again");
            *back = 0;
        }
    }
    let (all, since, at) = &mut *frames;
    *all += 1;
    *since += 1;
    // the first few may still be waiting for their shaders
    if *all == 10 {
        if let Some(home) = std::env::var_os("ABOVE_MERCY_HOME") {
            let _ = std::fs::write(std::path::Path::new(&home).join("drawn"), "");
        }
        info!("Drawing after {:.1} s", time.elapsed_secs());
    }
    let now = time.elapsed_secs();
    if now - *at >= 10.0 && now < 130.0 {
        info!("{:.1} frames a second", *since as f32 / (now - *at));
        *at = now;
        *since = 0;
    }
}

pub fn add(app: &mut App) {
    let scale = std::env::var("ABOVE_MERCY_TOUCH_SCALE").ok().and_then(|s| s.parse().ok()).unwrap_or(1.0);
    app.init_resource::<Fingers>()
        .insert_resource(ByTouch)
        .insert_resource(Scale(scale))
        .add_systems(Startup, spawn)
        .add_systems(PostStartup, make_room)
        .add_systems(First, fit)
        .add_systems(Update, ((fingers, controls).chain().after(pilot::read).before(pilot::fly), draw));
    if cfg!(target_os = "android") {
        app.add_systems(Last, first_pictures);
    } else {
        app.add_systems(PreUpdate, mouse_finger);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WIN: Vec2 = Vec2::new(1600.0, 720.0);

    #[test]
    fn buttons_are_on_the_screen_and_apart() {
        for win in [WIN, Vec2::new(1280.0, 720.0), Vec2::new(960.0, 720.0)] {
            for b in Button::ALL {
                let mid = b.spot(win).mid();
                assert!(mid.cmpgt(Vec2::ZERO).all() && mid.cmplt(win).all(), "{b:?} is off the screen");
                assert_eq!(Button::at(win, mid), Some(b));
            }
            for rest in rests(win) {
                assert_eq!(Button::at(win, rest), None, "a button is over a stick");
            }
        }
    }

    #[test]
    fn both_thumbs_at_once() {
        let mut f = Fingers::default();
        let [left, right] = rests(WIN);
        f.hear(TouchPhase::Started, 1, left, WIN);
        f.hear(TouchPhase::Moved, 1, left + Vec2::new(0.0, -STICK), WIN);
        assert_eq!(pushed(f.stick_at().unwrap()), Vec2::Y, "forward");
        assert!(!f.pushed_to_rise());
        f.hear(TouchPhase::Moved, 1, left + Vec2::new(0.0, -SLID - 10.0), WIN);
        assert!(f.pushed_to_rise(), "further out climbs as well");
        // the right thumb slides from Look onto Grout and aims with it
        f.hear(TouchPhase::Started, 2, right, WIN);
        assert!(f.turn_at().is_some());
        f.hear(TouchPhase::Moved, 2, Button::Grout.spot(WIN).mid(), WIN);
        assert!(f.holds(Button::Grout) && f.turn_at().is_none());
        f.hear(TouchPhase::Moved, 2, Button::Grout.spot(WIN).mid() + Vec2::new(30.0, 0.0), WIN);
        assert_eq!(f.turned, Vec2::new(30.0, 0.0));
        f.hear(TouchPhase::Ended, 2, right, WIN);
        assert!(!f.holds(Button::Grout) && f.stick_at().is_some());
    }

    #[test]
    fn a_thumb_anywhere_on_the_left_flies() {
        let mut f = Fingers::default();
        let p = Vec2::new(500.0, 300.0);
        f.hear(TouchPhase::Started, 1, p, WIN);
        f.hear(TouchPhase::Moved, 1, p + Vec2::new(STICK * 2.0, 0.0), WIN);
        assert_eq!(pushed(f.stick_at().unwrap()), Vec2::X);
    }
}
