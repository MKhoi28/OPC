"""Link rules: what makes a web address risky (SPEC-msg-check). Never opens a link."""

from __future__ import annotations

import ipaddress
import re
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

# ChongLuaDao's list (CC0) via curbengh/vn-badsite-filter, which stopped updating in 2025
BLOCKLIST = Path(__file__).with_name("blocklist.txt")
SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "ow.ly", "rb.gy", "s.id",
    "shorturl.at", "t.ly", "bom.so", "by.com.vn", "tiny.cc", "rebrand.ly", "v.gd",
}  # fmt: skip
APP_FILE = re.compile(r"\.(apk|apks|xapk|ipa|exe|msi|bat|cmd|scr|dmg|mobileconfig)\b", re.I)
GOV = ("gov.vn",)
# name in the host -> (who it is, official domains). Names under 6 letters must be a whole word of
# the host ("acb-online.top"); longer ones match anywhere, hyphens ignored.
BRANDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "vietcombank": ("Vietcombank", ("vietcombank.com.vn",)),
    "vietinbank": ("VietinBank", ("vietinbank.vn", "vietinbank.com.vn")),
    "bidv": ("BIDV", ("bidv.com.vn",)),
    "agribank": ("Agribank", ("agribank.com.vn",)),
    "techcombank": ("Techcombank", ("techcombank.com", "techcombank.com.vn")),
    "mbbank": ("MB Bank", ("mbbank.com.vn",)),
    "acb": ("ACB", ("acb.com.vn",)),
    "vpbank": ("VPBank", ("vpbank.com.vn",)),
    "tpbank": ("TPBank", ("tpb.vn", "tpb.com.vn")),
    "sacombank": ("Sacombank", ("sacombank.com.vn", "sacombank.com")),
    "hdbank": ("HDBank", ("hdbank.com.vn", "hdbank.vn")),
    "vib": ("VIB", ("vib.com.vn",)),
    "shb": ("SHB", ("shb.com.vn",)),
    "eximbank": ("Eximbank", ("eximbank.com.vn",)),
    "msb": ("MSB", ("msb.com.vn",)),
    "seabank": ("SeABank", ("seabank.com.vn",)),
    "momo": ("MoMo", ("momo.vn",)),
    "zalopay": ("ZaloPay", ("zalopay.vn", "zalopay.com.vn")),
    "vneid": ("VNeID", GOV),
    "dichvucong": ("the Public Service Portal", GOV),
    "bocongan": ("the Ministry of Public Security", GOV),
    "chinhphu": ("the Government", GOV),
    "thuedientu": ("the tax office", GOV),
    "tongcucthue": ("the tax office", GOV),
}
# Without http://, only common endings count as a link: OCR often drops the space after a full stop
TLDS = (
    "vn|com|net|org|info|biz|top|xyz|cc|ly|gl|gd|gy|id|online|site|shop|store|club|vip|app|link|live"
    "|life|icu|asia|io|tk|ltd|website|space|pro|work|example"
)
IN_TEXT = re.compile(
    rf"https?://[^\s<>\"']+"
    rf"|(?<![\w@.-])(?:[\w-]+\.)+(?:{TLDS})(?![\w-]|\.\w)(?:/[^\s<>\"']*)?",
    re.I,
)


@cache
def blocklist() -> frozenset[str]:
    lines = BLOCKLIST.read_text(encoding="utf-8").splitlines()
    return frozenset(x for x in lines if x and not x.startswith("#"))


def is_link(text: str) -> bool:
    return IN_TEXT.fullmatch(text.strip()) is not None


def find_links(text: str) -> list[str]:
    """Distinct web addresses in a message, in order."""
    text = re.sub(r"(https?)\s?:\s?/\s?/\s?", r"\1://", text, flags=re.I)  # OCR adds spaces
    return list(dict.fromkeys(m.group().rstrip(".,;:!?)]}…") for m in IN_TEXT.finditer(text)))


def under(host: str, domains) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def check_link(url: str) -> dict:
    full = url.strip()
    if not re.match(r"https?://", full, re.I):
        full = "http://" + full
    try:
        parts = urlsplit(full)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:  # e.g. a broken IPv6 address
        parts, host = None, ""
    try:
        host = host.encode("idna").decode()  # look-alike letters become xn--…
    except UnicodeError:
        pass

    flags = []

    def flag(code: str, message: str, alert: bool = False) -> None:
        flags.append({"code": code, "message": message, "alert": alert})

    labels = host.split(".")
    if any(".".join(labels[i:]) in blocklist() for i in range(len(labels) - 1)):
        flag("blocklisted", "This site is on the ChongLuaDao list of scam sites.", True)
    if parts and APP_FILE.search(f"{parts.path}?{parts.query}"):
        flag("app_download", "This link downloads an app or program.", True)
    if name := impersonated(host):
        flag("brand_mismatch", f"Uses the name {name}, but this is not {name}'s website.")
    if under(host, SHORTENERS):
        flag("shortener", "A link shortener hides the real address.")
    if is_ip(host):
        flag("ip_host", "The address is a bare IP number instead of a website name.")
    if any(x.startswith("xn--") for x in labels):
        flag("punycode", "The address uses look-alike letters.")
    return {"url": url, "host": host, "flags": flags, "alert": any(f["alert"] for f in flags)}


def impersonated(host: str) -> str | None:
    words, joined = re.split(r"[.-]", host), host.replace("-", "")
    for key, (name, official) in BRANDS.items():
        if (key in joined if len(key) >= 6 else key in words) and not under(host, official):
            return name
    if {"gov", "vn"} <= set(words) and not under(host, GOV):  # dichvu-gov.vn, gov-vn.com
        return "a government office"
    return None


def is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:  # browsers also accept one number: http://2130706433
        return re.fullmatch(r"\d+|0x[0-9a-f]+", host) is not None
