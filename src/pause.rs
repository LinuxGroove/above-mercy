//! Pausing: Escape, Start, the menu button on the screen or Android's own
//! Back holds everything where it is, and so does leaving the game for
//! another app. The menu goes on, starts over or quits, by keyboard, mouse,
//! pad or finger, and F11 switches between a window and the whole screen.

use bevy::input::touch::{TouchInput, TouchPhase};
use bevy::prelude::*;
use bevy::ui::UiGlobalTransform;
use bevy::window::{AppLifecycle, CursorGrabMode, CursorOptions, PrimaryWindow, WindowFocused, WindowMode};

use crate::hints::{self, Hands};
use crate::hud::Fonts;
use crate::sound::{S, Sound, Volume};
use crate::story::Story;
use crate::touch::Scale;

#[derive(Resource, Default)]
pub struct Paused(pub bool);

/// Here when fingers fly (`touch`), so the pointer is left alone.
#[derive(Resource)]
pub struct ByTouch;

#[derive(Component)]
struct Page;

/// How loud it is, in words.
#[derive(Component)]
struct Level;

/// A line of the menu.
#[derive(Component, Clone, Copy, PartialEq, Eq, Debug)]
enum Line {
    KeepFlying,
    StartOver,
    Sound,
    Quit,
}

impl Line {
    const ALL: [Line; 4] = [Line::KeepFlying, Line::StartOver, Line::Sound, Line::Quit];

    fn next(self, by: isize) -> Line {
        Line::ALL[(self as isize + by).rem_euclid(Line::ALL.len() as isize) as usize]
    }

    /// What it says, and the key and the pad's button that do it from
    /// anywhere on the page.
    fn says(self) -> (&'static str, Option<[&'static str; 2]>) {
        match self {
            Line::KeepFlying => ("Keep flying", Some(["Esc", "Start"])),
            Line::StartOver => ("Start over", None),
            // `level` writes how loud it is
            Line::Sound => ("Sound", None),
            Line::Quit => ("Quit", Some(["Q", "View"])),
        }
    }
}

/// The line the keyboard, the pad or the mouse is on, and the one a finger or
/// the mouse's button went down on, which it has to come up on as well.
#[derive(Resource)]
struct At {
    line: Line,
    down: Option<Line>,
}

pub fn plugin(app: &mut App) {
    app.init_resource::<Paused>()
        .insert_resource(At { line: Line::KeepFlying, down: None })
        .add_systems(Startup, build)
        .add_systems(PreUpdate, press.after(bevy::input::InputSystems))
        .add_systems(Update, (hold, mark, level).chain())
        // after everything else, so what chose a line does nothing in the game
        .add_systems(Last, choose);
}

/// Who recorded what the game's sounds are made from, where the license asks
/// for a name (`assets/sound/SOURCES.md` has everyone, and which is whose).
const HEARD: &str = "Sounds made from Freesound recordings by alanmckinney, AlienXXX, artifact, astronaut_13579, audible-edge, barrigan, Benboncan, Black Snow, bulbastre, CastIronCarousel, CGEffex, Charel Sytze, cmusounddesign, Corsica_S, cs272, datasoundsample, dkaufman, dobroide, edwar64896, FreqMan, Grigore, Halleck, HerbertBoland, inchadney, InspectorJ, Jagadamba, jorickhoofd, JustinBW, Kayyy, KeyKrusher, klankbeeld, LG, MAJ061785, marsebastia, martats, mikaelfernstrom, newagesoup, OwlStorm, pkorac, primeval_polypod, qubodup, RICHERlandTV, Rocktopus, roubignolle, RSilveira_88, sandyrb, Satoration, smcameron, Tdude9000, thanvannispen, unchaz and zimbot, CC BY 3.0, cut and mixed.";

const WHITE: Color = Color::srgb(0.97, 0.95, 0.91);

