#!/usr/bin/env bash
# Android command-line tools, platform and emulator image inside WSL.
set -euo pipefail
zip=commandlinetools-linux-11076708_latest.zip
curl -fsSL -o "/tmp/$zip" "https://dl.google.com/android/repository/$zip"
echo "2d2d50857e4eb553af5a6dc3ad507a17adf43d115264b1afc116f95c92e5e258  /tmp/$zip" | sha256sum -c -
mkdir -p "$ANDROID_HOME/cmdline-tools"
unzip -q "/tmp/$zip" -d "$ANDROID_HOME/cmdline-tools"
mv "$ANDROID_HOME/cmdline-tools/cmdline-tools" "$ANDROID_HOME/cmdline-tools/latest"
manager="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
# `yes` ends with a broken pipe, which must not fail the script.
set +o pipefail
yes | "$manager" --licenses >/dev/null
yes | "$manager" platform-tools emulator 'platforms;android-36' \
  'system-images;android-34;google_apis;x86_64' >/dev/null
