import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from live_app.server import create_app
from msg_check import check, ocr, text
from scam_model import StubDetector

ORIGIN = "http://localhost:1420"
EDITED = (  # SPEC-msg-check's example: the amount was changed after the code was made
    "00020101021238540010A00000072701240006970436011001234567890208QRIBFTTA"
    "5303704540790000005802VN62120808nop phat63047C40"
)
EMPTY = {"alert": False, "qr_codes": [], "text": None, "text_risk": None, "reasons": [],
         "asks": False, "links": []}  # fmt: skip


@pytest.fixture
def seen(monkeypatch):
    """A fake OCR: what it returns, and the picture it was given."""
    state = {"text": None, "image": None}

    def read_text(image):
        state["image"] = image
        return state["text"]

    rows = [("tai khoan bi khoa xac thuc ngay", True), ("toi nay an com nha", False)]
    clf = text.train(rows * 2, min_df=1)
    monkeypatch.setattr(ocr, "read_text", read_text)
    monkeypatch.setattr(text, "model", lambda: clf)
    return state


@pytest.fixture
def client():
    return TestClient(create_app(StubDetector(), token="t", origins=[ORIGIN]))


def png(content: str | None = None, ext: str = ".png") -> bytes:
    page = np.full((520, 520, 3), 255, np.uint8)
    if content:
        code = cv2.QRCodeEncoder.create().encode(content)
        code = cv2.resize(code, (400, 400), interpolation=cv2.INTER_NEAREST)
        page[60:460, 60:460] = code[:, :, None]
    return cv2.imencode(ext, page)[1].tobytes()


def post(client, body: bytes, token: str = "t", **kw):
    return client.post(f"/check/image?token={token}", content=body, **kw)


def test_edited_payment_code_alerts(client, seen):
    r = post(client, png(EDITED)).json()
    code = r["qr_codes"][0]
    assert r["alert"] and code["alert"] and code["type"] == "vietqr"
    assert code["vietqr"]["bank"] == "Vietcombank" and code["vietqr"]["amount"] == 9_000_000
    assert [f["code"] for f in code["flags"]] == ["vietqr_bad_checksum"]
    assert seen["image"][100:420, 100:420].min() == 255  # the code is wiped before OCR


def test_link_code_in_a_jpeg(client, seen):
    r = post(client, png("https://bit.ly/3xYzAbc", ".jpg")).json()
    assert not r["alert"] and r["qr_codes"][0]["type"] == "link"
    assert r["qr_codes"][0]["link"]["flags"][0]["code"] == "shortener"


def test_app_download_code_alerts_through_its_link(client, seen):
    r = post(client, png("https://files.example/VNeID.apk")).json()
    assert r["alert"] and r["qr_codes"][0]["alert"]


def test_message_text_is_scored_and_its_links_checked(client, seen):
    seen["text"] = "tai khoan bi khoa xac thuc ngay\nvietcombank-xacthuc.example"
    r = post(client, png()).json()
    assert r["text"] == seen["text"] and r["text_risk"] > 50 and r["reasons"]
    assert r["links"][0]["flags"][0]["code"] == "brand_mismatch"


def test_without_the_dataset_the_text_is_returned_unscored(client, seen, monkeypatch):
    monkeypatch.setattr(text, "model", lambda: None)
    seen["text"] = "xin chao"
    assert post(client, png()).json() == {**EMPTY, "text": "xin chao"}


def test_english_text_is_unscored_but_its_links_are_checked(client, seen):
    seen["text"] = "Confirm your account now or we will close it\nvietcombank-xacthuc.example"
    r = post(client, png()).json()
    assert r["text_risk"] is None and r["reasons"] == []
    assert r["links"][0]["flags"][0]["code"] == "brand_mismatch"


def test_empty_picture(client, seen):
    assert post(client, png()).json() == EMPTY


def test_rejections(client, seen, monkeypatch):
    assert post(client, png(), token="wrong").status_code == 401
    for junk in (b"", b"GIF89a....", b"\x89PNG\r\n\x1a\n broken", png()[:200]):
        r = post(client, junk)
        assert (r.status_code, r.json()["detail"]) == (415, "not a PNG or JPEG image")
    big = post(client, b"\0" * (5 * 1024 * 1024 + 1))
    assert (big.status_code, big.json()["detail"]) == (413, "image over 5 MiB")
    monkeypatch.setattr(check, "MAX_PIXELS", 1000)
    wide = post(client, png())
    assert (wide.status_code, wide.json()["detail"]) == (413, "image over 25 megapixels")


def test_browser_may_post_an_image(client):
    ask = {"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
           "Access-Control-Request-Headers": "content-type"}  # fmt: skip
    r = client.options("/check/image?token=t", headers=ask)
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ORIGIN
    bad = client.options("/check/image?token=t", headers={**ask, "Origin": "https://evil.example"})
    assert bad.status_code == 400


def test_documented(client):
    assert "/check/image" in client.get("/openapi.json").json()["paths"]
