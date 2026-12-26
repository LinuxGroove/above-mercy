//! What happens round a flight: a look at Mercy before it, the water reaching
//! the town once the dam has gone, how long it held, and another go.

use bevy::prelude::*;

use crate::breach::{Already, Breach};
use crate::cracks::Wall;
use crate::hints::{Hands, caps};
use crate::hud::{Fonts, PEOPLE, clock, toll, words};
use crate::mayhem::Left;
use crate::pause::{ByTouch, Paused};
use crate::pilot::{self, Pilot};
use crate::smooth::Cut;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Scene {
    /// Over Mercy, before anything happens.
    /// Main Street on an ordinary morning, past the parked cars.
    Morning,
    Opening,
    Flying,
    /// The dam is going, with the pilot still flying.
    Going,
    /// Main Street, with the water coming.
    Street,
    /// Down in it, with everyone who's left.
    Run,
    /// Over the shops as it goes through them.
    Shops,
    /// On the roofs with those who got up there once the water has gone down, and how long the dam held.
    End,
}

#[derive(Resource)]
pub struct Story {
    pub scene: Scene,
    /// Seconds into it.
    t: f32,
    /// Where it goes next, once the picture is dark.
    next: Option<Scene>,
    dark: f32,
    seed: u64,
    seen: bool,
}

impl Story {
    pub fn new(start: Option<(Scene, f32)>, seed: u64) -> Story {
        let (scene, t) = start.unwrap_or((Scene::Morning, 0.0));
        Story { scene, t, next: None, dark: if start.is_some() { 0.0 } else { 1.0 }, seed, seen: false }
    }

    /// How dark the picture is, between scenes.
    pub fn dark(&self) -> f32 {
        self.dark
    }

    /// Goes dark and starts a new flight, from the pause menu.
    pub fn fly_again(&mut self) {
        self.next = Some(Scene::Flying);
    }
}

/// A shot: the camera going slowly from one place to another, in the bake's
/// z-up places, and its lens.
struct Shot {
    eye: [Vec3; 2],
    to: [Vec3; 2],
    lens: f32,
    long: f32,
}

impl Scene {
    fn shot(self) -> Option<Shot> {
        let v = Vec3::new;
        Some(match self {
            Scene::Morning => Shot { eye: [v(1207.0, 95.3, -4.15), v(1201.0, 95.9, -4.0)], to: [v(1190.0, 91.4, -4.7), v(1183.0, 91.9, -4.5)], lens: 30.0, long: 6.0 },
            Scene::Opening => Shot { eye: [v(1290.0, 128.0, 34.0), v(1258.0, 120.0, 30.0)], to: [v(900.0, 66.0, 34.0), v(880.0, 60.0, 38.0)], lens: 28.0, long: 8.0 },
            Scene::Street => Shot { eye: [v(1165.0, 97.5, 3.4), v(1156.0, 97.2, 3.9)], to: [v(1000.0, 95.5, -6.0), v(1000.0, 95.5, 2.0)], lens: 27.0, long: 7.6 },
            // from far down the street through a long lens, which stacks the
            // crowd, the wrecks and the water up behind one another
            Scene::Run => Shot { eye: [v(1236.0, 96.0, -0.9), v(1246.0, 96.0, -0.3)], to: [v(1150.0, 96.0, -0.9), v(1150.0, 96.0, 1.0)], lens: 68.0, long: 7.0 },
            Scene::Shops => Shot { eye: [v(1262.0, 99.0, 15.0), v(1290.0, 104.0, 40.0)], to: [v(1206.0, 95.0, -5.0), v(1200.0, 94.0, 0.0)], lens: 25.0, long: 5.6 },
            Scene::End => Shot { eye: [v(1254.2, 110.0, 12.7), v(1268.0, 98.5, 21.5)], to: [v(1180.0, 106.5, 9.6), v(1130.0, 98.0, 5.5)], lens: 27.0, long: 26.0 },
            _ => return None,
        })
    }

    /// How long after the break it starts, whatever came before.
    fn since(self) -> Option<f32> {
        match self {
            Scene::Street => Some(25.6),
            Scene::Run => Some(33.4),
            Scene::Shops => Some(40.5),
            Scene::End => Some(150.0),
            _ => None,
        }
    }

    /// Whether the player is flying in it.
    pub fn flies(self) -> bool {
        matches!(self, Scene::Flying | Scene::Going)
    }
}

