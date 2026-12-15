"""Knight's database: one SQLite file, data/knight.db, for the pages and the index.

    python -m knight.store                     how much is in it
    python -m knight.store --import FILE...    bring in pages from the old .jsonl files

SQLite comes with Python, so this needs nothing to install. The tables:

    pages       every page we keep: its address, title, text...
    docs        the pages as the index numbers them, with their length in words
    postings    the inverted index: for each word, the pages it is in and how often
    vocabulary  in how many pages each word appears, for the dictionary analyzer
    meta        small facts: which version of the pages the index was made from

A search reads only the postings of the words in the question, so the whole index
never has to be in memory, and starting the engine no longer means building it.
"""
import argparse
import json
import sqlite3
import sys
import threading
from datetime import date
from contextlib import closing
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DB = DATA / "knight.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    id       INTEGER PRIMARY KEY,
    url      TEXT NOT NULL UNIQUE,
    title    TEXT NOT NULL,
    site     TEXT NOT NULL,
    lang     TEXT NOT NULL,
    headings TEXT NOT NULL,         -- a JSON list
    text     TEXT NOT NULL,
    added    INTEGER NOT NULL,      -- 1 for pages of knight/spider.py, 0 for knight/crawler.py
    updated  TEXT,                  -- when the page says it was last changed, if it says
    fetched  TEXT                   -- when we downloaded it
);
CREATE TABLE IF NOT EXISTS docs (
    id     INTEGER PRIMARY KEY,     -- the page's number in the index
    url    TEXT NOT NULL,
    title  TEXT NOT NULL,
    site   TEXT NOT NULL,
    lang   TEXT NOT NULL,
    length INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS postings (
    word  TEXT NOT NULL,
    doc   INTEGER NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (word, doc)         -- kept sorted by word, so one word is one quick look
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS vocabulary (
    word  TEXT PRIMARY KEY,
    pages INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value
);
INSERT OR IGNORE INTO meta VALUES ('pages', 0);  -- goes up whenever pages change
"""


def connect():
    """A connection of its own: SQLite connections can't be shared between threads.
    `with connect() as db:` makes what is inside one transaction."""
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=60)  # waits while another program is writing
    # Readers go on reading the last saved state while someone writes.
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    # A database from before these columns existed gets them now.
    columns = {row[1] for row in db.execute("PRAGMA table_info(pages)")}
    for column in ("updated", "fetched"):
        if column not in columns:
            db.execute(f"ALTER TABLE pages ADD COLUMN {column} TEXT")
    return db


def run(work):
    """Calls work(db) inside one transaction and closes the connection afterwards."""
    with closing(connect()) as db, db:
        return work(db)


def version():
    """Changes whenever a page is added, changed or taken out."""
    return run(lambda db: db.execute("SELECT value FROM meta WHERE key = 'pages'").fetchone()[0])


def _changed(db):
    db.execute("UPDATE meta SET value = value + 1 WHERE key = 'pages'")


def _row(page, added):
    return (page["url"], page["title"], page["site"], page["lang"],
            json.dumps(page["headings"], ensure_ascii=False), page["text"], int(added),
            page.get("updated"), page.get("fetched") or date.today().isoformat())


INSERT = ("INSERT INTO pages (url, title, site, lang, headings, text, added, updated, fetched)"
          " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")
# A newer version of a page takes the old one's place, and keeps its number.
UPSERT = INSERT + """ ON CONFLICT (url) DO UPDATE SET title = excluded.title, site = excluded.site,
    lang = excluded.lang, headings = excluded.headings, text = excluded.text, added = excluded.added,
    updated = excluded.updated, fetched = excluded.fetched"""


def add(pages, added=True):
    """Saves pages, replacing older versions of the same address."""
    def work(db):
        db.executemany(UPSERT, (_row(page, added) for page in pages))
        _changed(db)
    run(work)


def replace_crawled(pages):
    """The four sites of knight/crawler.py, all at once: the old ones stay in use
    until the new ones are all in. Pages the spider added again stay as they are."""
    def work(db):
        db.execute("DELETE FROM pages WHERE added = 0")
        db.executemany(INSERT.replace("INSERT", "INSERT OR IGNORE"), (_row(page, False) for page in pages))
        _changed(db)
    run(work)


def remove(urls):
    def work(db):
        db.executemany("DELETE FROM pages WHERE url = ?", ((url,) for url in urls))
        _changed(db)
    run(work)


def read(added=None):
    """The pages in the order they came, all of them or only the crawled or added ones."""
    query = "SELECT url, title, site, lang, headings, text, updated, fetched FROM pages"
    query += " ORDER BY id" if added is None else f" WHERE added = {int(added)} ORDER BY id"

    def work(db):
        return [{"url": url, "title": title, "site": site, "lang": lang,
                 "headings": json.loads(headings), "text": text, "updated": updated, "fetched": fetched}
                for url, title, site, lang, headings, text, updated, fetched in db.execute(query)]
    return run(work)


# The index


def save_index(analyzer, docs, postings, vocabulary, made_from):
    """Puts a whole index in place of the old one, in one go: a reader sees the old
    one or the new one, never half of each."""
    def work(db):
        for table in ("docs", "postings", "vocabulary"):
            db.execute(f"DELETE FROM {table}")
        db.executemany("INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?)",
                       ((doc_id, d["url"], d["title"], d["site"], d["lang"], d["length"])
                        for doc_id, d in enumerate(docs)))
        db.executemany("INSERT INTO postings VALUES (?, ?, ?)",
                       ((word, doc_id, count) for word, found in postings.items() for doc_id, count in found))
        db.executemany("INSERT INTO vocabulary VALUES (?, ?)", vocabulary.items())
        db.executemany("INSERT OR REPLACE INTO meta VALUES (?, ?)",
                       (("analyzer", analyzer), ("index_of", made_from)))
    run(work)


def saved_index():
    """(analyzer, docs, vocabulary, version of the pages it was made from), or None.
    The vocabulary is small and asked for thousands of times when the words of the
    results are marked, so it is read into memory; the postings stay on disk."""
    def work(db):
        meta = dict(db.execute("SELECT key, value FROM meta"))
        if "index_of" not in meta:
            return None
        docs = [{"url": url, "title": title, "site": site, "lang": lang, "length": length}
                for url, title, site, lang, length in db.execute(
                    "SELECT url, title, site, lang, length FROM docs ORDER BY id")]
        vocabulary = dict(db.execute("SELECT word, pages FROM vocabulary"))
        return meta["analyzer"], docs, vocabulary, meta["index_of"]
    return run(work)


class Postings:
    """Looks words up in the postings on disk, like a dict would.

    Every thread gets its own connection. Each look also checks that the index on
    disk is still the one this object was made for: if another program saved a new
    one, the page numbers would no longer fit, so the answer is then "not found"
    until the engine has taken in the new pages."""
    QUERY = ("SELECT doc, count FROM postings WHERE word = ?1"
             " AND (SELECT value FROM meta WHERE key = 'index_of') = ?2")

    def __init__(self, made_from):
        self.made_from = made_from
        self.local = threading.local()

    def get(self, word, default=None):
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True, timeout=60)
        rows = self.local.db.execute(self.QUERY, (word, self.made_from)).fetchall()
        return [list(row) for row in rows] if rows else default

    def __getitem__(self, word):
        found = self.get(word)
        if found is None:
            raise KeyError(word)
        return found


def bring_in(files):
    """Moves pages from the .jsonl files Knight used before into the database.
    pages.jsonl holds the crawled pages; any other file holds added ones."""
    for file in map(Path, files):
        with file.open(encoding="utf-8") as lines:
            pages = [json.loads(line) for line in lines if line.endswith("\n")]
        add(pages, added=file.name != "pages.jsonl")
        print(f"{file.name}: {len(pages)} pages")


def find_dates():
    """Dates for the pages saved before Knight kept them, out of the downloaded copies:
    the date a page gives, and the day its copy was made."""
    import gzip
    import hashlib
    from .extract import page_date
    copies, changes = DATA / "html", []
    for url, fetched in run(lambda db: db.execute("SELECT url, fetched FROM pages").fetchall()):
        copy = copies / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.gz"
        if copy.exists():
            html = gzip.decompress(copy.read_bytes()).decode("utf-8", "replace")
            changes.append((page_date(html), date.fromtimestamp(copy.stat().st_mtime).isoformat(), url))
    run(lambda db: db.executemany("UPDATE pages SET updated = ?, fetched = ? WHERE url = ?", changes))
    dated = sum(1 for updated, _, _ in changes if updated)
    print(f"{len(changes)} pages have a downloaded copy, {dated} of them give a date")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Knight's database")
    parser.add_argument("--import", dest="files", nargs="+", metavar="FILE",
                        help="bring in pages from old .jsonl files")
    parser.add_argument("--dates", action="store_true", help="find dates for pages saved without them")
    args = parser.parse_args()
    if args.files:
        bring_in(args.files)
    if args.dates:
        find_dates()

    def counts(db):
        return {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("pages", "docs", "postings", "vocabulary")}
    for table, count in run(counts).items():
        print(f"{table:11} {count:>9,} rows")
    print(f"{DB.relative_to(DATA.parent)}: {DB.stat().st_size / 2**20:.0f} MB")


if __name__ == "__main__":
    main()
