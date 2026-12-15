"""The inverted index: for every word, the pages it appears in and how often.

    python -m knight.index                 build the index and save it in data/knight.db
    python -m knight.index --word python   show what the index knows about a word
"""
import argparse
import hashlib
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import store
from .crawler import load_pages
from .text import ANALYZERS, BEST, Analyzer

# One occurrence in the title says more about a page than one in the text.
TITLE_WEIGHT = 5
HEADING_WEIGHT = 2


def recipe(analyzer):
    """The analyzer's name and a fingerprint of the files that turn text into words.
    A new word in the dictionary changes the words of the index, so an index saved
    with another recipe can't be used any more."""
    code = b"".join((Path(__file__).parent / name).read_bytes() for name in ("text.py", "dictionary.py"))
    return f"{analyzer} {hashlib.sha256(code).hexdigest()[:12]}"


class Index:
    def __init__(self, analyzer, docs, postings, vocabulary=None):
        self.analyzer = analyzer    # name of the text processing used
        self.docs = docs            # page id -> {url, title, site, lang, length}
        self.postings = postings    # word -> [[page id, count], ...], a dict or store.Postings
        self.text = Analyzer(analyzer, vocabulary)
        self.average_length = sum(d["length"] for d in docs) / max(1, len(docs))

    @classmethod
    def build(cls, pages, analyzer=BEST):
        pages = list(pages)
        text = Analyzer.learn(analyzer, (" ".join([page["title"], *page["headings"], page["text"]])
                                         for page in pages))
        analyze = text.words
        docs, postings = [], defaultdict(list)
        for doc_id, page in enumerate(pages):
            counts = Counter(analyze(page["text"]))
            for word in analyze(" ".join(page["headings"])):
                counts[word] += HEADING_WEIGHT
            for word in analyze(page["title"]):
                counts[word] += TITLE_WEIGHT
            for word, count in counts.items():
                postings[word].append([doc_id, count])
            docs.append({**{key: page[key] for key in ("url", "title", "site", "lang")},
                         "length": counts.total()})
        return cls(analyzer, docs, dict(postings), text.vocabulary)

    def save(self, made_from):
        """Into the database, with the version of the pages it was made from."""
        store.save_index(recipe(self.analyzer), self.docs, self.postings, self.text.vocabulary, made_from)

    @classmethod
    def load(cls, analyzer=BEST):
        """The saved index, if it was made from the pages as they are now, and with the
        same dictionary; else None.
        The postings of a word are read from disk only when a search asks for it."""
        saved = store.saved_index()
        if not saved or saved[0] != recipe(analyzer) or saved[3] != store.version():
            return None
        _, docs, vocabulary, made_from = saved
        return cls(analyzer, docs, store.Postings(made_from), vocabulary)

    @classmethod
    def renew(cls, analyzer=BEST):
        """Builds the index from the pages and saves it. Returns (pages, index)."""
        made_from = store.version()  # read first: pages that come later make it old
        pages = load_pages()
        index = cls.build(pages, analyzer)
        index.save(made_from)
        return pages, index

    @classmethod
    def ready(cls, analyzer=BEST):
        """The saved index, or a new one if the pages changed since. Returns (pages, index)."""
        index = cls.load(analyzer)
        return (load_pages(), index) if index else cls.renew(analyzer)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Knight's inverted index")
    parser.add_argument("--analyzer", choices=ANALYZERS, default=BEST)
    parser.add_argument("--word", help="look a word up instead of building")
    args = parser.parse_args()

    if args.word:
        _, index = Index.ready(args.analyzer)
        for word in index.text.words(args.word):
            found = sorted(index.postings.get(word, []), key=lambda posting: -posting[1])
            print(f"{word}: {len(found)} of {len(index.docs)} pages")
            for doc_id, count in found[:10]:
                print(f"  {count:4}  {index.docs[doc_id]['title']}")
        return

    started = time.perf_counter()
    _, index = Index.renew(args.analyzer)
    print(f"{len(index.docs)} pages, {len(index.postings)} different words, "
          f"{index.average_length:.0f} words per page on average, "
          f"{time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