fn build(mut commands: Commands, fonts: Res<Fonts>, touch: Option<Res<ByTouch>>) {
    let says = |s: &str, font: &Handle<Font>, size: f32| (Text::new(s), TextFont { font: font.clone().into(), font_size: FontSize::Vh(size), ..default() }, TextColor(WHITE));
    let mut page = commands.spawn((
        Page,
        Visibility::Hidden,
        GlobalZIndex(5),
        Node { position_type: PositionType::Absolute, width: percent(100), height: percent(100), flex_direction: FlexDirection::Column, align_items: AlignItems::Center, justify_content: JustifyContent::Center, row_gap: vh(3), ..default() },
        BackgroundColor(Color::srgba(0.0, 0.0, 0.0, 0.62)),
    ));
    page.with_children(|p| {
        // clear of the clock, which stays up there
        p.spawn((says("Paused", &fonts.bold, if touch.is_some() { 6.0 } else { 8.0 }), Node { margin: UiRect::top(vh(if touch.is_some() { 10.0 } else { 0.0 })), ..default() }));
        p.spawn(Node { align_items: AlignItems::Center, column_gap: vh(9), ..default() }).with_children(|p| {
            p.spawn(Node { flex_direction: FlexDirection::Column, row_gap: vh(1.4), ..default() }).with_children(|p| {
                // fingers need more room than a pointer
                let (tall, size) = if touch.is_some() { (11.0, 4.4) } else { (7.4, 3.6) };
                for line in Line::ALL {
                    let (what, short) = line.says();
                    p.spawn((
                        line,
                        Node { width: vh(50), height: vh(tall), padding: UiRect::axes(vh(3), vh(0)), border: UiRect::all(vh(0.2)), border_radius: BorderRadius::all(vh(1.2)), align_items: AlignItems::Center, justify_content: JustifyContent::SpaceBetween, ..default() },
                        BorderColor::all(Color::NONE),
                        BackgroundColor(Color::NONE),
                    ))
                    .with_children(|r| {
                        if line == Line::Sound {
                            r.spawn(says("-", &fonts.bold, size));
                            r.spawn((Level, says(what, &fonts.bold, size)));
                            r.spawn(says("+", &fonts.bold, size));
                            return;
                        }
                        r.spawn(says(what, &fonts.bold, size));
                        if let Some([key, pad]) = short.filter(|_| touch.is_none()) {
                            hints::either(r, key, pad, &fonts);
                        }
                    });
                }
            });
            if touch.is_none() {
                hints::list(p, &fonts);
            }
        });
        // the license asks for this wherever the cars are
        p.spawn(Node { flex_direction: FlexDirection::Column, align_items: AlignItems::Center, row_gap: vh(0.8), max_width: percent(92), ..default() }).with_children(|p| {
            p.spawn(says("Cars by Daniel Zhabotinsky, dmitry04, BaldGuyMartin, pixeluvw and source5525, changed, CC BY 4.0. Rock, concrete and tree scans from Poly Haven.", &fonts.plain, 1.8));
            p.spawn(says("People from MakeHuman, moving as captured by mocap.cs.cmu.edu (NSF EIA-0196217).", &fonts.plain, 1.8));
            p.spawn((says(HEARD, &fonts.plain, 1.5), TextLayout::justify(Justify::Center), Node { max_width: vh(144), ..default() }));
        });
    });
}

/// Leaves the game. On Android the app round it closes without looking for
/// something that went wrong when it finds this file (StartActivity).
fn quit(exit: &mut MessageWriter<AppExit>) {
    if let Some(home) = std::env::var_os("ABOVE_MERCY_HOME") {
        let _ = std::fs::write(std::path::Path::new(&home).join("left"), "");
    }
    info!("Quitting");
    exit.write(AppExit::Success);
}