/// How long the pilot has to watch the dam go, and how long a picture takes
/// to go dark or come back.
const GOING: f32 = 10.0;
const FADE: f32 = 0.45;
/// Where a flight starts, and which way it looks.
const START: (Vec3, Vec2) = (Vec3::new(150.0, 160.0, 20.0), Vec2::new(1.4, -0.1));

/// Over the picture: the dark, and the words of some scenes.
#[derive(Component)]
struct Dark;
#[derive(Component)]
struct Page(Scene);
#[derive(Component)]
struct Held;
/// Which cap says how to go on.
#[derive(Component)]
struct Go(Hands);
/// Only there while flying.
#[derive(Component)]
pub struct Flying;

pub fn plugin(app: &mut App, start: Option<(Scene, f32)>, seed: u64) {
    app.insert_resource(Story::new(start, seed))
        .add_systems(Startup, build)
        .add_systems(Update, (tell.after(pilot::fly).before(pilot::wear), show).chain());
}

/// A scene by its name, and how far into it, for `--scene=street:3`.
pub fn named(s: &str) -> Option<(Scene, f32)> {
    let (name, t) = s.split_once(':').unwrap_or((s, "0"));
    let scene =
        [("morning", Scene::Morning), ("opening", Scene::Opening), ("flying", Scene::Flying), ("street", Scene::Street), ("run", Scene::Run), ("shops", Scene::Shops), ("end", Scene::End)].into_iter().find(|n| n.0 == name)?.1;
    Some((scene, t.parse().ok()?))
}

fn build(mut commands: Commands, fonts: Res<Fonts>, touch: Option<Res<ByTouch>>) {
    let full = Node { position_type: PositionType::Absolute, width: percent(100), height: percent(100), ..default() };
    let go = |p: &mut ChildSpawnerCommands, what: &str| {
        if touch.is_some() {
            p.spawn(words(&format!("Tap to {}", what.to_lowercase()), &fonts.plain, 3.0));
            return;
        }
        for (hands, cap) in [(Hands::Keys, "Space"), (Hands::Pad, "A")] {
            p.spawn((Go(hands), Node { column_gap: vh(1.4), align_items: AlignItems::Center, ..default() })).with_children(|r| {
                caps(r, &[cap], &fonts);
                r.spawn(words(what, &fonts.plain, 3.0));
            });
        }
    };
    commands.spawn((Page(Scene::Opening), Visibility::Hidden, Node { flex_direction: FlexDirection::Column, justify_content: JustifyContent::End, padding: UiRect::all(vh(7)), row_gap: vh(0.8), ..full.clone() })).with_children(|p| {
        p.spawn(words("Mercy", &fonts.bold, 9.0));
        p.spawn(words(&format!("{} people live under the dam. Hold it together while they get out.", PEOPLE as u32), &fonts.plain, 3.2));
        p.spawn(Node { margin: UiRect::top(vh(2)), ..default() }).with_children(|p| go(p, "Start"));
    });
    commands.spawn((Page(Scene::End), Visibility::Hidden, Node { flex_direction: FlexDirection::Column, justify_content: JustifyContent::End, padding: UiRect::all(vh(7)), row_gap: vh(0.8), ..full.clone() })).with_children(|p| {
        p.spawn(words("You held the dam for", &fonts.plain, 3.2));
        p.spawn((Held, words("", &fonts.bold, 13.0)));
        p.spawn((Page(Scene::End), words("", &fonts.plain, 3.2)));
        p.spawn(Node { margin: UiRect::top(vh(2)), ..default() }).with_children(|p| go(p, "Fly again"));
    });
    commands.spawn((Dark, GlobalZIndex(3), full, BackgroundColor(Color::BLACK)));
}

