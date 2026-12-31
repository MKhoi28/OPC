"""The phone checks messages by itself (SPEC-msg-guard): python -m msg_check.phone

Writes what MessageAnalyzer.kt loads, model.bin and links.tsv, and what its tests must reproduce:
cases.tsv, messages with this module's answers, and codes.tsv, the same for QR codes. The files
hold trained weights and dataset text, so they stay out of git.
"""

from __future__ import annotations

import random
import statistics
from pathlib import Path

import numpy as np

from msg_check import links, qr, text
from msg_check.check import ALERT_AT

OUT = Path(__file__).parents[1] / "pre-frontend" / "src-tauri" / "android" / "generated"
# the classifier guesses on a few words ("ok mai chuyển nha"), so shorter chats get no text score
MIN_WORDS = 8
FNV_START, FNV_PRIME = 0xCBF29CE484222325, 0x100000001B3


def analyze(messages: list[str], clf) -> dict:
    """One chat's latest messages, oldest first. The reference for MessageAnalyzer.kt."""
    # the joined text only: scoring each message too raised false alarms on normal chats from
    # 5% to 38% (2026-12-31)
    joined = "\n".join(messages)
    scored = len(joined.split()) >= MIN_WORDS and not text.is_english(joined)
    risk, reasons = text.score(joined, clf) if scored else (0, [])
    found = [links.check_link(u) for u in links.find_links(joined)]
    alert = risk >= ALERT_AT or any(x["alert"] for x in found)
    return {"risk": risk, "alert": alert, "reasons": reasons, "links": found}


def fnv(gram: str) -> int:
    """64-bit FNV-1a over the characters: the phone looks n-grams up by this number."""
    h = FNV_START
    for c in gram:
        h = (h ^ ord(c)) * FNV_PRIME % 2**64
    return h


def model_file(clf) -> bytes:
    """Big-endian: count, bias, then per n-gram its hashes (ascending), idf and coefficients."""
    tfidf, regression = clf[0], clf[-1]
    grams = tfidf.get_feature_names_out()
    keys = np.array([fnv(g) for g in grams], dtype=np.uint64).astype(np.int64)
    assert len(set(keys.tolist())) == len(grams), "two n-grams share a hash"
    order = np.argsort(keys)
    return b"".join([
        np.array([len(grams)], ">i4").tobytes(),
        regression.intercept_.astype(">f8").tobytes(),
        keys[order].astype(">i8").tobytes(),
        tfidf.idf_[order].astype(">f4").tobytes(),
        regression.coef_[0][order].astype(">f4").tobytes(),
    ])  # fmt: skip


def links_file() -> str:
    """links.py's tables and patterns, so that the rules are written down only once."""

    def java(pattern: str) -> str:  # Python's \w knows Vietnamese letters, Java's doesn't
        return pattern.replace(r"\w", r"[\p{L}\p{N}_]")

    rows = [
        ("in_text", java(links.IN_TEXT.pattern)),
        ("app_file", java(links.APP_FILE.pattern)),
        *(("english", w) for w in sorted(text.ENGLISH)),
        *(("shortener", h) for h in sorted(links.SHORTENERS)),
        *(("brand", key, *official) for key, (_, official) in links.BRANDS.items()),
        *(("bank", number, name) for number, name in qr.BANKS.items()),
        *(("blocked", h) for h in sorted(links.blocklist())),
    ]
    return "".join("\t".join(r) + "\n" for r in rows)


TRICKY = [
    ["Tài khoản bị khóa, xác thực ngay tại http://vietcombank-xacthuc.example/login nhé anh"],
    ["ok", "mai gặp nha"],
    ["cài app này nha", "https://files.example/VNeID.apk"],
    ["xem bit.ly/3xYzAbc.", "http://103.12.4.7/login", "https://vietcọmbank.com"],
    ["https://vietcombank.com.vn@evil.example/x", "dichvu-gov.vn", "https://dichvucong.gov.vn"],
    ["tai khoan bi khoa.Xac thuc ngay, 5.000.000 VND, a@gmail.com"],
    ["Send us the OTP code from your bank now to stop the report."],
    ["Chúc mừng 🎉🎉 bạn trúng thưởng ❤️ iPhone 17, nộp phí 500k để nhận giải nha 👍🏻"],
    ["http://[broken", "http:/ /acb-online.top", "   ", "ĐỌC MÃ OTP CHO EM ĐỂ MỞ KHÓA TÀI KHOẢN ạ"],
    [],
]


