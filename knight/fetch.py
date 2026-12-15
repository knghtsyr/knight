"""Gets pages from one site politely: robots.txt first, then one request per second."""
import gzip
import hashlib
import html as html_lib
import http.client
import re
import threading
import time
import urllib.error
import urllib.request
import zlib
from urllib.parse import urljoin

from .extract import normalize_url
from .robots import Robots

BOT_NAME = "KnightBot"
USER_AGENT = f"{BOT_NAME}/0.2 (educational crawler)"
MIN_DELAY = 1.0       # seconds between two requests to the same site
MAX_DELAY = 30.0      # a site that asks for more than this would take days
MAX_BYTES = 5_000_000
CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w-]+)", re.I)


# A nearly empty page that only sends the visitor on: <meta http-equiv="refresh" content="0; url=...">
SENDS_ON = re.compile(r"<meta[^>]+http-equiv\s*=\s*[\"']?refresh[^>]+url\s*=\s*[\"']?([^\"'>\s]+)", re.I)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Don't follow redirects blindly: the target must pass robots.txt too."""

    def redirect_request(self, *args, **kwargs):
        return None


class Fetcher:
    """One per site, shared by all the threads that visit it."""

    def __init__(self, base, cache, fresh=False):
        self.base, self.cache, self.fresh = base, cache, fresh
        self.opener = urllib.request.build_opener(_NoRedirect)
        self.delay, self.next_slot = MIN_DELAY, 0.0
        self.lock = threading.Lock()
        self.robots_lock, self._robots = threading.Lock(), None
        self.requests = self.cached = 0

    def wait(self):
        """Every request takes the next free slot. Downloads may overlap when the site
        is slow to answer, but they never start closer together than the delay."""
        with self.lock:
            slot = max(time.monotonic(), self.next_slot)
            self.next_slot = slot + self.delay
            self.requests += 1
        time.sleep(max(0.0, slot - time.monotonic()))

    @property
    def robots(self):
        with self.robots_lock:
            if self._robots is None:
                self._robots = self._load_robots()
                self.delay = min(MAX_DELAY, max(MIN_DELAY, self._robots.crawl_delay))
            return self._robots

    def _load_robots(self):
        request = urllib.request.Request(self.base + "/robots.txt", headers={"User-Agent": USER_AGENT})
        self.wait()
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return Robots.parse(response.read(500_000).decode("utf-8", "replace"), BOT_NAME)
        except urllib.error.HTTPError as error:
            # No robots.txt (4xx) means no rules. A broken server (5xx) means stay away.
            return Robots.allow_all() if 400 <= error.code < 500 else Robots.deny_all()
        except (OSError, ValueError, http.client.HTTPException):
            return Robots.deny_all()

    def page(self, url, typed=None):
        """Returns (status, html, redirect target). Pages we already have come from disk.
        `typed` is the same address as a person wrote it: we drop the slash at the end
        of /book/, but on some sites only /book/ exists."""
        cached = self.cache / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.gz"
        if cached.exists() and not self.fresh:
            with self.lock:
                self.cached += 1
            return _answer(gzip.decompress(cached.read_bytes()).decode("utf-8"), url)
        status, answer, address = self._request(typed or url, "text/html")
        if status != 200:
            return status, None, answer and normalize_url(answer, url)
        body, headers = answer
        if "html" not in headers.get("Content-Type", ""):
            return "not-html", None, None
        html = _decode(body, headers.get_content_charset())
        if address != url and "<base" not in html.lower():
            # We store /docs, but this came from /docs/ and its links are relative to that.
            html = f'<base href="{address}">' + html
        cached.write_bytes(gzip.compress(html.encode("utf-8")))
        return _answer(html, url)

    def sitemap(self, url):
        """The text of a sitemap, or an empty one when there is none."""
        status, answer, _ = self._request(url, "application/xml")
        if status != 200:
            return ""
        body = answer[0]
        if body[:2] == b"\x1f\x8b":  # a .xml.gz file
            body = _unzip(body)
        return body.decode("utf-8", "replace")

    def _request(self, url, accept):
        """Returns (200, (body, headers), address), or for anything else
        (status, where it redirects to or None, address)."""
        address = url
        for attempt in (1, 2, 3):
            self.wait()
            request = urllib.request.Request(address, headers={
                "User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "gzip"})
            try:
                with self.opener.open(request, timeout=20) as response:
                    body = response.read(MAX_BYTES)
                    if response.headers.get("Content-Encoding") == "gzip":
                        body = _unzip(body)
                    return 200, (body, response.headers), address
            except urllib.error.HTTPError as error:
                if error.code in (301, 302, 303, 307, 308):
                    target = urljoin(address, error.headers.get("Location", ""))
                    same_page = normalize_url(target, url) == normalize_url(url, url)
                    if same_page and target != address and target.startswith("https://") and attempt < 3:
                        address = target  # only a slash at the end differs
                        continue
                    return error.code, None if same_page else target, address
                if error.code in (429, 503) and attempt == 1:
                    wait = error.headers.get("Retry-After", "")
                    time.sleep(min(int(wait), 60) if wait.isdigit() else 10)
                    continue
                return error.code, None, address
            except (OSError, EOFError, ValueError, zlib.error, http.client.HTTPException) as error:
                return type(error).__name__, None, address


def _answer(html, url):
    """A page that only sends the visitor on counts as a redirect."""
    target = len(html) < 3000 and SENDS_ON.search(html)
    target = target and normalize_url(html_lib.unescape(target[1]), url)
    return (302, None, target) if target and target != url else (200, html, None)


def _unzip(data):
    """Like gzip.decompress, but a small file can't blow up to fill the memory."""
    return zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(data, MAX_BYTES)


def _decode(body, charset):
    """The server names the encoding, or the page itself does, or it is UTF-8."""
    named = CHARSET.search(body[:4096])
    for name in (charset, named and named[1].decode("ascii"), "utf-8"):
        try:
            return body.decode(name, "replace")
        except (LookupError, TypeError):
            continue
