import pytest

from msg_check import links
from msg_check.links import check_link, find_links, is_link


@pytest.fixture(autouse=True)
def small_blocklist(monkeypatch):
    monkeypatch.setattr(links, "blocklist", lambda: frozenset({"scam-shop.xyz"}))


def codes(url: str) -> list[str]:
    return [f["code"] for f in check_link(url)["flags"]]


@pytest.mark.parametrize(
    "url, code",
    [
        ("https://scam-shop.xyz/a", "blocklisted"),
        ("https://m.scam-shop.xyz", "blocklisted"),
        ("https://files.example/VNeID.apk", "app_download"),
        ("https://files.example/get?f=tool.exe&x=1", "app_download"),
        ("http://vietcombank-xacthuc.example", "brand_mismatch"),
        ("https://vietcom-bank.top/login", "brand_mismatch"),
        ("https://acb-online.top", "brand_mismatch"),
        ("https://vietcombank.com.vn.verify.top", "brand_mismatch"),
        ("https://dichvu-gov.vn", "brand_mismatch"),
        ("https://bit.ly/3xYzAbc", "shortener"),
        ("http://103.12.4.7/login", "ip_host"),
        ("http://2130706433/", "ip_host"),
        ("https://vietcọmbank.com", "punycode"),
        ("https://xn--vietcmbank-abc.com", "punycode"),
    ],
)
def test_risky_links(url, code):
    assert code in codes(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.vietcombank.com.vn/vi-VN",
        "https://dichvucong.gov.vn/p/home",
        "https://online.acb.com.vn",
        "https://acbde.example",  # a short name must be a whole word
        "https://notbit.ly.example",
        "https://shop.example/apk-guide",
        "https://other-shop.xyz",
        "https://hcmut.edu.vn",
    ],
)
def test_ordinary_links(url):
    assert codes(url) == []


def test_only_the_strong_rules_alert():
    assert check_link("https://scam-shop.xyz")["alert"]
    assert check_link("https://files.example/a.apk")["alert"]
    assert not check_link("https://bit.ly/x")["alert"]
    assert not check_link("http://vietcombank-xacthuc.example")["alert"]


def test_the_host_is_the_real_one():
    assert check_link("https://vietcombank.com.vn@evil.example/x")["host"] == "evil.example"
    assert check_link("Bit.LY/x")["host"] == "bit.ly"
    assert check_link("http://[broken")["host"] == ""


def test_find_links_in_a_message():
    text = "Xac thuc ngay tai vietcombank-xacthuc.example de tranh bi phong toa.\nhttps://bit.ly/a?b=1."
    assert find_links(text) == ["vietcombank-xacthuc.example", "https://bit.ly/a?b=1"]
    assert find_links("tai khoan bi khoa.Xac thuc ngay, 5.000.000 VND, a@gmail.com") == []
    # as EasyOCR really read one: a space in "//", and the last dot lost
    [link] = find_links("tai http:/ /vietcombank-xacthuc example de")
    assert codes(link) == ["brand_mismatch"]
    assert is_link("bit.ly/x") and not is_link("WIFI:S:home;;") and not is_link("xem bit.ly/x")


def test_shipped_blocklist_loads():
    from msg_check.links import BLOCKLIST

    lines = BLOCKLIST.read_text(encoding="utf-8").splitlines()
    assert len(lines) > 10_000 and "bit.ly" not in lines
