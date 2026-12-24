import cv2
import numpy as np
import pytest

from msg_check.qr import checksum, find_codes, parse_vietqr


def tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def vietqr(amount: str = "500000", note: str = "tien nha", name: str = "", bank="970436") -> str:
    to = tlv("00", "A000000727") + tlv("01", tlv("00", bank) + tlv("01", "0123456789"))
    data = tlv("00", "01") + tlv("01", "12") + tlv("38", to + tlv("02", "QRIBFTTA"))
    data += tlv("53", "704") + (tlv("54", amount) if amount else "") + tlv("58", "VN")
    data += (tlv("59", name) if name else "") + (tlv("62", tlv("08", note)) if note else "")
    return data + "6304" + checksum(data + "6304")


def picture(*contents: str) -> np.ndarray:
    """The codes one above the other on a white page."""
    tiles = []
    for text in contents:
        code = cv2.QRCodeEncoder.create().encode(text)
        code = cv2.resize(code, (400, 400), interpolation=cv2.INTER_NEAREST)
        tiles.append(cv2.copyMakeBorder(code, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255))
    return cv2.cvtColor(np.vstack(tiles), cv2.COLOR_GRAY2BGR)


def test_reads_every_code_top_to_bottom():
    contents = ["https://bit.ly/3xYzAbc", vietqr(), "WIFI:S:home;T:WPA;P:12345678;;"]
    assert [text for text, _ in find_codes(picture(*contents))] == contents
    assert find_codes(np.full((300, 300, 3), 255, np.uint8)) == []


def test_reads_a_skewed_blurry_photo():
    page = picture(vietqr())
    h, w = page.shape[:2]
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    seen = np.float32([[120, 90], [w + 60, 130], [w + 20, h + 100], [80, h + 40]])
    turn = cv2.getPerspectiveTransform(corners, seen)
    photo = cv2.warpPerspective(page, turn, (w + 200, h + 200), borderValue=(120, 120, 120))
    photo = cv2.GaussianBlur(photo, (0, 0), 1.5)
    assert [text for text, _ in find_codes(photo)] == [vietqr()]


def test_crc_check_value():
    assert checksum("123456789") == "29B1"  # the published value for CRC-16/CCITT-FALSE


def test_parses_a_payment():
    assert parse_vietqr(vietqr(name="NGUYEN VAN A")) == {
        "bank": "Vietcombank", "bin": "970436", "account": "0123456789", "name": "NGUYEN VAN A",
        "amount": 500000, "currency": "VND", "note": "tien nha", "checksum_ok": True,
    }  # fmt: skip


def test_missing_and_odd_fields():
    empty = parse_vietqr(vietqr(amount="", note="", bank="000000"))
    assert (empty["amount"], empty["note"], empty["name"], empty["bank"]) == (None, None, None, "?")
    assert parse_vietqr(vietqr(amount="9000.50"))["amount"] == 9000
    assert parse_vietqr(vietqr(amount="1e9"))["amount"] is None


def test_an_edited_amount_breaks_the_checksum():
    edited = vietqr(amount="500000").replace("500000", "900000")
    assert parse_vietqr(edited)["checksum_ok"] is False
    assert parse_vietqr(edited)["amount"] == 900000


@pytest.mark.parametrize("data", ["", "hello", "https://a.example", "0002", "000201", "00020138"])
def test_not_vietqr(data):
    assert parse_vietqr(data) is None
