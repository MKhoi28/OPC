import struct

import pytest

from msg_check import phone
from msg_check.phone import analyze, codes, fnv, links_file, model_file
from msg_check.text import train

SCAM = ["tài khoản bị khóa, đọc mã OTP cho em để mở khóa ngay hôm nay", 
        "nộp phí để nhận thưởng nha chị"]  # fmt: skip
NORMAL = ["tối nay ăn cơm nhà nhé, mẹ nấu canh chua cá lóc", "mai họp lúc tám giờ ở phòng B4 nha"]


@pytest.fixture(scope="module")
def clf():
    return train([(t, True) for t in SCAM] + [(t, False) for t in NORMAL], min_df=1)


def test_a_chat_is_scored_as_one_text(clf):
    r = analyze(["em chào chị", "tài khoản bị khóa", "đọc mã OTP cho em để mở khóa"], clf)
    assert r["alert"] and r["risk"] >= 75 and r["reasons"]


def test_few_words_and_english_get_no_score(clf):
    assert analyze(["tài khoản bị khóa", "đọc mã OTP"], clf)["risk"] == 0  # 7 words
    english = "Send us the OTP code from your bank now to stop the report."
    assert analyze([english], clf)["risk"] == 0
    assert analyze([], clf) == {
        "risk": 0, "alert": False, "asks": False, "reasons": [], "links": [],
    }  # fmt: skip


def test_a_dangerous_link_alerts_without_a_score(clf):
    r = analyze(["cài app này nha", "https://files.example/VNeID.apk"], clf)
    assert (r["risk"], r["alert"]) == (0, True)
    assert not analyze(["xem bit.ly/3xYzAbc"], clf)["alert"]


def test_asking_for_money_is_marked_but_does_not_alert(clf):
    r = analyze(["tối nay ăn cơm nhà nhé", "cho mẹ mượn 500k"], clf)
    assert r["asks"] and not r["alert"]


def test_model_file(clf):
    data = model_file(clf)
    n, bias = struct.unpack(">id", data[:12])
    assert n == len(clf[0].vocabulary_) and len(data) == 12 + 16 * n
    assert bias == pytest.approx(clf[-1].intercept_[0])
    keys = struct.unpack(f">{n}q", data[12 : 12 + 8 * n])
    assert list(keys) == sorted(keys)
    assert fnv("a") == 0xAF63DC4C8601EC8C  # the published FNV-1a value


def test_links_file_has_every_table():
    rows = [line.split("\t") for line in links_file().splitlines()]
    tables = {"in_text", "app_file", "english", "shortener", "brand", "bank", "blocked"}
    tables |= {"money", "code", "has_code", "company"}
    assert {r[0] for r in rows} == tables
    assert ["brand", "vietcombank", "vietcombank.com.vn"] in rows
    assert ["bank", "970436", "Vietcombank"] in rows
    assert not any(c in x for r in rows[:6] for x in r for c in (r"\w", r"\b"))
    assert phone.MIN_WORDS == 8  # also written in MessageAnalyzer.kt


def test_codes_cover_good_edited_and_other_ones():
    rows = [line.split("\t") for line in codes().splitlines()]
    assert {r[-1] for r in rows if len(r) > 1} == {"True", "False"}
    assert sum(len(r) == 1 for r in rows) >= 6
    assert ["970436", "0123456789", "NGUYEN VAN A", "9000", "VND", "tien nha", "True"] in [
        r[1:] for r in rows
    ]