#[allow(clippy::too_many_arguments)]
fn press(keys: Res<ButtonInput<KeyCode>>, pads: Query<&Gamepad>, mut life: MessageReader<AppLifecycle>, mut focus: MessageReader<WindowFocused>, mut paused: ResMut<Paused>, mut windows: Query<&mut Window, With<PrimaryWindow>>, mut exit: MessageWriter<AppExit>, mut had: Local<bool>) {
    if keys.just_pressed(KeyCode::Escape) || pads.iter().any(|p| p.just_pressed(GamepadButton::Start)) {
        paused.0 = !paused.0;
    }
    if paused.0 && (keys.just_pressed(KeyCode::KeyQ) || pads.iter().any(|p| p.just_pressed(GamepadButton::Select))) {
        quit(&mut exit);
    }
    if keys.just_pressed(KeyCode::F11) {
        for mut w in &mut windows {
            w.mode = if w.mode == WindowMode::Windowed { WindowMode::BorderlessFullscreen(MonitorSelection::Current) } else { WindowMode::Windowed };
        }
    }
    // clicking into another window lets go of the mouse, so stop there too
    // (some desktops start by saying the window hasn't been chosen yet)
    for f in focus.read() {
        paused.0 |= *had && !f.focused && !crate::PHONE;
        *had = f.focused;
    }
    for l in life.read() {
        info!("{l:?}");
        paused.0 |= matches!(l, AppLifecycle::WillSuspend | AppLifecycle::Suspended);
    }
}

fn hold(paused: Res<Paused>, mut time: ResMut<Time<Virtual>>, mut at: ResMut<At>, mut page: Query<&mut Visibility, With<Page>>, mut cursors: Query<&mut CursorOptions, With<PrimaryWindow>>, touch: Option<Res<ByTouch>>) {
    if !paused.is_changed() {
        return;
    }
    if paused.0 { time.pause() } else { time.unpause() }
    *at = At { line: Line::KeepFlying, down: None };
    // the mouse looks round, so it stays in the window while flying
    for mut c in cursors.iter_mut().filter(|_| touch.is_none()) {
        c.visible = paused.0;
        c.grab_mode = if paused.0 { CursorGrabMode::None } else { CursorGrabMode::Locked };
    }
    for mut v in &mut page {
        *v = if paused.0 { Visibility::Inherited } else { Visibility::Hidden };
    }
}

/// Which way the menu is being moved, down and to the right, and whether the
/// line it's on is chosen.
fn moved(keys: &ButtonInput<KeyCode>, pads: &Query<&Gamepad>, pushed: &mut bool) -> (isize, isize, bool) {
    let was = std::mem::replace(pushed, pads.iter().any(|p| p.left_stick().abs().max_element() > if *pushed { 0.3 } else { 0.6 }));
    // one way at a time: the one it's pushed furthest
    let push: Vec2 = if *pushed && !was { pads.iter().map(|p| p.left_stick()).sum() } else { Vec2::ZERO };
    let (stick, side) = if push.y.abs() >= push.x.abs() { (push.y, 0.0) } else { (0.0, push.x) };
    let pad = |b| pads.iter().any(|p| p.just_pressed(b));
    let up = keys.any_just_pressed([KeyCode::ArrowUp, KeyCode::KeyW]) || pad(GamepadButton::DPadUp) || stick > 0.0;
    let down = keys.any_just_pressed([KeyCode::ArrowDown, KeyCode::KeyS]) || pad(GamepadButton::DPadDown) || stick < 0.0;
    let left = keys.any_just_pressed([KeyCode::ArrowLeft, KeyCode::KeyA]) || pad(GamepadButton::DPadLeft) || side < 0.0;
    let right = keys.any_just_pressed([KeyCode::ArrowRight, KeyCode::KeyD]) || pad(GamepadButton::DPadRight) || side > 0.0;
    (down as isize - up as isize, right as isize - left as isize, keys.any_just_pressed([KeyCode::Enter, KeyCode::NumpadEnter, KeyCode::Space]) || pad(GamepadButton::South))
}

