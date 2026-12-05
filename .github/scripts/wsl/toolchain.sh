#!/usr/bin/env bash
# User setup inside WSL: clone the checkout onto the Linux file system and install
# the pinned tool versions. Run from the repository root of the Windows checkout.
set -euo pipefail
source_repo=$PWD
git config --global --add safe.directory '*'
git config --global core.autocrlf false
git clone -q --no-hardlinks "$source_repo" "$HOME/work"
cd "$HOME/work"
git fetch -q "$source_repo" '+refs/remotes/origin/*:refs/remotes/origin/*' '+refs/tags/*:refs/tags/*'
[ "$(git rev-parse HEAD)" = "$GITHUB_SHA" ] || git checkout -q --detach "$GITHUB_SHA"
git remote set-url origin "https://github.com/$GITHUB_REPOSITORY"
cd "$HOME"

curl -fsSL https://astral.sh/uv/0.12.13/install.sh | sh
"$HOME/.local/bin/uv" venv -q --seed --python 3.11 "$HOME/py311"
curl -fsSL https://bun.sh/install | bash -s bun-v1.4.2
node=node-v22.23.5-linux-x64
curl -fsSLO "https://nodejs.org/dist/v22.23.5/$node.tar.xz"
echo "cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8  $node.tar.xz" | sha256sum -c -
tar -xJf "$node.tar.xz" && mv "$node" "$HOME/node" && rm "$node.tar.xz"
leaks=gitleaks_8.24.3_linux_x64.tar.gz
curl -fsSLO "https://github.com/gitleaks/gitleaks/releases/download/v8.24.3/$leaks"
echo "9991e0b2903da4c8f6122b5c3186448b927a5da4deef1fe45271c3793f4ee29c  $leaks" | sha256sum -c -
mkdir -p "$HOME/.local/bin" && tar -xzf "$leaks" -C "$HOME/.local/bin" gitleaks && rm "$leaks"
curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --target x86_64-unknown-linux-gnu
