import cv2
import numpy as np

from msg_check.evaluate import APP_MAX_BYTES, Case, fit, load, report

PNG = cv2.imencode(".png", np.full((40, 40, 3), 255, np.uint8))[1].tobytes()


def result(alert: bool, risk: int | None = None, *codes: str) -> dict:
    qr = [{"data": c, "link": None, "flags": []} for c in codes]
    return {"alert": alert, "qr_codes": qr, "text_risk": risk, "links": [], "reasons": []}


def test_report_counts_and_lists_the_misses():
    link = {"url": "x", "flags": [{"code": "brand_mismatch"}]}
    missed_qr = result(False, None, "http://a.example")
    missed_qr["qr_codes"][0]["link"] = link
    out = report([
        (Case("m-001", True, "message", b""), result(True, 90), 3.0),
        (Case("m-002", True, "message", b""), result(False, 40), 3.0),
        (Case("m-003", False, "message", b""), result(True, 81), 5.0),
        (Case("q-001", True, "qr", b"", "http://a.example"), missed_qr, 1.0),
        (Case("q-002", False, "qr", b"", "WIFI:x"), result(False), 1.0),
    ])  # fmt: skip
    counts, unread, missed, alarms = out.split("\n\n")
    assert counts.splitlines() == [
        "QR codes read:  1 of 2",
        "Scams alerted:  1 of 2 messages, 0 of 1 QR images",
        "False alarms:   1 of 1 messages, 0 of 1 QR images",
        "Time per image: 3.0 s median, 5.0 s slowest",
    ]
    assert "q-002" in unread and "q-001" not in unread
    assert "m-002" in missed and "q-001" in missed and "brand_mismatch" in missed
    assert "m-003" in alarms and "m-001" not in out.split("\n\n", 1)[1]


def test_load_reads_a_good_folder(tmp_path):
    (tmp_path / "labels.csv").write_text(
        "id,label,kind,app\nm-001,scam,message,zalo\nq-001,normal,qr,\n", "utf-8-sig"
    )
    (tmp_path / "m-001.JPG").write_bytes(PNG)  # the bytes decide, not the name
    (tmp_path / "q-001.png").write_bytes(PNG)
    (tmp_path / "q-001.txt").write_text("https://a.example\n", "utf-8-sig")
    cases, problems = load(tmp_path)
    assert problems == []
    assert [(c.id, c.scam, c.kind, c.code) for c in cases] == [
        ("m-001", True, "message", None),
        ("q-001", False, "qr", "https://a.example"),
    ]


def test_load_names_every_problem(tmp_path):
    rows = ["m-001,scam,message,", "m-001,scam,message,", "m-002,fake,message,"]
    rows += ["m-003,scam,message,", "q-001,scam,qr,", "m-004,scam,message,"]
    (tmp_path / "labels.csv").write_text("\n".join(["id,label,kind,app", *rows]), "utf-8")
    for name in ("m-001.png", "m-002.png", "q-001.png", "extra.png"):
        (tmp_path / name).write_bytes(PNG)
    (tmp_path / "m-004.png").write_bytes(b"heic")
    problems = "\n".join(load(tmp_path)[1])
    for part in (
        "m-001: listed 2 times",
        "m-002: label must be",
        "m-003: needs exactly one",
        "q-001: needs q-001.txt",
        "m-004.png: the app would reject it",
        "extra.png: not in labels.csv",
    ):
        assert part in problems
    (tmp_path / "labels.csv").write_text("id;label;kind;app\nm-001;scam;message;", "utf-8")
    assert "with commas" in load(tmp_path)[1][0]
    assert "no labels.csv" in load(tmp_path / "nowhere")[1][0]


def test_big_photos_are_shrunk_like_in_the_app():
    noise = np.random.default_rng(0).integers(0, 256, (2000, 3000, 3), np.uint8)
    photo = cv2.imencode(".png", noise)[1].tobytes()
    assert len(photo) > APP_MAX_BYTES
    small = cv2.imdecode(np.frombuffer(fit(photo), np.uint8), cv2.IMREAD_COLOR)
    assert small.shape == (1600, 2400, 3)
    assert fit(PNG) is PNG
    wide = cv2.imencode(".png", np.zeros((5000, 6000), np.uint8))[1].tobytes()
    assert len(wide) < APP_MAX_BYTES  # few bytes, but over the server's 25 megapixels
    small = cv2.imdecode(np.frombuffer(fit(wide), np.uint8), cv2.IMREAD_COLOR)
    assert small.shape == (2000, 2400, 3)
