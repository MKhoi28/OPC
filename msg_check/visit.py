"""Opens a link so that the subscriber doesn't have to: python -m msg_check.visit https://...

The sandbox: there is no browser, so nothing on the page can run. No cookies, nothing is saved, at
most MAX_BYTES are read, and only public addresses are reached: no link leads into our own network.
"""

from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import sys
import threading
import time
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

import certifi

from msg_check.links import APP_FILE, BRANDS, GOV, SHORTENERS, check_link, impersonated, under
from msg_check.text import plain

MAX_BYTES = 1_000_000
MAX_HOPS = 6
TIME_LIMIT_S = 12  # for the whole visit
READ_TIMEOUT_S = 5
MIN_TEXT = 40  # letters on a page; with fewer, its scripts would have drawn the rest
HEADERS = {
    # scam pages often show themselves only to phones
    "User-Agent": "Mozilla/5.0 (Linux; Android 14; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/143.0.0.0 Mobile Safari/537.36",
    "Accept": "text/html,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    "Accept-Encoding": "identity",
}
OFFICIAL = {*GOV, *(d for _, domains in BRANDS.values() for d in domains)}
SECRET = re.compile(
    r"passw|one-time-code|cc-(number|csc)|(mat|ma).?(khau|otp|pin)|so.?the|card.?(number|no)"
    r"|(?<![a-z])(otp|pin|cvv|cvc)(?![a-z])"
)
REFRESH = re.compile(r"url\s*=\s*['\"]?([^'\"]+)", re.I)


def visit(url: str) -> dict:
    """check_link's answer for the page that [url] really leads to, and what was found there."""
    flags = {f["code"]: f for f in check_link(url)["flags"]}

    def flag(code: str, message: str, alert: bool = False) -> None:
        flags[code] = {"code": code, "message": message, "alert": alert}

    here = url.strip() if "://" in url else "http://" + url.strip()
    deadline = time.monotonic() + TIME_LIMIT_S
    try:
        for _ in range(MAX_HOPS):
            status, headers, body = fetch(here, deadline)
            page = Page(body if "html" in headers.get("content-type", "text/html") else b"")
            onward = headers.get("location") if 300 <= status < 400 else page.refresh
            if not onward:
                break
            here = urljoin(here, onward.strip())
            flags |= {f["code"]: f for f in check_link(here)["flags"]}
        else:
            raise OSError("too many redirects")
    except (OSError, ValueError, AssertionError, http.client.HTTPException):
        status = 0
    final = check_link(here)
    if not under(final["host"], SHORTENERS):
        flags.pop("shortener", None)  # the real address is known now

    if status != 200:
        flag("unopened", "The page could not be opened, so it was not checked.")
    elif is_app(headers, body) or any(app_link(urljoin(here, a)) for a in page.links):
        flag("app_download", "This link downloads an app or program.", True)
    elif page.asks_secret and not under(final["host"], OFFICIAL):
        title = "-".join(re.findall(r"[a-z0-9]+", plain(page.title)))
        if name := impersonated(final["host"]) or impersonated(title):
            flag("fake_login", f"Asks for a password, code or card as {name}, but isn't it.", True)
        else:
            flag("asks_secret", "The page asks for a password, a code or a card number.")
    elif page.letters < MIN_TEXT:
        # shortcut: pages drawn by scripts stay unread, use a browser in a container to see them
        flag("unseen", "The page shows its content only in a browser, so it was not checked.")
    found = list(flags.values())
    return {**final, "flags": found, "alert": any(f["alert"] for f in found)}


def public_address(host: str, port: int) -> tuple[str, int]:
    """Where to connect. Only the public web: not this computer, the office network or a cloud's
    metadata server."""
    ip = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    address = ipaddress.ip_address(ip)
    if port not in (80, 443) or not address.is_global or address.is_multicast:
        raise OSError("not a public web address")
    return ip, port


def fetch(url: str, deadline: float) -> tuple[int, dict[str, str], bytes]:
    """One GET, without following redirects: (status, headers in lower case, start of the body)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    host, secure = parts.hostname.encode("idna").decode(), parts.scheme == "https"
    # connect to the address that was checked: a second DNS lookup could give another one
    where = public_address(host, parts.port or (443 if secure else 80))
    sock = socket.create_connection(where, timeout=READ_TIMEOUT_S)
    if secure:
        # not Windows' own list: an expired entry there makes good sites such as GitHub fail
        context = ssl.create_default_context(cafile=certifi.where())
        sock = context.wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)
    # a page that answers one byte at a time never reaches the read timeout
    stop = threading.Timer(max(0, deadline - time.monotonic()), hang_up, [sock])
    stop.start()
    try:
        if secure:
            sock.do_handshake()
        connection = http.client.HTTPConnection(host)
        connection.sock = sock
        path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~")
        query = "?" + quote(parts.query, safe="/%:@!$&'()*+,;=~?") if parts.query else ""
        connection.request("GET", path + query, headers=HEADERS)
        response = connection.getresponse()
        body = bytearray()
        while len(body) < MAX_BYTES and (chunk := response.read1(65536)):
            body += chunk
        return response.status, {k.lower(): v for k, v in response.getheaders()}, bytes(body)
    finally:
        stop.cancel()
        sock.close()


def hang_up(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already closed


def app_link(url: str) -> bool:
    return any(f["code"] == "app_download" for f in check_link(url)["flags"])


def is_app(headers: dict[str, str], body: bytes) -> bool:
    """A file to install, whatever its address looks like."""
    name = headers.get("content-disposition", "")
    kind = headers.get("content-type", "")
    return bool(
        APP_FILE.search(name)
        or "android.package-archive" in kind
        or body.startswith(b"MZ")  # a Windows program
        or (body.startswith(b"PK") and b"AndroidManifest.xml" in body)
    )


class Page(HTMLParser):
    def __init__(self, body: bytes):
        super().__init__()
        self.title, self.links, self.refresh = "", [], None
        self.asks_secret, self.letters, self.inside = False, 0, ""
        self.feed(body.decode("utf-8", "replace"))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag in ("title", "script", "style", "noscript"):
            self.inside = tag
        elif tag == "a":
            self.links.append(a.get("href", ""))
        elif tag == "input" and a.get("type") != "hidden":
            about = ("type", "name", "id", "placeholder", "autocomplete")
            self.asks_secret |= bool(SECRET.search(plain(" ".join(a.get(k, "") for k in about))))
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            if m := REFRESH.search(a.get("content", "")):
                self.refresh = m.group(1)

    def handle_endtag(self, tag: str) -> None:
        if tag == self.inside:
            self.inside = ""

    def handle_data(self, data: str) -> None:
        if self.inside == "title":
            self.title += data
        elif not self.inside:
            self.letters += sum(c.isalpha() for c in data)


if __name__ == "__main__":
    for address in sys.argv[1:]:
        r = visit(address)
        print("ALERT" if r["alert"] else "-", address, r["url"], [f["code"] for f in r["flags"]])