#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn choose(
    (keys, mouse, pads): (Res<ButtonInput<KeyCode>>, Res<ButtonInput<MouseButton>>, Query<&Gamepad>),
    mut touches: MessageReader<TouchInput>,
    (touch, scale): (Option<Res<ByTouch>>, Option<Res<Scale>>),
    windows: Query<&Window, With<PrimaryWindow>>,
    lines: Query<(&Line, &ComputedNode, &UiGlobalTransform)>,
    mut at: ResMut<At>,
    mut paused: ResMut<Paused>,
    story: Option<ResMut<Story>>,
    mut exit: MessageWriter<AppExit>,
    (mut pushed, mut pointed): (Local<bool>, Local<Option<Vec2>>),
    (volume, sound): (Option<ResMut<Volume>>, Option<Res<Sound>>),
) {
    if !paused.0 {
        touches.clear();
        return;
    }
    // what a finger or the pointer is over, in the window's own points
    let under = |p: Vec2| lines.iter().find(|(_, n, t)| n.contains_point(**t, p / n.inverse_scale_factor())).map(|l| *l.0);
    // which half of a line: less on the left and more on the right
    let half = |p: Vec2| lines.iter().find(|(_, n, t)| n.contains_point(**t, p / n.inverse_scale_factor())).map_or(1, |(_, n, t)| if p.x / n.inverse_scale_factor() < t.translation.x { -1 } else { 1 });
    let (was, (by, mut turned, mut chosen)) = (at.line, moved(&keys, &pads, &mut pushed));
    if by != 0 {
        at.line = at.line.next(by);
    }
    if at.line != Line::Sound {
        turned = 0;
    } else if std::mem::take(&mut chosen) {
        turned = 1;
    }
    if touch.is_some() {
        let scale = scale.map_or(1.0, |s| s.0);
        for t in touches.read() {
            let on = under(t.position * scale);
            match t.phase {
                TouchPhase::Started => at.down = on,
                // slid off it, so it isn't meant any more
                TouchPhase::Moved if on != at.down => at.down = None,
                TouchPhase::Ended if on.is_some() && on == at.down => (at.line, chosen, turned) = (on.unwrap(), true, half(t.position * scale)),
                TouchPhase::Ended | TouchPhase::Canceled => at.down = None,
                _ => {}
            }
        }
    } else if let Some(p) = windows.single().ok().and_then(|w| w.cursor_position()) {
        let on = under(p);
        // a pointer lying still leaves the line to the keys and the pad
        if let Some(l) = on.filter(|_| *pointed != Some(p)) {
            at.line = l;
        }
        *pointed = Some(p);
        if mouse.just_pressed(MouseButton::Left) {
            at.down = on;
        }
        if mouse.just_released(MouseButton::Left)
            && let Some(l) = at.down.take().filter(|l| on == Some(*l))
        {
            (at.line, chosen, turned) = (l, true, half(p));
        }
    }
    let says = |clip| {
        if let Some(s) = &sound {
            s.menu(clip);
        }
    };
    if at.line == Line::Sound {
        if let Some(mut v) = volume.filter(|_| turned != 0) {
            let to = Volume((v.0 as isize + turned).clamp(0, 10) as u8);
            if v.set_if_neq(to) {
                to.keep();
            }
            // so you hear how loud that is
            says(S::choose);
        }
        return;
    }
    if !chosen {
        if at.line != was {
            says(S::move_);
        }
        return;
    }
    says(S::choose);
    match at.line {
        Line::Sound => {}
        Line::KeepFlying => paused.0 = false,
        Line::StartOver => {
            paused.0 = false;
            if let Some(mut s) = story {
                s.fly_again();
            }
        }
        Line::Quit => quit(&mut exit),
    }
}

/// Says how loud it is.
fn level(volume: Option<Res<Volume>>, mut texts: Query<&mut Text, With<Level>>) {
    let Some(v) = volume else { return };
    for mut t in &mut texts {
        t.set_if_neq(Text(if v.0 == 0 { "Sound off".into() } else { format!("Sound {}", v.0) }));
    }
}

