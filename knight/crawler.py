"""The crawler: visits pages politely and saves their text in the database.

    python -m knight.crawler --limit 10
"""
import argparse
import hashlib
import html as html_lib
import os
import re
import sys
import threading
import time
from collections import Counter, OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import store
from .extract import extract, normalize_url
from .fetch import Fetcher
from .sites import SITES

MIN_TEXT = 200  # shorter pages are menus or stubs
DATA = store.DATA
CACHE, PREVIEW = DATA / "html", DATA / "preview.html"


class Frontier:
    """The queue of pages to visit. Each section of a site has its own queue and
    we take one page from each in turn, so one big section can't eat the quota."""

    def __init__(self):
        self.queues = OrderedDict()
        self.seen = set()

    def add(self, url):
        if url in self.seen:
            return
        self.seen.add(url)
        self.queues.setdefault(self._section(url), deque()).append(url)

    def pop(self):
        while self.queues:
            section, queue = self.queues.popitem(last=False)
            if queue:
                url = queue.popleft()
                self.queues[section] = queue  # back to the end of the line
                return url
        return None

    @staticmethod
    def _section(url):
        return "/".join(urlsplit(url).path.split("/")[:3]) if url.count("/") > 4 else ""


class SiteCrawler:
    def __init__(self, site, quota, save):
        self.site, self.quota, self.save = site, quota, save
        self.host = urlsplit(site.base).netloc
        self.fetcher = Fetcher(site.base, CACHE)
        self.follow, self.skip, self.hub = map(re.compile, (site.follow, site.skip, site.hub))
        self.frontier = Frontier()
        self.stats = {"saved": 0, "blocked": 0, "errors": 0}

    def run(self):
        for seed in self.site.seeds:
            self.frontier.add(normalize_url(seed, self.site.base))
        saved_urls, errors_in_a_row = set(), 0
        while self.stats["saved"] < self.quota and errors_in_a_row < 5:
            url = self.frontier.pop()
            if url is None:
                break
            if not self.fetcher.robots.allowed(urlsplit(url).path):
                self.stats["blocked"] += 1
                continue
            status, html, redirect = self.fetcher.page(url)
            if redirect:
                self._consider(redirect)
                continue
            if html is None:
                self.stats["errors"] += 1
                # A missing page is normal; a refusing or failing site is a sign to stop.
                errors_in_a_row = 0 if status in (404, 410) else errors_in_a_row + 1
                log(f"  x {self.site.name}: {status} {unquote(url)}")
                continue
            errors_in_a_row = 0
            page, links = extract(html, url, self.site)
            for link in links:
                self._consider(link)
            if self.hub.search(url):
                continue
            if page and len(page["text"]) >= MIN_TEXT and page["url"] not in saved_urls:
                saved_urls.add(page["url"])
                self.frontier.seen.add(page["url"])
                if self.save(page):
                    self.stats["saved"] += 1
                    log(f"  + {self.site.name} {self.stats['saved']}/{self.quota}  {page['title']}")
        if errors_in_a_row >= 5:
            log(f"  ! {self.site.name}: five failures in a row, stopping this site")
        return self.site.name, {**self.stats, "requests": self.fetcher.requests,
                                "cached": self.fetcher.cached}

    def _consider(self, url):
        parts = urlsplit(url)
        path = unquote(parts.path)
        if parts.netloc == self.host and self.follow.search(path) and not self.skip.search(path):
            self.frontier.add(url)


def log(message):
    print(message, flush=True)


