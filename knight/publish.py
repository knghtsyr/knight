"""Makes Knight a site of plain files, for GitHub Pages, which can't run Python.

    python -m knight.publish            builds the site in site/
    python -m knight.publish --branch   and saves it as the gh-pages branch, for GitHub

The page is the same, and web/engine.js does in the browser what the server does here.
The index is cut into small files, so a question only downloads the words it has.
Only the index goes out, with the title, address and first lines of every page, as
the engines of the nineties showed them, not the text of the pages: that belongs to
their sites.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .crawler import load_pages
from .extract import ARABIC
from .index import Index
from .search import B, K1, SAME_LANGUAGE
from .server import FILES, WEB
from .snippet import snippet
from .text import ENDINGS, FRONT, LETTERS, MARKS, SHORTEST

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BRANCH = "gh-pages"
# Words to keep out of the published index, one a line. It sits in data/, so it is not in git.
UNLISTED = ROOT / "data" / "unlisted.txt"
POSTING_FILES = 256    # about 1,100,000 postings: some 25 KB a file
VOCABULARY_FILES = 64  # about 175,000 words


def shard(word, files):
    """Which file holds a word: FNV-1a over its UTF-8 bytes, the same in engine.js."""
    number = 0x811C9DC5
    for byte in word.encode():
        number = ((number ^ byte) * 0x01000193) & 0xFFFFFFFF
    return number % files


def first_lines(text, analyze):
    """The start of the page, cut at the end of a sentence."""
    return "".join(piece for piece, _ in snippet(text, {}, analyze))


def text_rules(index):
    """What engine.js needs to turn a question into the words of the index, taken from
    text.py and search.py, so the two can't drift apart."""
    text = index.text
    return {
        "marks": MARKS.pattern, "front": FRONT.pattern, "arabic": ARABIC.pattern,
        "letters": {chr(source): chr(target) for source, target in LETTERS.items()},
        "endings": ENDINGS, "shortest": SHORTEST,
        "meanings": text.meanings,
        "pairs": {" ".join(words): meaning for words, meaning in text.pairs.items()},
        "ignored": sorted(text.ignored),
        "k1": K1, "b": B, "sameLanguage": SAME_LANGUAGE,
    }


def unlisted_words(index, path=UNLISTED):
    """The words of the list, in every form the index may keep them in."""
    if not path.exists():
        return set()
    words = {line.strip().lower() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
    return words | {index.text.form(word) for word in words}


def build_files(pages, index, out, unlisted=frozenset()):
    """Writes the index of `pages` into the folder `out`, without the words of `unlisted`."""
    left_out = lambda word: word in unlisted or index.text.form(word) in unlisted
    if out.exists():
        shutil.rmtree(out)
    (out / "p").mkdir(parents=True)
    (out / "v").mkdir()

    docs = []
    for doc, page in zip(index.docs, pages):
        docs.append([doc["url"], doc["title"], doc["lang"], doc["length"],
                     max(1, round(len(page["text"].split()) / 200)),  # minutes, as server.py
                     page.get("updated"), page.get("fetched"),
                     first_lines(page["text"], index.text.words)])
    write(out / "docs.json", {"count": len(docs), "averageLength": index.average_length,
                              "postingFiles": POSTING_FILES, "vocabularyFiles": VOCABULARY_FILES,
                              "docs": docs})
    write(out / "text.json", text_rules(index))

    # Postings as [page, count, page, count, ...], each page counted from the one before.
    postings = [{} for _ in range(POSTING_FILES)]
    for word, found in index.postings.items():
        if left_out(word):
            continue
        flat, last = [], 0
        for doc_id, count in sorted(found):
            flat += [doc_id - last, count]
            last = doc_id
        postings[shard(word, POSTING_FILES)][word] = flat
    for number, words in enumerate(postings):
        write(out / "p" / f"{number:02x}.json", words)

    vocabulary = [{} for _ in range(VOCABULARY_FILES)]
    for word, seen in index.text.vocabulary.items():
        if left_out(word):
            continue
        vocabulary[shard(word, VOCABULARY_FILES)][word] = seen
    for number, words in enumerate(vocabulary):
        write(out / "v" / f"{number:02x}.json", words)


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def build_site(pages, index, site=SITE):
    if site.exists():
        shutil.rmtree(site)
    site.mkdir()
    for path, (name, _) in FILES.items():
        target = site / ("index.html" if path == "/" else path.lstrip("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(WEB / name, target)
    # Tells app.js there is no server to ask, so it searches the files at once.
    page = site / "index.html"
    html = page.read_text(encoding="utf-8")
    assert html.count('<meta charset="utf-8">') == 1
    page.write_text(html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="knight" content="static">'),
                    encoding="utf-8")
    for licence in (WEB / "fonts").glob("OFL-*.txt"):
        shutil.copy2(licence, site / "fonts" / licence.name)
    (site / ".nojekyll").write_text("")  # serve the files as they are
    build_files(pages, index, site / "index", unlisted_words(index))


def save_branch(site=SITE, branch=BRANCH):
    """Commits the site as the only content of `branch`, without touching the files
    or the branch you work on: through a separate git index."""
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}

        def git(*args):
            return subprocess.run(["git", *args], cwd=ROOT, env=env, check=True,
                                  capture_output=True, text=True).stdout.strip()

        git("--work-tree", str(site), "add", "--all", "--force", ".")
        tree = git("write-tree")
        parent = subprocess.run(["git", "rev-parse", "--verify", "--quiet", branch], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip()
        commit = git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", "Publish the site")
        git("update-ref", f"refs/heads/{branch}", commit)
    return commit


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Build Knight as a site of plain files")
    parser.add_argument("--branch", action="store_true", help=f"also save it as the {BRANCH} branch")
    args = parser.parse_args()
    pages = load_pages()
    index = Index.build(pages)
    build_site(pages, index)
    size = sum(path.stat().st_size for path in SITE.rglob("*") if path.is_file())
    print(f"{len(pages)} pages, {len(index.postings)} words: {SITE.name}/ is {size / 1e6:.1f} MB")
    if args.branch:
        print(f"Saved as the {BRANCH} branch: {save_branch()[:7]}")


if __name__ == "__main__":
    main()
