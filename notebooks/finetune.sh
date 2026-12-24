#!/usr/bin/env bash
# Fine-tune the speech model on a Kaggle GPU (SPEC-sprint-dec25 B3): real conversations from
# YouTube, then LoRA training, then the WER reports. About 9 h (5 h of it training); a session ends at 12 h.
#
# Locally: commit, then python notebooks/bundle.py -> data/kaggle/opc-t10.zip.
# Kaggle: a notebook with GPU T4 and internet on, and attached: that bundle, the T10 render output
# (synthetic calls), data/real (VietMed) and the training output holding s1/best.pt.
# PhoWhisper is gated: accept its terms on huggingface.co/vinai/PhoWhisper-medium, store a read
# token as the Kaggle secret HF_TOKEN, and make this the first cell:
#   import os; from kaggle_secrets import UserSecretsClient
#   os.environ["HF_TOKEN"] = UserSecretsClient().get_secret("HF_TOKEN")
# Second cell, first as a timing run (about 30 min), then as the full run with "Save Version":
#   !bash $(find /kaggle/input -name finetune.sh) 200
#   !bash $(find /kaggle/input -name finetune.sh)
# If a run stops, attach its output and resume from it (HOURS counts the training of all runs):
#   !PREV=/kaggle/input/<that output> HOURS=5 bash $(find /kaggle/input -name finetune.sh)
# Next: ASR=asr1 with train.sh, if asr1 passes rule 1 of the sprint spec.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the bundle: code/, scripts/, voices/
OUT=/kaggle/working
STEPS=${1:-}
RUN=${RUN:-asr1}

# everything a night can be lost to, before any long step
HEADS=$(find /kaggle/input -path '*/s1/best.pt' | head -1)
if [ -z "$HEADS" ]; then
  echo "no s1/best.pt under /kaggle/input: attach the training output (the WER reports need it)" >&2
  exit 1
fi
# not youtube/: a resumed run already has it in $OUT
DATA=$(find /kaggle/input -path '*/train/manifest.csv' -not -path '*/youtube/*' -printf '%h\n' \
  | xargs -r -n1 dirname | sort -u)
echo "datasets: $DATA"
for want in syn- vietmed-; do
  if [ -z "$(find $DATA -maxdepth 2 -path "*/train/$want*" -print -quit)" ]; then
    echo "no $want* training calls under /kaggle/input: attach that dataset" >&2
    exit 1
  fi
done
pip install -q soundfile jiwer peft
pip uninstall -y -q torchao  # unused, and peft refuses to run beside Kaggle's old version
python - << 'EOF_PY'
from huggingface_hub import hf_hub_download
try:
    hf_hub_download("vinai/PhoWhisper-medium", "config.json")
except Exception as e:
    raise SystemExit(f"can't download PhoWhisper: accept its terms and set HF_TOKEN ({e})")
EOF_PY
if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep libopencore_amrnb >/dev/null; then
  # as in datagen.sh: Kaggle's ffmpeg lacks AMR-NB
  curl -fsSL https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz \
    | tar -xJ -C /tmp
  export PATH=/tmp/ffmpeg-master-latest-linux64-gpl/bin:$PATH
fi

if [ -n "${PREV:-}" ]; then
  for d in youtube "$RUN"; do
    if [ -d "$PREV/$d" ]; then cp -rn "$PREV/$d" "$OUT"/; fi
  done
  chmod -R u+w "$OUT"  # inputs are read-only; training rewrites $RUN/last.pt
fi

cd "$ROOT/code"  # python -m finds the packages here, nothing to install
if [ -n "$STEPS" ]; then
  RUN=$RUN-timing  # its own folder: the full run must not resume from a shortened schedule
  python -m data_gen.youtube --out "$OUT/youtube" --videos 20
else
  python -m data_gen.youtube --out "$OUT/youtube"
fi
# shellcheck disable=SC2086  # one argument per dataset root
python -m scam_model.finetune --data $DATA "$OUT/youtube" --out "$OUT/$RUN" \
  ${STEPS:+--steps "$STEPS"} --hours "${HOURS:-5}"

if [ -z "$STEPS" ]; then
  # evaluate.py needs heads to run; s1's don't fit this speech model, so read only the WER column
  cp "$HEADS" "$OUT/$RUN/heads-for-wer.pt"
  # shellcheck disable=SC2086
  python -m scam_model.evaluate --ckpt "$OUT/$RUN/heads-for-wer.pt" --data $DATA --split val \
    --report "$OUT/$RUN/report-wer-val.md"
fi
ls -la "$OUT/$RUN"
