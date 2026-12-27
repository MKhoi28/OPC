import json

import pytest

from msg_check.ocr import join_lines
from msg_check.text import (
    OFFICIAL,
    is_english,
    load_conversations,
    load_messages,
    plain,
    score,
    train,
)

SCAM = ["chuyển tiền ngay vào tài khoản an toàn", "đọc mã OTP cho em để mở khóa tài khoản",
        "bạn trúng thưởng, nộp phí để nhận giải", "tài khoản bị khóa, xác thực ngay"]  # fmt: skip
NORMAL = ["tối nay ăn cơm nhà nhé", "mai họp lúc tám giờ ở phòng B4",
          "con đi học về rồi mẹ ơi", "shipper để hàng ở cổng giúp em"]  # fmt: skip


@pytest.fixture(scope="module")
def clf():
    return train([(t, True) for t in SCAM] + [(t, False) for t in NORMAL], min_df=1)


def test_scores_and_reasons(clf):
    risk, reasons = score("chào anh, tài khoản bị khóa, xác thực ngay nhé", clf)
    calm, _ = score("mai mẹ ăn cơm ở nhà", clf)
    assert risk > 50 > calm
    assert 1 <= len(reasons) <= 3
    assert reasons == sorted(reasons, key=lambda r: -r["score"])
    assert any("khóa" in r["phrase"] for r in reasons)


def test_accents_do_not_matter(clf):
    text = "Tài khoản bị KHÓA, đọc mã ngay"
    assert plain(text) == "tai khoan bi khoa, doc ma ngay"
    assert score(text, clf)[0] == score(plain(text), clf)[0]


def test_only_english_is_left_unscored():
    assert is_english("Send us the OTP code from your bank now to stop the report.")
    assert is_english("Dear Minh Anh, you have been selected. Đặng Office")
    for text in [*SCAM, *NORMAL]:
        assert not is_english(text) and not is_english(plain(text))
    assert not is_english("The tin dung cua ban bi khoa, lien he hotline de mo the")
    assert not is_english("Shop gửi bạn link order nha, sale off for you only today")
    assert not is_english("")


def test_one_word(clf):
    assert score("khóa", clf)[0] >= 0


def test_load_messages_drops_repeats(tmp_path):
    file = tmp_path / "d.txt"
    lines = ["__label__scam Nộp phí", "__label__scam nop phi", "__label__normal chào", ""]
    file.write_text("\n".join(lines), "utf-8")
    assert load_messages(file) == [("Nộp phí", True), ("chào", False)]


def test_official_messages_cover_both_labels():
    labels = [scam for _, scam in load_messages(OFFICIAL)]
    assert labels.count(True) == labels.count(False) == 36


def test_load_conversations(tmp_path):
    for i, label in enumerate(["scam", "normal"]):
        call = {"label": label, "phrases": [{"text": f"câu {k}"} for k in range(20)]}
        (tmp_path / f"syn-{i}.json").write_text(json.dumps(call), "utf-8")
    rows = load_conversations(tmp_path)
    assert [scam for _, scam in rows] == [True, False]
    assert all(4 <= text.count("câu") <= 14 for text, _ in rows)
    assert rows == load_conversations(tmp_path)  # the same model at every start
    assert load_conversations(tmp_path / "missing") == []


def test_join_lines_restores_reading_order():
    def box(x, y, h=20):
        return [[x, y], [x + 50, y], [x + 50, y + h], [x, y + h]]

    boxes = [(box(200, 13), "thông tin"), (box(10, 60), "dòng hai"), (box(10, 10), "cập nhật")]
    assert join_lines(boxes) == "cập nhật thông tin\ndòng hai"
    assert join_lines([]) is None
