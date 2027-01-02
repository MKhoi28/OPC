import json
import re

import pytest

from msg_check.ocr import join_lines
from msg_check.text import (
    OWN,
    asks,
    is_english,
    load_comments,
    load_conversations,
    load_messages,
    load_sms,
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
    assert risk >= 75 > calm  # the alert line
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


def test_our_messages_cover_both_labels():
    for path in OWN:
        labels = [scam for _, scam in load_messages(path)]
        assert labels.count(True) >= 30 and labels.count(False) >= 30


def test_load_sms_puts_numbers_back(tmp_path):
    file = tmp_path / "sms.csv"
    lines = ["message,label", '"TK [BANK_ACC], +[MONEY] luc [TIME]",0', "Nop [X] ngay,1"]
    file.write_text("\n".join(lines), "utf-8-sig")
    rows = load_sms(file)
    assert [scam for _, scam in rows] == [False, True]
    assert re.fullmatch(r"TK \d{6}, \+\d{3}\.000d luc 1\d:3\d", rows[0][0])
    assert rows == load_sms(file)


def test_load_comments_makes_chats(tmp_path):
    file = tmp_path / "comments.csv"
    file.write_text("free_text,label_id\n" + "".join(f"c{i},0\n" for i in range(50)), "utf-8")
    rows = load_comments(file)
    assert sum(len(text.split()) for text, _ in rows) == 50
    assert all(1 <= len(text.split()) <= 10 and not scam for text, scam in rows)


def test_load_conversations(tmp_path):
    for i, label in enumerate(["scam", "normal"]):
        phrases = [{"speaker": ("caller", "callee")[k % 2], "text": f"câu {k}"} for k in range(20)]
        call = {"label": label, "phrases": phrases}
        (tmp_path / f"syn-{i}.json").write_text(json.dumps(call), "utf-8")
    rows = load_conversations(tmp_path)
    assert [scam for _, scam in rows] == [True] * 4 + [False] * 4
    assert 4 <= rows[0][0].count("câu") <= 14
    for text, scam in rows[1:4] + rows[5:]:  # live chat: only the other side's lines
        lines = [int(n) for n in text.replace("câu ", "").split()]
        assert (3 if scam else 1) <= len(lines) <= 10 and all(n % 2 == 0 for n in lines)
    assert rows == load_conversations(tmp_path)  # the same model at every start
    assert load_conversations(tmp_path / "missing") == []


def test_join_lines_restores_reading_order():
    def box(x, y, h=20):
        return [[x, y], [x + 50, y], [x + 50, y + h], [x, y + h]]

    boxes = [(box(200, 13), "thông tin"), (box(10, 60), "dòng hai"), (box(10, 10), "cập nhật")]
    assert join_lines(boxes) == "cập nhật thông tin\ndòng hai"
    assert join_lines([]) is None


@pytest.mark.parametrize("message, expected", [
    ("chồng ơi, chuyển em 10 triệu đi shopping i", True),
    ("cho t mượn 200k đi", True),
    ("ck giup minh 3tr vo stk nay", True),
    ("gửi mã OTP qua đây cho anh", True),
    ("Nhap ma OTP 3543 de dang nhap", False),  # a real one carries its code
    ("Quy khach vui long nap tien vao tai khoan", False),  # a company, not a person
    ("TK 0123 PS: -556.000d ND: chuyen tien QR", False),
    ("đừng gửi mã OTP cho ai", False),
    ("nhớ em quá, mấy ngày rùi ko gặp", False),
    ("500.000 đồng 2 cái váy", False),  # "dong 2" and "vay" only without accents
])  # fmt: skip
def test_asks(message, expected):
    assert asks(message) is expected
