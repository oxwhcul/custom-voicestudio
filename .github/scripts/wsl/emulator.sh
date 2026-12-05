#!/usr/bin/env bash
# Boots a headless x86_64 emulator, runs a command against it and shuts it down.
# usage: emulator.sh <device profile or ""> <command>...
set -euo pipefail
profile=$1
shift
tools="$ANDROID_HOME/cmdline-tools/latest/bin"
create=("$tools/avdmanager" create avd --force -n ci -k 'system-images;android-34;google_apis;x86_64')
[ -z "$profile" ] || create+=(-d "$profile")
echo no | "${create[@]}"
emulator -avd ci -no-window -no-snapshot -no-boot-anim -noaudio -gpu swiftshader_indirect \
  -memory 4096 -partition-size 6144 > "$RUNNER_TEMP/emulator.log" 2>&1 &
trap 'adb emu kill >/dev/null 2>&1 || true; sleep 5' EXIT
booted=
for _ in $(seq 120); do
  [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && { booted=1; break; }
  sleep 5
done
[ -n "$booted" ] || { cat "$RUNNER_TEMP/emulator.log"; echo '::error::the emulator did not boot'; exit 1; }
for scale in window_animation_scale transition_animation_scale animator_duration_scale; do
  adb shell settings put global "$scale" 0
done
adb shell input keyevent 82
"$@"
