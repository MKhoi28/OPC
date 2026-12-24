"""Message text from a screenshot, on the CPU: the GPU serves calls (SPEC-msg-check)."""

from __future__ import annotations

from functools import cache

import numpy as np


@cache
def reader():
    import easyocr  # slow import (torch)

    return easyocr.Reader(["vi", "en"], gpu=False, verbose=False)


def read_text(image: np.ndarray) -> str | None:
    """The text in reading order, one line per line on screen; None if there is none."""
    return join_lines([(box, text) for box, text, _ in reader().readtext(image)])


def join_lines(boxes: list[tuple[list, str]]) -> str | None:
    """EasyOCR returns word groups in no fixed order: put those at the same height on one line."""
    lines: list[tuple[float, list[tuple[float, str]]]] = []  # (middle of the line, its words)
    for box, text in sorted(boxes, key=lambda b: sum(p[1] for p in b[0])):
        ys = [p[1] for p in box]
        middle = sum(ys) / 4
        if lines and middle - lines[-1][0] < (max(ys) - min(ys)) / 2:
            lines[-1][1].append((box[0][0], text))
        else:
            lines.append((middle, [(box[0][0], text)]))
    return "\n".join(" ".join(t for _, t in sorted(words)) for _, words in lines).strip() or None
