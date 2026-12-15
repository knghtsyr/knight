"""The web server: serves the search page and answers its queries as JSON.

    python -m knight.server        then open http://localhost:8420
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import store
from .crawler import load_pages
from .index import Index
from .search import search
from .snippet import snippet
from .text import BEST

PORT = 8420
REST = 3  # seconds between two looks for new pages
PAGE_SIZE = 10
MAX_QUERY = 300
WEB = Path(__file__).resolve().parent.parent / "web"
FILES = {  # only these can be served, so a URL can never reach other files
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/rider.js": ("rider.js", "text/javascript; charset=utf-8"),
    "/tactics.js": ("tactics.js", "text/javascript; charset=utf-8"),
    "/engine.js": ("engine.js", "text/javascript; charset=utf-8"),
    "/fonts/amiri-bold-arabic.woff2": ("fonts/amiri-bold-arabic.woff2", "font/woff2"),
    "/fonts/amiri-bold-latin.woff2": ("fonts/amiri-bold-latin.woff2", "font/woff2"),
    "/fonts/markazi-arabic.woff2": ("fonts/markazi-arabic.woff2", "font/woff2"),
    "/fonts/markazi-latin.woff2": ("fonts/markazi-latin.woff2", "font/woff2"),
    "/knight.svg": ("knight.svg", "image/svg+xml"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}


class Engine:
    swap = threading.Lock()  # held only for the moment new pages take the place of old ones

    def __init__(self, analyzer=BEST):
        self.analyzer, self.version = analyzer, None
        self.refresh(first=True)

    def refresh(self, first=False):
        """Takes in pages that changed on disk. Searches go on meanwhile, with the old
        ones. Returns whether anything changed."""
        version = store.version()
        if version == self.version:
            return False
        if first:  # the saved index, unless the pages changed since it was made
            pages, index = Index.ready(self.analyzer)
        else:
            # Kept in memory: while the spider works, pages come every few seconds,
            # and the spider saves the index itself when it is done.
            pages = load_pages()
            index = Index.build(pages, self.analyzer)
        with self.swap:
            self.pages, self.index = pages, index
        self.version = version
        return True

    def watch(self):
        """Runs beside the server, so pages of the spider show up while it works."""
        while True:
            started = time.perf_counter()
            try:
                if self.refresh():
                    print(f"{len(self.pages)} pages", flush=True)
            except Exception as error:  # a file was caught half-way, so try again later
                print(f"New pages will have to wait: {error}", flush=True)
            # Never busy for more than a quarter of the time, however many pages there are.
            time.sleep(max(REST, 3 * (time.perf_counter() - started)))

    def answer(self, query, lang="", start=0):
        started = time.perf_counter()
        with self.swap:
            pages, index = self.pages, self.index
        ranked = search(index, query, limit=None)
        if lang:
            ranked = [result for result in ranked if index.docs[result[1]]["lang"] == lang]
        typed = dict(index.text.query(query))  # explain with the words as typed
        found = []
        for score, doc_id, words in ranked[start:start + PAGE_SIZE]:
            doc, text = index.docs[doc_id], pages[doc_id]["text"]
            found.append({
                "title": doc["title"], "url": doc["url"], "lang": doc["lang"],
                "address": unquote(doc["url"]).removeprefix("https://"),
                "score": round(score, 4),
                "minutes": max(1, round(len(text.split()) / 200)),  # reading at 200 words a minute
                "updated": pages[doc_id].get("updated"), "fetched": pages[doc_id].get("fetched"),
                "words": sorted(([typed[w], round(s, 2)] for w, s in words.items()), key=lambda x: -x[1]),
                "snippet": snippet(text, words, index.text.words),
            })
        return {"total": len(ranked), "pages": len(pages), "results": found,
                "ms": round((time.perf_counter() - started) * 1000, 1)}

class Handler(BaseHTTPRequestHandler):
    engine = None

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path == "/api/search":
            params = {key: values[0] for key, values in parse_qs(parts.query).items()}
            lang = params.get("lang", "")
            start = params.get("start", "0")
            answer = self.engine.answer(
                params.get("q", "")[:MAX_QUERY],
                lang if lang in ("ar", "en") else "",
                int(start) if start.isdecimal() else 0)
            self.reply(200, json.dumps(answer, ensure_ascii=False).encode(), "application/json")
        elif parts.path in FILES:
            name, kind = FILES[parts.path]
            try:
                self.reply(200, (WEB / name).read_bytes(), kind)
            except FileNotFoundError:
                self.reply(404, b"Not found", "text/plain")
        else:
            self.reply(404, b"Not found", "text/plain")

    def reply(self, status, body, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # one line per request would only be noise


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    Handler.engine = Engine()
    threading.Thread(target=Handler.engine.watch, daemon=True).start()
    # 127.0.0.1 means only this laptop can reach the server.
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Knight is ready with {len(Handler.engine.pages)} pages: http://localhost:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped")


if __name__ == "__main__":
    main()
