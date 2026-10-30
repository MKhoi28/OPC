#!/usr/bin/env bash
# T10 on a Kaggle GPU: render the scripts with the voice pool into /kaggle/working/synthetic.
#
# Locally: python notebooks/bundle.py -> data/kaggle/opc-t10.zip (code at HEAD, scripts, voices).
# Kaggle: upload that zip as a private Dataset; new notebook with it attached, GPU T4, internet
# on; then one cell:
#   !bash $(find /kaggle/input -name datagen.sh) 2   # test run: 2 calls + word labels to download
#   !bash $(find /kaggle/input -name datagen.sh)     # all calls: use "Save Version" (background)
# If a full run dies, attach its output and resume from it:
#   !PREV=/kaggle/input/<that output>/synthetic bash $(find /kaggle/input -name datagen.sh)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the bundle: code/, scripts/, voices/
OUT=/kaggle/working/synthetic
LIMIT=${1:-}

pip install -q "vieneu[cuda]"
pip uninstall -y -q torchvision  # T3: Kaggle's torchvision no longer matches vieneu's torch
if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep libopencore_amrnb >/dev/null; then
  # Kaggle's and Ubuntu's ffmpeg lack AMR-NB; BtbN's static Linux build has it (and Opus)
  curl -fsSL https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz \
    | tar -xJ -C /tmp
  export PATH=/tmp/ffmpeg-master-latest-linux64-gpl/bin:$PATH
fi
mkdir -p "$OUT"
if [ -n "${PREV:-}" ]; then cp -rn "$PREV"/. "$OUT"/ && chmod -R u+w "$OUT"; fi  # render may delete

cd "$ROOT/code"  # python -m finds data_gen here, nothing to install
python -m data_gen.render --scripts "$ROOT/scripts" --voices "$ROOT/voices" --out "$OUT" \
  ${LIMIT:+--limit "$LIMIT"}

if [ -n "$LIMIT" ]; then
  # Audacity labels for the ear check (File > Import > Labels): every word's start and end
  python - "$OUT" <<'EOF'
import json, pathlib, sys
for m in pathlib.Path(sys.argv[1]).glob("*/*/meta.json"):
    ws = [w for p in json.loads(m.read_text(encoding="utf-8"))["phrases"] for w in p["words"]]
    lines = [f"{w['start_s']:.3f}\t{w['end_s']:.3f}\t{w['w']}\n" for w in ws]
    (m.parent / "words.txt").write_text("".join(lines), encoding="utf-8")
EOF
  cd /kaggle/working && zip -qr synthetic-test.zip synthetic
  echo "Download /kaggle/working/synthetic-test.zip from the Output panel."
else
  python -m data_gen.check "$OUT" || echo "check found problems (listed above)"
fi
