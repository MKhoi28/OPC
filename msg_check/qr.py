"""Find QR codes in an image and read VietQR payment codes (SPEC-msg-check)."""

from __future__ import annotations

import binascii
import re

import cv2
import numpy as np

NAPAS = "A000000727"  # the VietQR application ID inside field 38
# bank codes from https://api.vietqr.io/v2/banks (2026-12-22)
BANKS = {
    "970415": "VietinBank", "970436": "Vietcombank", "970418": "BIDV", "970405": "Agribank",
    "970448": "OCB", "970422": "MBBank", "970407": "Techcombank", "970416": "ACB",
    "970432": "VPBank", "970423": "TPBank", "970403": "Sacombank", "970437": "HDBank",
    "970454": "VietCapitalBank", "970429": "SCB", "970441": "VIB", "970443": "SHB",
    "970431": "Eximbank", "970426": "MSB", "546034": "CAKE", "546035": "Ubank",
    "971005": "ViettelMoney", "963388": "Timo", "971011": "VNPTMoney", "970400": "SaigonBank",
    "970409": "BacABank", "970412": "PVcomBank", "971025": "MoMo", "970414": "MBV",
    "970419": "NCB", "970424": "ShinhanBank", "970425": "ABBANK", "970427": "VietABank",
    "970428": "NamABank", "970430": "PGBank", "970433": "VietBank", "970438": "BaoVietBank",
    "970440": "SeABank", "970446": "COOPBANK", "970449": "LPBank", "970452": "KienLongBank",
    "971101": "ZaloPay", "999888": "VBSP", "970434": "IndovinaBank", "970444": "CBBank",
    "422589": "CIMB", "970406": "Vikki", "970408": "GPBank", "970442": "HongLeong",
    "458761": "HSBC", "970439": "PublicBank", "970410": "StandardChartered",
    "970458": "UnitedOverseas", "970421": "VRB", "970457": "Woori",
}  # fmt: skip


def find_codes(image: np.ndarray) -> list[tuple[str, np.ndarray]]:
    """(content, corners) of every QR code in a BGR image, top to bottom.

    Two detectors, because each one misses skewed or blurred photos that the other reads.
    """
    found: dict[str, np.ndarray] = {}
    for detector in (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector()):
        try:
            _, texts, corners, _ = detector.detectAndDecodeMulti(image)
        except (cv2.error, UnicodeDecodeError):  # odd shapes, or content that isn't text
            continue
        for text, box in zip(texts, corners if corners is not None else [], strict=False):
            if text:  # "" = seen but not readable
                found.setdefault(text, box)
    return sorted(found.items(), key=lambda c: (c[1][:, 1].min(), c[1][:, 0].min()))


def fields(data: str) -> dict[str, str] | None:
    """Split EMVCo tag-length-value data; None if the lengths don't add up."""
    out, i = {}, 0
    while i < len(data):
        tag, size = data[i : i + 2], data[i + 2 : i + 4]
        if not re.fullmatch(r"[0-9]{2}", size) or i + 4 + int(size) > len(data):
            return None
        out[tag] = data[i + 4 : i + 4 + int(size)]
        i += 4 + int(size)
    return out


def checksum(data: str) -> str:
    return f"{binascii.crc_hqx(data.encode(), 0xFFFF):04X}"  # CRC-16/CCITT-FALSE


def parse_vietqr(data: str) -> dict | None:
    """The transfer a VietQR code asks for, or None if it isn't one."""
    top = fields(data)
    account = fields(top.get("38", "")) if top else None
    if not account or account.get("00") != NAPAS:
        return None
    to = fields(account.get("01", "")) or {}
    amount = top.get("54", "")
    return {
        "bank": BANKS.get(to.get("00", ""), "?"),
        "bin": to.get("00", ""),
        "account": to.get("01", ""),
        "name": top.get("59") or None,
        "amount": int(amount.split(".")[0]) if re.fullmatch(r"[0-9]+(\.[0-9]*)?", amount) else None,
        "currency": {"704": "VND"}.get(top.get("53", ""), top.get("53", "")),
        "note": (fields(top.get("62", "")) or {}).get("08") or None,
        # the checksum covers everything before its own four characters
        "checksum_ok": data[-8:-4] == "6304" and checksum(data[:-4]) == data[-4:].upper(),
    }
