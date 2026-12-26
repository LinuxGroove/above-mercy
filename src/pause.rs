//! Pausing: Escape, Start or the menu button on the screen holds everything
//! where it is, and so does leaving the game for another app. Quitting is from
//! here, and F11 switches between a window and the whole screen.

use bevy::prelude::*;
use bevy::window::{AppLifecycle, CursorGrabMode, CursorOptions, PrimaryWindow, WindowFocused, WindowMode};

use crate::hints;
use crate::hud::Fonts;

#[derive(Resource, Default)]
pub struct Paused(pub bool);

/// Here when fingers fly (`touch`), so the pointer is left alone.
#[derive(Resource)]
pub struct ByTouch;

#[derive(Component)]
struct Page;

pub fn plugin(app: &mut App) {
    app.init_resource::<Paused>().add_systems(Startup, build).add_systems(PreUpdate, press.after(bevy::input::InputSystems)).add_systems(Update, hold);
}

fn build(mut commands: Commands, fonts: Res<Fonts>, touch: Option<Res<ByTouch>>) {
    let says = |s: &str, font: &Handle<Font>, size: f32| (Text::new(s), TextFont { font: font.clone().into(), font_size: FontSize::Vh(size), ..default() }, TextColor(Color::srgb(0.97, 0.95, 0.91)));
    let mut page = commands.spawn((
        Page,
        Visibility::Hidden,
        GlobalZIndex(5),
        Node { position_type: PositionType::Absolute, width: percent(100), height: percent(100), flex_direction: FlexDirection::Column, align_items: AlignItems::Center, justify_content: JustifyContent::Center, row_gap: vh(1), ..default() },
        BackgroundColor(Color::srgba(0.0, 0.0, 0.0, 0.45)),
    ));
    page.with_children(|p| {
        p.spawn(says("Paused", &fonts.bold, 8.0));
        if touch.is_some() {
            p.spawn(says("Tap the menu button to keep flying", &fonts.plain, 3.0));
        } else {
            hints::list(p, &fonts);
        }
        // the license asks for this wherever the cars are
        p.spawn(says("Cars by Daniel Zhabotinsky, dmitry04, BaldGuyMartin, pixeluvw and source5525, changed, CC BY 4.0. Rock and concrete scans from Poly Haven.", &fonts.plain, 1.8));
    });
}

#[allow(clippy::too_many_arguments)]
fn press(keys: Res<ButtonInput<KeyCode>>, pads: Query<&Gamepad>, mut life: MessageReader<AppLifecycle>, mut focus: MessageReader<WindowFocused>, mut paused: ResMut<Paused>, mut windows: Query<&mut Window, With<PrimaryWindow>>, mut exit: MessageWriter<AppExit>, mut had: Local<bool>) {
    if keys.just_pressed(KeyCode::Escape) || pads.iter().any(|p| p.just_pressed(GamepadButton::Start)) {
        paused.0 = !paused.0;
    }
    let quit = keys.just_pressed(KeyCode::KeyQ) || pads.iter().any(|p| p.just_pressed(GamepadButton::Select));
    if paused.0 && quit && !crate::PHONE {
        exit.write(AppExit::Success);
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

fn hold(paused: Res<Paused>, mut time: ResMut<Time<Virtual>>, mut page: Query<&mut Visibility, With<Page>>, mut cursors: Query<&mut CursorOptions, With<PrimaryWindow>>, touch: Option<Res<ByTouch>>) {
    if !paused.is_changed() {
        return;
    }
    if paused.0 { time.pause() } else { time.unpause() }
    // the mouse looks round, so it stays in the window while flying
    for mut c in cursors.iter_mut().filter(|_| touch.is_none()) {
        c.visible = paused.0;
        c.grab_mode = if paused.0 { CursorGrabMode::None } else { CursorGrabMode::Locked };
    }
    for mut v in &mut page {
        *v = if paused.0 { Visibility::Inherited } else { Visibility::Hidden };
    }
}
