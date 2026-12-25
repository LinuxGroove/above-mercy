#!/bin/sh
# Builds Above Mercy for Android: the game as a library with cargo-ndk, then
# the app round it with Gradle (android/).
#
#   tools/android.sh [arm64-v8a|x86_64] [out folder]     # build/android/above-mercy-VERSION-arm64.apk
#
# Wants ANDROID_HOME (the SDK, with platform 36), ANDROID_NDK_HOME (r28 or
# newer, which lines libraries up for phones with 16 KB pages), a JDK (17 or
# newer), `cargo install cargo-ndk` and the Rust target (`rustup target add
# aarch64-linux-android`, or x86_64-linux-android for the emulator).
set -eu
cd "$(dirname "$0")/.."
abi=${1:-arm64-v8a}
out=${2:-build/android}
version=${ABOVE_MERCY_VERSION:-$(tools/version.sh)}
case $abi in
arm64-v8a) short=arm64 ;;
x86_64) short=x86_64 ;;
*)
	echo "arm64-v8a or x86_64, not $abi" >&2
	exit 1
	;;
esac

libs=$PWD/android/app/src/main/jniLibs
rm -rf "$libs" android/app/src/main/assets
cargo ndk -t "$abi" -P 26 -o "$libs" build --release --locked -p above-mercy-android
tools/pack-assets.sh android/app/src/main/assets

# minutes since 1970: goes up with every build, as Android needs to update
cd android
./gradlew --no-daemon --console=plain :app:assembleRelease "-PgameVersion=$version" "-PgameCode=$(($(date +%s) / 60))"
cd ..
mkdir -p "$out"
apk=$out/above-mercy-$version-$short.apk
cp android/app/build/outputs/apk/release/app-release.apk "$apk"
echo "$apk"