def crawl(limit):
    CACHE.mkdir(parents=True, exist_ok=True)
    total = sum(site.quota for site in SITES)
    lock, fingerprints, pages = threading.Lock(), set(), []
    started = time.monotonic()

    def save(page):
        fingerprint = hashlib.sha256(page["text"].encode()).digest()
        with lock:  # four crawlers share one list
            if fingerprint in fingerprints:
                return False
            fingerprints.add(fingerprint)
            pages.append(page)
            return True

    crawlers = [SiteCrawler(site, max(1, round(limit * site.quota / total)), save)
                for site in SITES]
    with ThreadPoolExecutor(len(crawlers)) as pool:
        results = list(pool.map(SiteCrawler.run, crawlers))
    # All at once at the end, so the old pages stay in use until the new ones are in.
    store.replace_crawled(pages)
    log(f"\nSaved {len(pages)} pages in {time.monotonic() - started:.0f}s")
    for name, stats in results:
        log(f"  {name:16}" + "  ".join(f"{key}={value}" for key, value in stats.items()))


def put_in_place(unfinished, file):
    """Swaps a finished file in. Windows refuses while the server reads the old one."""
    for attempt in range(20):
        try:
            return os.replace(unfinished, file)
        except PermissionError:
            time.sleep(0.25)
    os.replace(unfinished, file)


def load_pages(added=True):
    """All pages, or without `added` only those of the four sites in sites.py."""
    return store.read(added=False) + (without_menus(store.read(added=True)) if added else [])


def without_menus(pages):
    """Some sites start every page with the same list of chapters, and we don't know
    each site well enough to see that in its HTML. But a line that stands on most
    pages of a site is no one's text, so take such lines off the top and the bottom.
    In the middle they stay: there they may be code, like "fn main() {"."""
    sites = {}
    for page in pages:
        sites.setdefault(urlsplit(page["url"]).netloc, []).append(page)
    kept = []
    for group in sites.values():
        count = Counter(line for page in group for line in set(page["text"].split("\n")))
        often = {line for line, number in count.items() if number > len(group) / 2} if len(group) >= 8 else set()
        titles = Counter(page["title"] for page in group)
        for page in group:
            # "HTML" over every chapter of the standard says nothing, so add the chapter.
            if len(group) >= 8 and titles[page["title"]] > len(group) / 2 and page["headings"]:
                page = {**page, "title": f"{page['headings'][0]} - {page['title']}"}
            lines = page["text"].split("\n")
            first, last = 0, len(lines)
            while first < last and lines[first] in often:
                first += 1
            while last > first and lines[last - 1] in often:
                last -= 1
            kept.append({**page, "text": "\n".join(lines[first:last])} if first < last else page)
    return kept


def write_preview(count=40):
    """An HTML page for checking the extracted text by eye."""
    esc = html_lib.escape
    cards = "".join(
        f"<details><summary dir='auto'><b>{esc(p['title'])}</b> "
        f"<small>{esc(p['site'])} · {p['lang']} · {len(p['text'].split())} كلمة</small></summary>"
        f"<a href='{esc(p['url'], quote=True)}' dir='ltr'>{esc(unquote(p['url']))}</a>"
        f"<pre>{esc(p['text'])}</pre></details>" for p in load_pages()[:count])
    PREVIEW.write_text(
        "<!DOCTYPE html><html lang='ar' dir='rtl'><meta charset='utf-8'><title>معاينة الزحف</title>"
        "<style>body{background:#0F2A1E;color:#F3EBD8;font:16px/1.8 'Segoe UI',Tahoma,sans-serif;"
        "max-width:860px;margin:2rem auto;padding:0 1rem}details{border-bottom:1px solid #2c5140;"
        "padding:.8rem 0}summary{cursor:pointer}small{color:#b5c4ae}a{color:#d9b96a;display:block;"
        "overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;"
        "unicode-bidi:plaintext;max-height:26rem;overflow:auto}</style>"
        f"<h1>النص يلي استخرجه الزاحف</h1><p>اضغط على أي صفحة لتشوف نصها.</p>{cards}</html>",
        encoding="utf-8")
    log(f"Preview: {PREVIEW.relative_to(DATA.parent)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Knight's crawler")
    parser.add_argument("--limit", type=int, default=500, help="total number of pages to save")
    crawl(parser.parse_args().limit)
    write_preview()
