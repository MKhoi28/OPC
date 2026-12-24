#!/usr/bin/env bash
# T17 on a Kaggle GPU: cache PhoWhisper-medium's outputs for every train call, then train the heads.
#
# Locally: commit, then python notebooks/bundle.py -> data/kaggle/opc-t10.zip (code at HEAD; the same
# bundle as T10). Kaggle: a notebook with that dataset and ONE T10 render output attached (later also
# data/roleplay as a dataset), GPU T4, internet on (the model comes from Hugging Face). One cell:
#   !bash $(find /kaggle/input -name train.sh) 100   # timing run: cache 100 calls, print the speed
#   !bash $(find /kaggle/input -name train.sh)       # full run: use "Save Version"
# The full run ends with T19's reports, s1/report-val.md and s1/report-test.md (the synthetic data
# only lives on Kaggle). Training already done? Resume from it: the evaluation is all that runs.
# If a run stops, or to add calls later (role-play), attach its output too and resume from it:
#   !PREV=/kaggle/input/<that output> bash $(find /kaggle/input -name train.sh)
# T26: a new training run on the same cache goes in its own folder RUN (default s1), with extra
# train.py flags in ARGS; calls of newly attached datasets (data/real) are cached first:
#   !PREV=/kaggle/input/<output with cache/> RUN=s2 bash $(find /kaggle/input -name train.sh)
#   !RUN=s2-words ARGS=--words-only bash $(find /kaggle/input -name train.sh)
# To train the heads for a fine-tuned speech model, attach finetune.sh's output and name its run:
#   !ASR=asr1 RUN=s4 bash $(find /kaggle/input -name train.sh)
# HF_TOKEN must be set (PhoWhisper is gated): see the first cell in finetune.sh.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the bundle: code/, scripts/, voices/
OUT=/kaggle/working
LIMIT=${1:-}
RUN=${RUN:-s1}
BACKBONE=
if [ -n "${ASR:-}" ]; then
  BACKBONE=$(find /kaggle/input -type d -path "*/$ASR/backbone" | head -1)
  if [ -z "$BACKBONE" ]; then
    echo "no $ASR/backbone under /kaggle/input: attach finetune.sh's output" >&2
    exit 1
  fi
fi

pip install -q soundfile jiwer
# every attached dataset root with a train split: synthetic/, and roleplay/ once it exists. Never
# youtube/ (finetune.sh's output): its calls would train as normal ones (T26)
DATA=$(find /kaggle/input -path '*/train/manifest.csv' -not -path '*/youtube/*' -printf '%h\n' \
  | xargs -r -n1 dirname | sort -u)
echo "datasets: $DATA"
if [ -n "${PREV:-}" ]; then
  for d in cache "$RUN"; do
    if [ -d "$PREV/$d" ]; then cp -rn "$PREV/$d" "$OUT"/; fi
  done
  chmod -R u+w "$OUT"  # inputs are read-only; training rewrites $RUN/last.pt
fi

cd "$ROOT/code"  # python -m finds scam_model here, nothing to install
# shellcheck disable=SC2086  # one argument per dataset root / per flag
python -m scam_model.train --data $DATA --cache "$OUT/cache" --out "$OUT/$RUN" ${ARGS:-} \
  ${BACKBONE:+--backbone "$BACKBONE"} ${LIMIT:+--limit "$LIMIT"}
if [ -n "$BACKBONE" ] && [ -z "$LIMIT" ]; then
  cp -r "$BACKBONE" "$OUT/$RUN/"  # Detector.load() takes the speech model from the run folder
fi
if [ -z "$LIMIT" ]; then
  for split in val test; do
    # shellcheck disable=SC2086
    python -m scam_model.evaluate --ckpt "$OUT/$RUN" --data $DATA --split $split \
      --report "$OUT/$RUN/report-$split.md"
  done
fi
ls -la "$OUT/$RUN" 2>/dev/null || true
