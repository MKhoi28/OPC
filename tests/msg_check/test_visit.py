"""The link sandbox against a small scam site on this computer. No test reaches the internet."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from live_app.server import create_app
from msg_check import visit as v
from scam_model import StubDetector

TEXT = "<p>Chào mừng bạn đến với trang của chúng tôi, mời bạn xem các món ăn trong thực đơn</p>"
LOGIN = TEXT + "<input type=password name=pw>"
PAGES = {
    "/menu": TEXT,
    "/login": "<title>Diễn đàn nấu ăn</title>" + LOGIN,
    "/bank": "<title>Đăng nhập Vietcombank</title>" + LOGIN,
    "/otp": "<title>Bộ Công an</title>" + TEXT + "<input name=maOTP>",
    "/news": "<title>Vietcombank cảnh báo lừa đảo</title>" + TEXT,
    "/app-page": TEXT + "<a href='/files/VNeID.apk'>Tải ứng dụng</a>",
    "/scripts": "<div id=root></div><script>" + "draw();" * 50 + "</script>",
    "/meta": "<meta http-equiv=refresh content='0; url=/bank'>",
    "/broken": "<![x<title>",
}
MOVED = {"/short": "/bank", "/loop": "/loop", "/inside": "http://127.0.0.1:8000/calls"}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        page = PAGES.get(self.path)
        self.send_response(302 if self.path in MOVED else 404 if self.path == "/gone" else 200)
        if self.path in MOVED:
            self.send_header("Location", MOVED[self.path])
        if self.path == "/d/7f3k":
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="update.apk"')
        elif page:
            self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        if self.path == "/drip":
            for _ in range(100):
                self.wfile.write(b"a")
                time.sleep(0.1)
        elif self.path == "/huge":
            self.wfile.write(b"a" * (v.MAX_BYTES * 3))
        else:
            self.wfile.write((page or "").encode())

    def log_message(self, *args):
        pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except ConnectionError:
            pass  # the sandbox hung up, as it should


@pytest.fixture(scope="module")
def port():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()


@pytest.fixture
def site(port, monkeypatch):
    """Every *.example host is the test site; any other address meets the real check."""
    real = v.public_address

    def address(host, p):
        return ("127.0.0.1", port) if host.endswith(".example") else real(host, p)

    monkeypatch.setattr(v, "public_address", address)


def codes(r: dict) -> list[str]:
    return [f["code"] for f in r["flags"]]


@pytest.mark.parametrize(
    "path, found, alert",
    [
        ("/menu", [], False),
        ("/news", [], False),  # naming a bank is fine, asking for the password is not
        ("/login", ["asks_secret"], False),
        ("/bank", ["fake_login"], True),
        ("/otp", ["fake_login"], True),
        ("/d/7f3k", ["app_download"], True),  # nothing in the address says it is an app
        ("/app-page", ["app_download"], True),
        ("/meta", ["fake_login"], True),
        ("/scripts", ["unseen"], False),
        ("/gone", ["unopened"], False),
        ("/loop", ["unopened"], False),
    ],
)
def test_what_each_page_gives(site, path, found, alert):
    r = v.visit("http://qua-tang.example" + path)
    assert (codes(r), r["alert"]) == (found, alert)


def test_a_garbled_page_is_not_called_safe(site):
    # which of the two depends on the Python version's HTML parser
    assert codes(v.visit("http://qua-tang.example/broken"))[0] in ("unseen", "unopened")


def test_a_short_link_is_followed_to_the_real_page(site, port, monkeypatch):
    inner = v.public_address
    monkeypatch.setattr(
        v, "public_address", lambda h, p: ("127.0.0.1", port) if h == "bit.ly" else inner(h, p)
    )
    monkeypatch.setitem(MOVED, "/3xYz", "http://vietcombank-xacthuc.example/bank")
    r = v.visit("bit.ly/3xYz")
    assert r["host"] == "vietcombank-xacthuc.example" and r["alert"]
    assert codes(r) == ["brand_mismatch", "fake_login"]  # no longer "hides the real address"


def test_the_official_site_may_ask_for_a_password(port, monkeypatch):
    monkeypatch.setattr(v, "public_address", lambda h, p: ("127.0.0.1", port))
    assert codes(v.visit("http://www.vietcombank.com.vn/bank")) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1", "http://localhost", "http://2130706433", "http://10.0.0.1",
        "http://192.168.1.1", "http://169.254.169.254/latest/meta-data", "http://0.0.0.0",
        "http://224.0.0.1", "http://[::1]", "http://8.8.8.8:8000", "file:///C:/Windows/win.ini",
        "ftp://8.8.8.8", "http://", "", "http://a\r\nHost: b",
    ],
)  # fmt: skip
def test_only_the_public_web_is_opened(url, monkeypatch):
    def connect(*args, **kw):
        pytest.fail("connected")

    monkeypatch.setattr(v.socket, "create_connection", connect)
    assert "unopened" in codes(v.visit(url))


def test_a_redirect_into_our_network_is_refused(site):
    assert "unopened" in codes(v.visit("http://qua-tang.example/inside"))


def test_a_slow_or_endless_page_is_cut_off(site, monkeypatch):
    monkeypatch.setattr(v, "TIME_LIMIT_S", 1)
    start = time.monotonic()
    v.visit("http://qua-tang.example/drip")
    assert time.monotonic() - start < 3
    status, _, body = v.fetch("http://qua-tang.example/huge", time.monotonic() + 5)
    assert status == 200 and len(body) < v.MAX_BYTES + 65536


def test_endpoint(site):
    client = TestClient(create_app(StubDetector(), token="t", origins=[]))
    r = client.post("/check/link?token=t", content="http://qua-tang.example/bank")
    assert r.status_code == 200 and r.json()["alert"]
    assert client.post("/check/link?token=x", content="http://a.example").status_code == 401
    assert client.post("/check/link?token=t", content="a" * 5000).status_code == 413
