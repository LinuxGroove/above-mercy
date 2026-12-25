# Above Mercy on Android

An early build to try on a phone or tablet. Its app id is its own (`com.linuxgroove.abovemercy.test`), so it never gets in the way of one from a store later.

## Installing it

You need a phone with a 64-bit ARM processor, Android 8 or newer and Vulkan 1.1, and it wants a fast one: this much water is heavy work. It takes about 400 MB.

1. Open [the Android workflow's runs](https://github.com/LinuxGroove/above-mercy/actions/workflows/android.yml) signed in to GitHub, pick the newest with a green check and tap the `-arm64.apk` under **Artifacts**. Releases have it under **Assets**.
2. Open the download. The first time, Android says your browser isn't allowed to install apps: tap **Settings**, turn on **Allow from this source**, and go back.
3. Tap **Install**. If Play Protect says it doesn't know the app, choose **More details**, then **Install anyway**. It's right not to know it: this build is signed with a test key, not a store's.

The first start takes longest, while the phone gets its shaders ready. A newer build installs over the last one. With a computer instead: turn on USB debugging on the phone, then `adb install -r above-mercy-VERSION-arm64.apk`.

## If something goes wrong

If the game stops by itself, open it again: it shows what happened, with **Share** and **Copy** to pass it on.

A file called `args.txt` in `Android/data/com.linuxgroove.abovemercy.test/files` stands in for the command line. `--spray=40 --scans=256` there is lighter, and `--spray=300 --scans=1024` is richer. `adb logcat -s RustStdoutStderr event` has the frame rate, every ten seconds for the first two minutes.

## Building it

`tools/android.sh` does it all; its first lines say what it needs. `tools/android-smoke.sh APK` starts a build on a phone or emulator that `adb` sees and takes pictures. The Android workflow does both.

| Path | What |
|---|---|
| `crates/android/` | The game as the library the app loads, and Android's way in (`android_main`) |
| `src/touch.rs` | The sticks and buttons |
| `android/` | The app round it: the loading screen and the report after a crash (`StartActivity`), the game's window in a process of its own (`MainActivity`), and the Gradle build |
| `android/test.keystore` | A key for test builds that anyone can read, so a new build installs over the last. A store's build needs a key of its own, kept secret |