def cases(clf) -> str:
    """messages, then the answer: tab between fields, | inside a field, ␞ between messages."""
    rng = random.Random(0)
    lines = [t for t, _ in text.load_sms(text.DATASET / "sms_test.csv")]
    lines += [t for t, _ in text.load_comments(text.DATASET / "comments.csv")][:300]
    rng.shuffle(lines)
    chats, i = list(TRICKY), 0
    chats += [[t] for path in text.OWN for t, _ in text.load_messages(path)]
    chats.append([f"http://{h}/x" for h in rng.sample(sorted(links.blocklist()), 10)])
    while i < len(lines):
        n = rng.randint(1, 10)
        chats.append(lines[i : i + n])
        i += n
    rows = []
    for messages in chats:
        messages = [" ".join(m.split()) for m in messages]  # no tabs or line breaks in a TSV
        r = analyze(messages, clf)
        rows.append("\t".join([
            "␞".join(messages), str(r["risk"]), str(r["alert"]).lower(),
            "|".join(f"{x['score']}" for x in r["reasons"]),
            "|".join(" ".join([x["host"], *(f["code"] for f in x["flags"])]) for x in r["links"]),
        ]))  # fmt: skip
    return "\n".join(rows) + "\n"


def codes() -> str:
    """QR contents, then parse_vietqr's answer: tab between fields, "" for None."""

    def tlv(tag: str, value: str) -> str:
        return f"{tag}{len(value):02d}{value}"

    def payment(amount: str = "500000", note: str = "tien nha", name: str = "") -> str:
        to = tlv("00", qr.NAPAS) + tlv("01", tlv("00", "970436") + tlv("01", "0123456789"))
        data = tlv("00", "01") + tlv("38", to) + tlv("53", "704") + tlv("54", amount)
        data += tlv("59", name) + tlv("62", tlv("08", note)) + "6304"
        return data + qr.checksum(data)

    contents = [payment(), payment("", ""), payment("9000.50", name="NGUYEN VAN A"), payment("1e9")]
    contents += [payment(note="đặt cọc phòng"), payment().replace("500000", "900000")]
    contents += [payment()[:-4] + payment()[-4:].lower(), payment()[:-1], payment() + "00"]
    contents += ["hello", "https://a.example", "0002", "000201", "00020138", "00-1ab"]
    rows = []
    for data in contents:
        q = qr.parse_vietqr(data)
        fields = ("bin", "account", "name", "amount", "currency", "note", "checksum_ok")
        rows.append([data, *("" if q[f] is None else str(q[f]) for f in fields)] if q else [data])
    return "".join("\t".join(r) + "\n" for r in rows)


def held_out(clf) -> str:
    """The real SMS that no training uses."""
    rows = text.load_sms(text.DATASET / "sms_test.csv")
    alerts = [(analyze([t], clf)["alert"], scam) for t, scam in rows]
    hit, false = (100 * statistics.mean(a for a, s in alerts if s == x) for x in (True, False))
    return f"{len(rows)} held-out real SMS alert: {hit:.0f}% of scams, {false:.0f}% of normal ones"


def main() -> None:
    clf = text.model()
    if clf is None:
        raise SystemExit(f"{text.DATASET} is missing: nothing to train on")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model.bin").write_bytes(model_file(clf))
    (OUT / "links.tsv").write_text(links_file(), encoding="utf-8", newline="\n")
    (OUT / "cases.tsv").write_text(cases(clf), encoding="utf-8", newline="\n")
    (OUT / "codes.tsv").write_text(codes(), encoding="utf-8", newline="\n")
    for f in sorted(OUT.iterdir()):
        print(f"{f} ({f.stat().st_size / 1e3:.0f} KB)")
    print(held_out(clf))


if __name__ == "__main__":
    main()
