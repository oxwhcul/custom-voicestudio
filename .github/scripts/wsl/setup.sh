#!/usr/bin/env bash
# Root setup of the Ubuntu that ci.yml runs its Linux checks in. Run once, from the
# repository root. Installs what the checks expect from an ubuntu-22.04 runner.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  build-essential pkg-config git curl ca-certificates unzip zip xz-utils file jq sudo \
  python3 python3-dev python3-venv pipx shellcheck zsh binutils zsync fakeroot \
  ffmpeg squashfs-tools libsndfile1 libfuse2 fuse xvfb xauth openjdk-21-jdk-headless \
  libasound2-dev libxdo-dev libxtst-dev libx11-dev libxkbcommon-dev libwayland-dev libssl-dev \
  libgtk-3-0 libnss3 libxss1 libxtst6 libnotify4 libatspi2.0-0 libsecret-1-0 libgbm1 libasound2 \
  libpulse0 libgl1 libxcomposite1 libxcursor1 libxdamage1 libxi6 >/dev/null
id runner >/dev/null 2>&1 || useradd --create-home --shell /bin/bash runner
getent group kvm >/dev/null || groupadd kvm
usermod -aG kvm runner
echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner
# Keep Windows programs (node.exe, git.exe, ...) out of the Linux PATH.
printf '[interop]\nappendWindowsPath=false\n' > /etc/wsl.conf
tr -d '\r' < .github/scripts/wsl/step.sh > /usr/local/bin/gha-step
chmod 755 /usr/local/bin/gha-step
