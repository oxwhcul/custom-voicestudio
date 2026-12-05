#!/usr/bin/env bash
# Installed as /usr/local/bin/gha-step: runs one workflow step script inside WSL.
# usage: gha-step <Windows path of the step script>
script=$(wslpath -u "$1")
# The step starts in the Windows checkout (or a folder of it); mirror that into
# the clone on the Linux file system.
export HOST_WORKSPACE="$GITHUB_WORKSPACE"
export GITHUB_WORKSPACE="$HOME/work"
rel=$(realpath --relative-to="$HOST_WORKSPACE" "$PWD")
# Without a locale Python falls back to ASCII for standard input.
export LANG=C.UTF-8 LC_ALL=C.UTF-8
# A name in WSLENV that is unset on Windows arrives here as an empty variable,
# which the app reads as a bad value (OMNIVOICE_PORT). Drop those.
IFS=: read -ra shared <<< "${WSLENV-}"
for name in "${shared[@]}"; do
  name=${name%%/*}
  case $name in CI | BASE | GH_TOKEN | GITHUB_*) continue ;; esac
  [ -n "${!name-}" ] || unset "$name"
done
export RUNNER_OS=Linux RUNNER_ARCH=X64 RUNNER_TEMP=/tmp/runner CI=true
export ANDROID_HOME="$HOME/android" ANDROID_SDK_ROOT="$HOME/android"
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export PATH="$HOME/py311/bin:$HOME/.local/bin:$HOME/.bun/bin:$HOME/node/bin:$HOME/.cargo/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
mkdir -p "$RUNNER_TEMP"
cd "$GITHUB_WORKSPACE/$rel" || exit 1
tr -d '\r' < "$script" > "$RUNNER_TEMP/step.sh"
exec bash --noprofile --norc -eo pipefail "$RUNNER_TEMP/step.sh"
