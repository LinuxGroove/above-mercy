#!/bin/sh
# Installs an APK on the emulator (or a phone) adb sees, starts it, and takes
# pictures while it flies, pauses and quits, holding it to not having crashed.
#
#   tools/android-smoke.sh APK [out folder]
set -eu
apk=$1
out=${2:-build/android-smoke}
app=com.linuxgroove.abovemercy.test
files=/sdcard/Android/data/$app/files
mkdir -p "$out"

finish() {
	adb logcat -d >"$out/logcat.txt" || true
	adb pull "$files/logs" "$out/" >/dev/null 2>&1 || true
}
trap finish EXIT

running() {
	if ! adb shell pidof $app:game >/dev/null; then
		echo "$1: the game stopped" >&2
		adb logcat -d | grep -iE "mercy|RustStdout|panick|DEBUG  *:|AndroidRuntime" | tail -80 >&2
		exit 1
	fi
}
picture() {
	adb exec-out screencap -p >"$out/$1.png"
}
# whether a picture shows more than a black or dim screen (python3-pil)
lit() {
	python3 -c 'import sys; from PIL import Image; sys.exit(max(h for _, h in Image.open(sys.argv[1]).convert("RGB").getextrema()) < 90)' "$out/$1.png"
}
launch() {
	adb shell am start -W -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n $app/com.linuxgroove.abovemercy.StartActivity
}

# an emulator with no graphics card draws a phone's whole screen too slowly for
# Android to wait for, so it gets a small one
if adb shell getprop ro.kernel.qemu | grep -q 1 || adb shell getprop ro.boot.qemu | grep -q 1; then
	adb shell wm size 360x800
	adb shell wm density 160
fi
# Android's own note about full screen would cover the game
adb shell settings put secure immersive_mode_confirmations confirmed
adb install -r "$apk"
adb logcat -c
adb shell mkdir -p "$files"
adb shell "echo '--ahead=170 --spray=20 --scans=256' > $files/args.txt; chmod 666 $files/args.txt"
launch
drawn=
for i in $(seq 1 24); do
	sleep 15
	running start
	if adb shell ls "$files/drawn" >/dev/null 2>&1; then
		drawn=$((i * 15))
		break
	fi
done
if [ -z "$drawn" ]; then
	echo "the game drew nothing in 360 s" >&2
	exit 1
fi
echo "drew within $drawn s"
sleep 15
picture started

size=$(adb shell wm size | tail -1 | sed 's/.*: //' | tr -d '\r')
a=${size%x*} b=${size#*x}
if [ "$a" -gt "$b" ]; then w=$a h=$b; else w=$b h=$a; fi
# the left thumb climbs, the right one grouts: both where touch.rs puts them
adb shell input swipe $((h * 196 / 720)) $((h * 420 / 720)) $((h * 196 / 720)) $((h * 425 / 720)) 6000 &
sleep 4
picture rising
wait
adb shell input swipe $((w - h * 196 / 720)) $((h * 420 / 720)) $((w - h * 196 / 720)) $((h * 425 / 720)) 6000 &
sleep 4
picture grouting
wait
adb shell input tap $((h * 50 / 720)) $((h * 46 / 720))
sleep 10
picture paused
running paused
# home and back, as a player leaves it
adb shell input keyevent KEYCODE_HOME
sleep 10
launch
back=
for i in $(seq 1 12); do
	sleep 15
	picture back
	if lit back; then
		back=$((i * 15))
		break
	fi
done
running back
if [ -z "$back" ]; then
	echo "the game came back from the background and drew nothing in 180 s" >&2
	exit 1
fi
echo "came back from the background within $back s"
# it's paused from before, so the menu is up: Quit, where pause.rs puts it
adb shell input tap $((w / 2)) $((h * 483 / 720))
quit=
for i in $(seq 1 20); do
	sleep 3
	if ! adb shell pidof $app:game >/dev/null; then
		quit=$((i * 3))
		break
	fi
done
if [ -z "$quit" ]; then
	picture quit
	echo "the game was still there 60 s after Quit" >&2
	exit 1
fi
sleep 5
picture quit
# the page that says it stopped by itself would still be up
if adb shell dumpsys activity activities | grep -E "ResumedActivity" | grep -q "$app"; then
	echo "quitting left the app on the screen" >&2
	exit 1
fi
echo "quit within $quit s"
# and it starts again, in a process of its own
launch
sleep 15
running again
