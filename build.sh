#!/bin/bash
set -eu
cd "$(dirname "$0")"
contents="../Needle.app/Contents"
resources="$contents/Resources"
mkdir -p .build "$contents/MacOS" "$resources"
swiftc -parse-as-library Needle.swift -module-cache-path .build/cache -o .build/Needle
if [ ! -x "$resources/env/bin/python" ]; then
    UV_PROJECT_ENVIRONMENT="$resources/env" uv sync --locked --no-dev
fi
cp Info.plist "$contents/"
cp Needle.swift save.py "$resources/"
mv .build/Needle "$contents/MacOS/Needle"
