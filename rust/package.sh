#!/usr/bin/env bash
# Build a relocatable preview archive on the target OS, without publishing it.
set -euo pipefail
cd "$(dirname "$0")"
bash build.sh
platform="$(uname -s)-$(uname -m)"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
root="$stage/tarnkappe"
mkdir -p "$root/model" "$root/libexec"
cp target/release/tarnkappe "$root/libexec/"
cp ../LICENSE ../NOTICE README.md "$root/"
cp target/model/{*.idx,*.lex,*.f32,tagger.int8.onnx,thresholds.json,LICENSE,NOTICE,libonnxruntime.so} "$root/model/"
runtime=(target/pack/lib/python*/site-packages/onnxruntime)
cp "${runtime[0]}/LICENSE" "$root/ONNXRuntime-LICENSE"
cp "${runtime[0]}/ThirdPartyNotices.txt" "$root/"
cat >"$root/tarnkappe" <<'LAUNCH'
#!/bin/sh
set -eu
dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export TARNKAPPE_MODEL="$dir/model"
export ORT_DYLIB_PATH="$dir/model/libonnxruntime.so"
exec "$dir/libexec/tarnkappe" "$@"
LAUNCH
chmod +x "$root/tarnkappe"
(cd "$stage" && echo 'demo@example.org' | ./tarnkappe/tarnkappe redact | grep -F '[EMAIL]')
tar -C "$stage" -czf "target/tarnkappe-$platform.tar.gz" tarnkappe