/// Lights the line a finger is on, or the one the keys, pad or mouse are on.
fn mark(at: Res<At>, touch: Option<Res<ByTouch>>, hands: Option<Res<Hands>>, mut lines: Query<(&Line, &mut BorderColor, &mut BackgroundColor)>) {
    let pad = hands.is_some_and(|h| *h == Hands::Pad);
    let fingers = touch.is_some() && !pad;
    for (l, mut edge, mut fill) in &mut lines {
        let on = if fingers { at.down == Some(*l) } else { at.line == *l };
        // with fingers every line looks like something to press
        let (e, f) = if on { (0.85, 0.20) } else if touch.is_some() { (0.35, 0.07) } else { (0.0, 0.0) };
        edge.set_if_neq(BorderColor::all(WHITE.with_alpha(e)));
        fill.set_if_neq(BackgroundColor(WHITE.with_alpha(f)));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The menu, 300 by 60 lines each, one under the other from the top left.
    fn menu(touch: bool) -> App {
        let mut app = App::new();
        app.add_message::<TouchInput>()
            .add_message::<AppExit>()
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<ButtonInput<MouseButton>>()
            .insert_resource(Paused(true))
            .insert_resource(At { line: Line::KeepFlying, down: None })
            .add_systems(Last, choose);
        if touch {
            app.insert_resource(ByTouch).insert_resource(Scale(0.5));
        }
        for (k, l) in Line::ALL.into_iter().enumerate() {
            let mut node = ComputedNode::default();
            node.size = Vec2::new(300.0, 60.0);
            node.inverse_scale_factor = 1.0;
            app.world_mut().spawn((l, node, UiGlobalTransform::from_translation(Vec2::new(150.0, 30.0 + 60.0 * k as f32))));
        }
        app
    }

    fn key(app: &mut App, k: KeyCode) {
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(k);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().reset_all();
    }

    /// A finger at `y` lines down, on a screen twice the picture's size.
    fn finger(app: &mut App, phase: TouchPhase, y: f32) {
        app.world_mut().write_message(TouchInput { phase, position: Vec2::new(100.0, y) * 2.0, window: Entity::PLACEHOLDER, force: None, id: 1 });
        app.update();
    }

    fn quits(app: &App) -> bool {
        app.should_exit().is_some()
    }

    #[test]
    fn everyone_who_asks_is_named() {
        let list = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/assets/sound/SOURCES.md")).unwrap();
        for l in list.lines().filter(|l| l.contains("| [CC BY")) {
            let by = l.split('|').nth(1).unwrap().trim();
            assert!(HEARD.contains(by), "{by} isn't on the pause page");
        }
    }

    #[test]
    fn keys_go_round_the_menu_and_quit() {
        let mut app = menu(false);
        for _ in 0..3 {
            key(&mut app, KeyCode::ArrowDown);
        }
        assert_eq!(app.world().resource::<At>().line, Line::Quit);
        key(&mut app, KeyCode::ArrowDown);
        assert_eq!(app.world().resource::<At>().line, Line::KeepFlying);
        key(&mut app, KeyCode::ArrowUp);
        assert!(!quits(&app));
        key(&mut app, KeyCode::Enter);
        assert!(quits(&app) && app.world().resource::<Paused>().0);
    }

    #[test]
    fn a_tap_quits_and_a_slip_does_not() {
        let mut app = menu(true);
        finger(&mut app, TouchPhase::Started, 210.0);
        assert!(!quits(&app), "only once the finger lifts");
        finger(&mut app, TouchPhase::Moved, 90.0);
        finger(&mut app, TouchPhase::Ended, 90.0);
        assert!(!quits(&app) && app.world().resource::<Paused>().0, "it slid onto another line");
        finger(&mut app, TouchPhase::Started, 210.0);
        finger(&mut app, TouchPhase::Ended, 210.0);
        assert!(quits(&app));
    }

    #[test]
    fn a_tap_goes_on_flying() {
        let mut app = menu(true);
        finger(&mut app, TouchPhase::Started, 30.0);
        finger(&mut app, TouchPhase::Ended, 30.0);
        assert!(!app.world().resource::<Paused>().0 && !quits(&app));
    }
}
