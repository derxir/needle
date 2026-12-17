#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
uv sync --locked
./build.sh
node_path="${NODE_BINARY:-$(command -v node || true)}"
if [[ -z "$node_path" ]]; then node_path=/Applications/ChatGPT.app/Contents/Resources/node; fi
if [[ ! -x "$node_path" ]]; then echo "Set NODE_BINARY to a Node executable." >&2; exit 1; fi

# Use a fresh directory so an earlier build cannot leave stale dependencies.
stage=$(mktemp -d "$PWD/.build/package.XXXXXX")
app="$stage/Needle.app"
contents="$app/Contents"
resources="$contents/Resources"
runtime="$resources/env"
python_root=$(.venv/bin/python -c 'import sys; print(sys.base_prefix)')
mkdir -p "$contents/MacOS" "$runtime/bin" "$runtime/lib"
cp ../Needle.app/Contents/MacOS/Needle "$contents/MacOS/"
cp save.py Needle.icns "$resources/"
cp -L "$node_path" "$resources/node"
cp Info.plist "$contents/"
plutil -insert CFBundleIconFile -string Needle.icns "$contents/Info.plist"
plutil -insert CFBundleShortVersionString -string 0.1.0 "$contents/Info.plist"
plutil -insert CFBundleVersion -string 1 "$contents/Info.plist"
plutil -insert LSApplicationCategoryType -string public.app-category.music "$contents/Info.plist"

cp -L "$python_root/bin/python3.12" "$runtime/bin/python"
cp -L "$python_root/lib/libpython3.12.dylib" "$runtime/lib/"
rsync -a --exclude=site-packages --exclude=__pycache__ "$python_root/lib/python3.12" "$runtime/lib/"
UV_PROJECT_ENVIRONMENT="$stage/deps" uv sync --locked --no-dev
rsync -a --exclude=__pycache__ "$stage/deps/lib/python3.12/site-packages" "$runtime/lib/python3.12/"
"$runtime/bin/python" -IB -c 'import yt_dlp, imageio_ffmpeg, subprocess; subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-version"], stdout=subprocess.DEVNULL, check=True)'
"$resources/node" -v
codesign --force --sign - "$app"
codesign --verify --strict --verbose "$app"
ln -sfn "$stage" .build/latest
echo "Ready at .build/latest/Needle.app"