/// Moves the story on.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn tell(
    mut commands: Commands,
    time: Res<Time>,
    (keys, mouse, pads): (Res<ButtonInput<KeyCode>>, Res<ButtonInput<MouseButton>>, Query<&Gamepad>),
    touch: Option<Res<ByTouch>>,
    paused: Res<Paused>,
    mut touches: MessageReader<bevy::input::touch::TouchInput>,
    mut story: ResMut<Story>,
    mut wall: ResMut<Wall>,
    mut breach: ResMut<Breach>,
    mut pilot: ResMut<Pilot>,
    (mut cut, mut left): (ResMut<Cut>, ResMut<Left>),
    mut cams: Query<(&mut Transform, &mut Projection), With<Camera3d>>,
    mut lens: Local<Option<f32>>,
) {
    let tapped = touches.read().any(|t| t.phase == bevy::input::touch::TouchPhase::Started);
    let on = keys.any_just_pressed([KeyCode::Space, KeyCode::Enter]) || mouse.just_pressed(MouseButton::Left) && touch.is_none() || tapped || pads.iter().any(|p| p.just_pressed(GamepadButton::South));
    let on = on && !paused.0;
    let dt = time.delta_secs().min(0.05);
    // it starts out where it was asked to
    if !story.seen {
        story.seen = true;
        if let Some(s) = story.scene.since() {
            wall.strength = 0.0;
            *breach = Breach { since: Some(s + story.t), side: 1.0 };
        }
    } else {
        story.t += dt;
    }
    // who's still in the street when the water comes
    left.set_if_neq(Left(if wall.over() { toll(wall.time).lost } else { 0 }));
    let (scene, t) = (story.scene, story.t);
    let next = match scene {
        Scene::Morning if on || t > 6.0 - FADE => Some(Scene::Opening),
        Scene::Opening if on || t > 8.0 => Some(Scene::Flying),
        Scene::Flying if wall.over() => {
            // no need to go dark: it's all one flight
            (story.scene, story.t) = (Scene::Going, 0.0);
            None
        }
        Scene::Going if t > GOING => Some(Scene::Street),
        Scene::Street | Scene::Run | Scene::Shops if on => Some(Scene::End),
        Scene::Street if t > 7.6 - FADE => Some(Scene::Run),
        Scene::Run if t > 7.0 - FADE => Some(Scene::Shops),
        Scene::Shops if t > 5.6 - FADE => Some(Scene::End),
        Scene::End if on && t > 1.5 => Some(Scene::Flying),
        _ => None,
    };
    if story.next.is_none() {
        story.next = next;
    }
    let to = if story.next.is_some() { 1.0 } else { 0.0 };
    story.dark = if to > story.dark { (story.dark + dt / FADE).min(1.0) } else { (story.dark - dt / FADE).max(0.0) };
    if let Some(n) = story.next.filter(|_| story.dark >= 1.0) {
        (story.scene, story.t, story.next) = (n, 0.0, None);
        cut.0 = true;
        match n {
            Scene::Flying => {
                if wall.time > 0.0 {
                    story.seed += 1;
                    wall.again(story.seed);
                    breach.since = None;
                    commands.remove_resource::<Already>();
                }
                *pilot = Pilot::new(START.0, START.1);
            }
            _ => breach.since = n.since(),
        }
    }
    let Some(shot) = story.scene.shot() else {
        if let Some(was) = lens.take() {
            for (_, mut p) in &mut cams {
                if let Projection::Perspective(p) = &mut *p {
                    p.fov = was;
                }
            }
        }
        return;
    };
    // off somewhere else meanwhile
    (pilot.posed, pilot.away) = (true, true);
    // drifting: slow to start and slow to stop, and always level
    let f = (story.t / shot.long).clamp(0.0, 1.0);
    let f = f * f * (3.0 - 2.0 * f) * 0.4 + f * 0.6;
    let place = |p: [Vec3; 2]| { let p = p[0].lerp(p[1], f); crate::turned(p.x, p.y, p.z) };
    for (mut c, mut p) in &mut cams {
        *c = Transform::from_translation(place(shot.eye)).looking_at(place(shot.to), Vec3::Y);
        if let Projection::Perspective(p) = &mut *p {
            lens.get_or_insert(p.fov);
            p.fov = 2.0 * (18.0 / shot.lens / p.aspect_ratio).atan();
        }
    }
}

/// What became of everyone, after holding it this long.
fn told(time: f32) -> String {
    let t = toll(time);
    if t.lost == 0 && t.high == 0 {
        return "Everyone was out of Mercy.".into();
    }
    let mut says = format!("{} got out by road.\n{} made it to high ground.", t.out, t.high);
    if t.lost > 0 {
        says += &format!("\n{} didn't make it.", t.lost);
    }
    says
}

