"""POST /check/image: one reported image -> the response in SPEC-msg-check.

The image stays in memory: neither it nor its text is saved or logged.
"""

from __future__ import annotations

import io
import threading

import cv2
import numpy as np
from PIL import Image, ImageOps

from msg_check import ocr, text
from msg_check.links import blocklist, check_link, find_links, is_link
from msg_check.qr import find_codes, parse_vietqr

ALERT_AT = 75  # same threshold as calls
MAX_PIXELS = 25_000_000
_lock = threading.Lock()  # one image at a time: OCR already uses every CPU core


class ImageError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


def warm_up() -> None:
    """Load the models now, so the first image isn't the slow one."""
    with _lock:
        ocr.reader(), text.model(), blocklist()


def open_image(data: bytes) -> np.ndarray:
    """PNG or JPEG bytes -> BGR pixels, turned the way the phone was held."""
    try:
        img = Image.open(io.BytesIO(data), formats=("PNG", "JPEG"))  # reads only the header
        if img.width * img.height > MAX_PIXELS:
            raise ImageError(413, "image over 25 megapixels")
        rgba = ImageOps.exif_transpose(img).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise ImageError(415, "not a PNG or JPEG image") from e
    # transparent parts show as white, as in an image viewer
    rgb = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    return cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)


def check_image(data: bytes) -> dict:
    image = open_image(data)
    with _lock:
        codes = find_codes(image)
        for _, corners in codes:  # so OCR doesn't read letters into the QR pattern
            cv2.fillConvexPoly(image, corners.astype(np.int32), (255, 255, 255))
        message, clf = ocr.read_text(image), text.model()
        qr_codes = [check_code(content, clf) for content, _ in codes]
        scored = message and clf and not text.is_english(message)
        risk, reasons = text.score(message, clf) if scored else (None, [])
    links = [check_link(u) for u in find_links(message or "")]
    return {
        "alert": (risk or 0) >= ALERT_AT or any(x["alert"] for x in qr_codes + links),
        "qr_codes": qr_codes,
        "text": message,
        "text_risk": risk,
        "reasons": reasons,
        "asks": bool(message) and text.asks(message),
        "links": links,
    }


def check_code(data: str, clf) -> dict:
    vietqr = parse_vietqr(data)
    link = check_link(data) if vietqr is None and is_link(data) else None
    flags = []
    if vietqr and not vietqr["checksum_ok"]:
        message = "The checksum is wrong: this payment code was edited by hand."
        flags.append({"code": "vietqr_bad_checksum", "message": message, "alert": True})
    if vietqr and vietqr["note"] and clf and text.score(vietqr["note"], clf)[0] >= ALERT_AT:
        # never alerts alone: on notes of a few words the classifier is often wrong
        message = "The transfer note reads like a scam."
        flags.append({"code": "scam_text", "message": message, "alert": False})
    return {
        "type": "vietqr" if vietqr else "link" if link else "other",
        "data": data,
        "link": link,
        "vietqr": vietqr,
        "flags": flags,
        "alert": any(f["alert"] for f in flags) or bool(link and link["alert"]),
    }
