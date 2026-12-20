#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv target/pack
target/pack/bin/python -m pip install --only-binary=:all: numpy==2.3.5 onnxruntime==1.24.4
target/pack/bin/python export.py target/model
# Keep a single explicit load path for ONNX Runtime on both platforms.
case "$(uname -s)" in
  Linux) lib=(target/pack/lib/python*/site-packages/onnxruntime/capi/libonnxruntime.so.*) ;;
  Darwin) lib=(target/pack/lib/python*/site-packages/onnxruntime/capi/libonnxruntime.*.dylib) ;;
  *) echo 'Unsupported operating system' >&2; exit 1 ;;
esac
cp "${lib[0]}" target/model/libonnxruntime.so
cargo build --release --locked
export ORT_DYLIB_PATH="$PWD/target/model/libonnxruntime.so"
echo 'Contact us at demo@example.org' | target/release/tarnkappe redact | grep -F '[EMAIL]'
cargo test --release --locked
python3 smoke.py
