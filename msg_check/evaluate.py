"""Score the image check on our own test images: python -m msg_check.evaluate samples/messages

The folder holds labels.csv (id,label,kind,app), one <id>.png or <id>.jpg per row, and for each QR
image <id>.txt with the exact content of its code. These images are never used for training.
"""

from __future__ import annotations

import argparse
import csv
import io
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from msg_check import text
from msg_check.check import MAX_PIXELS, ImageError, check_image, open_image, warm_up

APP_MAX_BYTES = 5 * 1024 * 1024
APP_MAX_SIDE = 2400


@dataclass
class Case:
    id: str
    scam: bool
    kind: str  # message | qr
    image: bytes
    code: str | None = None  # what the QR code really contains


def fit(data: bytes) -> bytes:
    """The app shrinks big photos before it sends them (fit() in shared/api.ts)."""
    image = Image.open(io.BytesIO(data))  # reads only the header
    if len(data) <= APP_MAX_BYTES and image.width * image.height <= MAX_PIXELS:
        return data
    image = ImageOps.exif_transpose(image)
    image.thumbnail((APP_MAX_SIDE, APP_MAX_SIDE))
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def load(folder: Path) -> tuple[list[Case], list[str]]:
    """(cases, problems). Every problem is listed: a skipped image would change the score."""
    if not (folder / "labels.csv").exists():
        return [], [f"{folder}: no labels.csv in this folder"]
    with open(folder / "labels.csv", encoding="utf-8-sig", newline="") as f:  # Excel adds a BOM
        reader = csv.DictReader(f, restval="")
        if not {"id", "label", "kind"} <= set(reader.fieldnames or ()):
            return [], ["labels.csv: the first line must be id,label,kind,app (with commas)"]
        rows = [{k: r[k].strip() for k in ("id", "label", "kind")} for r in reader]
    images = [p for p in folder.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")]
    ids = Counter(r["id"] for r in rows)
    problems = [f"{i}: listed {n} times in labels.csv" for i, n in ids.items() if n > 1]
    problems += [f"{p.name}: not in labels.csv" for p in images if p.stem not in ids]

    cases = []
    for r in rows:
        if r["label"] not in ("scam", "normal") or r["kind"] not in ("message", "qr"):
            problems.append(f"{r['id']}: label must be scam or normal, kind must be message or qr")
            continue
        files = [p for p in images if p.stem == r["id"]]
        if len(files) != 1:
            problems.append(f"{r['id']}: needs exactly one PNG or JPEG file, found {len(files)}")
            continue
        case = Case(r["id"], r["label"] == "scam", r["kind"], b"")
        try:
            case.image = fit(files[0].read_bytes())
            open_image(case.image)
        except (ImageError, OSError) as e:
            problems.append(f"{files[0].name}: the app would reject it: {e}")
        if case.kind == "qr":
            try:
                case.code = (folder / f"{case.id}.txt").read_text(encoding="utf-8-sig").strip()
            except (FileNotFoundError, UnicodeDecodeError):
                problems.append(f"{case.id}: needs {case.id}.txt (UTF-8) with its code's content")
        cases.append(case)
    return cases, problems


def code_read(case: Case, result: dict) -> bool:
    return case.code in [q["data"].strip() for q in result["qr_codes"]]


def line(case: Case, result: dict) -> str:
    """One image: what we expected, what the app says, and why."""
    links = result["links"] + [q["link"] for q in result["qr_codes"] if q["link"]]
    flags = [f["code"] for x in result["qr_codes"] + links for f in x["flags"]]
    parts = ["ALERT" if result["alert"] else "quiet", f"text risk {result['text_risk']}"]
    if case.kind == "qr":
        parts.insert(1, "code read" if code_read(case, result) else "code NOT read")
    if flags:
        parts.append("flags: " + ", ".join(dict.fromkeys(flags)))
    if result["reasons"]:
        parts.append("because of: " + " | ".join(r["phrase"] for r in result["reasons"]))
    return f"{case.id} ({'scam' if case.scam else 'normal'} {case.kind}): " + "; ".join(parts)


def report(results: list[tuple[Case, dict, float]]) -> str:
    def alerted(scam: bool) -> str:
        counts = []
        for kind, name in (("message", "messages"), ("qr", "QR images")):
            hits = [r["alert"] for c, r, _ in results if c.kind == kind and c.scam == scam]
            counts.append(f"{sum(hits)} of {len(hits)} {name}")
        return ", ".join(counts)

    read = [code_read(c, r) for c, r, _ in results if c.kind == "qr"]
    seconds = [s for _, _, s in results]
    out = [
        f"QR codes read:  {sum(read)} of {len(read)}",
        f"Scams alerted:  {alerted(True)}",
        f"False alarms:   {alerted(False)}",
        f"Time per image: {statistics.median(seconds):.1f} s median, {max(seconds):.1f} s slowest",
    ]
    for title, wrong in (
        ("QR codes not read", lambda c, r: c.kind == "qr" and not code_read(c, r)),
        ("Missed scams", lambda c, r: c.scam and not r["alert"]),
        ("False alarms", lambda c, r: not c.scam and r["alert"]),
    ):
        lines = [f"  {line(c, r)}" for c, r, _ in results if wrong(c, r)]
        out += ["", f"{title}:", *(lines or ["  none"])]
    return "\n".join(out)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Vietnamese phrases; Windows pipes use cp1252
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    cases, problems = load(ap.parse_args().folder)
    if text.model() is None:
        problems.append(f"{text.DATASET} is missing: without it no message text is scored")
    if problems or not cases:
        sys.exit("Fix these first, nothing was scored:\n" + "\n".join(problems or ["no images"]))

    warm_up()  # so the first image's time doesn't include loading the models
    results = []
    for i, case in enumerate(cases, 1):
        start = time.perf_counter()
        result = check_image(case.image)
        results.append((case, result, time.perf_counter() - start))
        print(f"{i}/{len(cases)} {line(case, result)}", flush=True)
    print("\n" + report(results))


if __name__ == "__main__":
    main()
