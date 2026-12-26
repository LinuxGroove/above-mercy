//! Above Mercy on Android: the game as the library that android/'s activity
//! loads. What touch adds is in the game itself (`touch`).

#![cfg(target_os = "android")]

use bevy::android::{ANDROID_APP, android_activity::AndroidApp};

/// Called by GameActivity on a thread of its own once the app is up.
// SAFETY: the one function of this name in the app
#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    // the app's folder a computer can see over USB
    if let Some(home) = app.external_data_path().or_else(|| app.internal_data_path()) {
        let _ = std::fs::create_dir_all(home.join("logs"));
        // there's no command line: `args.txt` there stands in for it, with
        // NAME=value words for the environment
        let said = std::fs::read_to_string(home.join("args.txt")).unwrap_or_default();
        let (args, vars): (Vec<&str>, Vec<&str>) = said.split_whitespace().partition(|w| w.starts_with("--"));
        // SAFETY: before the game starts any thread that reads the environment
        unsafe {
            std::env::set_var("ABOVE_MERCY_HOME", &home);
            for (name, value) in vars.iter().filter_map(|v| v.split_once('=')).filter(|(n, _)| !n.is_empty()) {
                std::env::set_var(name, value);
            }
            std::env::set_var("ABOVE_MERCY_ARGS", args.join(" "));
        }
        // what went wrong, for the page StartActivity shows next time
        let usual = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |info| {
            let when = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs());
            let trace = std::backtrace::Backtrace::force_capture();
            let _ = std::fs::write(home.join(format!("logs/crash-{when}.txt")), format!("Above Mercy {}\n{info}\n{trace}\n", above_mercy::VERSION));
            usual(info);
        }));
    }
    let _ = ANDROID_APP.set(app);
    // once this returns the activity closes, and takes this process with it:
    // the next start needs a fresh one (MainActivity)
    above_mercy::run();
}