#[allow(clippy::type_complexity)]
fn show(
    story: Res<Story>,
    wall: Res<Wall>,
    paused: Res<Paused>,
    hands: Option<Res<Hands>>,
    mut dark: Query<&mut BackgroundColor, With<Dark>>,
    mut pages: Query<(&Page, &mut Visibility, Option<&mut Text>), Without<Flying>>,
    mut held: Query<&mut Text, (With<Held>, Without<Page>)>,
    mut flying: Query<&mut Visibility, With<Flying>>,
    mut gos: Query<(&Go, &mut Node)>,
) {
    for mut d in &mut dark {
        d.0.set_alpha(story.dark);
    }
    let seen = |on: bool| {
        if on { Visibility::Inherited } else { Visibility::Hidden }
    };
    for (p, mut v, text) in &mut pages {
        // the pause page has its own words
        v.set_if_neq(seen(p.0 == story.scene && !paused.0));
        if let Some(mut t) = text {
            t.set_if_neq(Text(told(wall.time)));
        }
    }
    for mut t in &mut held {
        t.set_if_neq(Text(clock(wall.time)));
    }
    for mut v in &mut flying {
        v.set_if_neq(seen(story.scene.flies()));
    }
    let hands = hands.map_or(Hands::Keys, |h| *h);
    for (g, mut n) in &mut gos {
        let d = if g.0 == hands { Display::Flex } else { Display::None };
        if n.display != d {
            n.display = d;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn everyone_is_counted() {
        for t in 0..1000 {
            let n = toll(t as f32);
            assert_eq!(n.out + n.high + n.lost, PEOPLE as u32);
        }
        let short = toll(350.0);
        assert!((650..800).contains(&short.out) && short.high > 500 && short.lost > 300, "{short:?}");
        assert!(toll(60.0).lost > toll(300.0).lost && toll(300.0).lost > toll(600.0).lost);
        assert!(told(900.0) == "Everyone was out of Mercy." && told(200.0).ends_with("didn't make it."));
    }

    #[test]
    fn a_whole_game_and_another() {
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(bevy::time::TimeUpdateStrategy::ManualDuration(std::time::Duration::from_millis(33)))
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<ButtonInput<MouseButton>>()
            .add_message::<bevy::input::touch::TouchInput>()
            .init_resource::<Paused>()
            .init_resource::<Cut>()
            .init_resource::<Breach>()
            .init_resource::<Left>()
            .insert_resource(Wall::new(3))
            .insert_resource(Pilot::new(START.0, START.1))
            .insert_resource(Story { scene: Scene::Morning, t: 0.0, next: None, dark: 1.0, seed: 3, seen: false })
            .add_systems(Update, tell);
        let run = |app: &mut App, until: Scene| {
            let mut t = 0.0;
            while app.world().resource::<Story>().scene != until {
                app.update();
                // as `watch` does
                if let Some(s) = &mut app.world_mut().resource_mut::<Breach>().since {
                    *s += 0.033;
                }
                t += 0.033;
                assert!(t < 60.0, "never got to {until:?}");
            }
            t
        };
        assert!(run(&mut app, Scene::Opening) > 5.0);
        assert!(run(&mut app, Scene::Flying) > 5.0);
        assert!(!app.world().resource::<Pilot>().away);
        app.world_mut().resource_mut::<Wall>().strength = 0.0;
        app.world_mut().resource_mut::<Wall>().time = 61.0;
        app.world_mut().insert_resource(Breach { since: Some(0.0), side: 1.0 });
        assert!(run(&mut app, Scene::Street) > GOING);
        // it never goes back in time
        let jump = app.world().resource::<Breach>().since.unwrap();
        assert!((25.0..26.5).contains(&jump));
        assert!(app.world().resource::<Left>().0 > 1000, "a minute isn't long enough for most");
        let mut was = jump;
        // the last scene is a while later, once the water has gone down
        for (next, later) in [(Scene::Run, 4.0..9.0), (Scene::Shops, 4.0..9.0), (Scene::End, 60.0..120.0)] {
            run(&mut app, next);
            let now = app.world().resource::<Breach>().since.unwrap();
            assert!(later.contains(&(now - was)), "{next:?} begins at {now}, after {was}");
            was = now;
        }
        for _ in 0..90 {
            app.update();
        }
        assert_eq!(app.world().resource::<Story>().scene, Scene::End, "it waits to be asked");
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::Space);
        run(&mut app, Scene::Flying);
        let wall = app.world().resource::<Wall>();
        assert!(wall.strength == 100.0 && wall.time == 0.0 && wall.cracks.is_empty());
        assert!(app.world().resource::<Breach>().since.is_none() && !app.world().resource::<Pilot>().away);
        // starting over part way, from the pause menu
        app.world_mut().resource_mut::<Wall>().time = 40.0;
        app.world_mut().resource_mut::<Story>().fly_again();
        for _ in 0..60 {
            app.update();
        }
        let story = app.world().resource::<Story>();
        assert!(story.scene == Scene::Flying && story.dark == 0.0 && app.world().resource::<Wall>().time == 0.0);
    }
}
