"""Bundle T10's Kaggle input: data/kaggle/opc-t10.zip = code/ (git HEAD), scripts/, voices/.

    python notebooks/bundle.py

Commit first: the code comes from HEAD, so Kaggle runs a known commit. Upload the zip as a private
Kaggle Dataset and run notebooks/datagen.sh there.
"""

from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

OUT = Path("data/kaggle/opc-t10.zip")
CODE = ["data_gen", "scam_model", "live_app", "msg_check", "notebooks", "pyproject.toml"]
DATA = [  # (local folder, folder in the zip, files)
    ("data/scripts", "scripts", "syn-*.json"),
    ("data/voices", "voices", "*.wav"),  # voices/t3/ (T3's pair) stays out
    ("data/voices", "voices", "voices.tsv"),
    ("data", "code/data", "scamtext_dataset.txt"),  # msg_check trains on these two at startup
    ("data/scripts", "code/data/scripts", "syn-*.json"),
]


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    archive = git("archive", "--format=zip", "--prefix=code/", "-o", str(OUT), "HEAD")
    if archive.returncode:
        raise SystemExit(archive.stderr)
    counts = {}
    with zipfile.ZipFile(OUT, "a", zipfile.ZIP_DEFLATED) as z:
        for src, dst, pattern in DATA:
            files = sorted(Path(src).glob(pattern))
            for p in files:
                z.write(p, f"{dst}/{p.name}")
            counts[f"{dst}/{pattern}"] = len(files)
    head = git("rev-parse", "--short", "HEAD").stdout.strip()
    print(f"{OUT} ({OUT.stat().st_size / 1e6:.0f} MB): code at {head}, {counts}")
    if git("status", "--porcelain", "--", *CODE).stdout:  # also catches new, untracked files
        print("warning: uncommitted code changes are NOT in the bundle; commit and rerun")


if __name__ == "__main__":
    main()
