"""Measures accuracy on the questions in eval/questions.json.

    python -m knight.evaluate
    python -m knight.evaluate --compare      the totals after every step of knight/text.py
    python -m knight.evaluate --links        with the importance of knight/links.py mixed in
    python -m knight.evaluate --all          over all pages, to see what added sites did
    python -m knight.evaluate --general      the questions of eval/general.json, over all pages
    python -m knight.evaluate --dialect      questions in Levantine dialect, over all pages

Without --all only the pages of the four sites in sites.py count, so that sites you
add with the spider don't change the numbers.

Questions marked "tune" may be looked at one by one while improving the engine.
Questions marked "final" only show their totals, so nothing gets fitted to them.
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import unquote

from .crawler import load_pages
from .index import Index
from .links import importance
from .search import search
from .text import ANALYZERS, BEST

QUESTIONS = Path(__file__).parent.parent / "eval" / "questions.json"
GENERAL = QUESTIONS.with_name("general.json")  # about the pages of the lists in topics/
DIALECT = QUESTIONS.with_name("dialect.json")  # written the way people talk
DEPTH = 10  # a right page below the first results page counts as not found


def place_of(right_pages, found_urls):
    """Place of the first right page, counted from 1, or None."""
    right = {unquote(url) for url in right_pages}
    for place, url in enumerate(found_urls, 1):
        if unquote(url) in right:
            return place
    return None


def totals(places):
    """Hit@1, Hit@5 and MRR (the average of 1/place, with 0 for not found)."""
    count = len(places)
    return {"hit1": sum(place == 1 for place in places) / count,
            "hit5": sum(place is not None and place <= 5 for place in places) / count,
            "mrr": sum(1 / place for place in places if place) / count}


def check(questions, index):
    """A mistyped address would silently count as a wrong answer, so stop on it."""
    known = {unquote(doc["url"]) for doc in index.docs}
    missing = [url for question in questions for url in question["pages"] if unquote(url) not in known]
    if missing:
        raise SystemExit("Not in the index: " + ", ".join(missing))


def by_words(index, query, limit=DEPTH):
    return [doc_id for _, doc_id, _ in search(index, query, limit)]


def measure(index, questions, find=by_words):
    """Returns [(question, place, title of the first result)]. `find` gives page ids."""
    rows = []
    for question in questions:
        docs = [index.docs[doc_id] for doc_id in find(index, question["query"])]
        rows.append((question, place_of(question["pages"], [doc["url"] for doc in docs]),
                     docs[0]["title"] if docs else "-"))
    return rows


def show_totals(rows):
    for name, group in (("tune", ["tune"]), ("final", ["final"]), ("all", ["tune", "final"])):
        places = [place for question, place, _ in rows if question["set"] in group]
        if not places:
            continue
        score = totals(places)
        print(f"{name:<6} {len(places):>2} questions   Hit@1 {score['hit1']:.0%}   "
              f"Hit@5 {score['hit5']:.0%}   MRR {score['mrr']:.2f}")


def compare_links(questions):
    pages = load_pages(added=False)
    index, rank = Index.build(pages), importance(pages)
    for weight in (0, 0.02, 0.1, 0.3):  # 0 is the search as it is
        def find(index, query):
            # A weight of 0.1 gives a page ten times as important a 26% higher score.
            found = [(score * rank[doc_id] ** weight, doc_id)
                     for score, doc_id, _ in search(index, query, limit=None)]
            return [doc_id for _, doc_id in sorted(found, key=lambda item: (-item[0], item[1]))[:DEPTH]]
        print(f"\nweight of the links: {weight}")
        show_totals(measure(index, questions, find))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Measure search accuracy")
    parser.add_argument("--analyzer", choices=ANALYZERS, default=BEST)
    parser.add_argument("--totals", action="store_true", help="leave out the single questions")
    parser.add_argument("--compare", action="store_true", help="totals of every analyzer")
    parser.add_argument("--links", action="store_true", help="with and without the links")
    parser.add_argument("--all", action="store_true", help="search the added sites as well")
    parser.add_argument("--general", action="store_true", help="weather, geography and the like")
    parser.add_argument("--dialect", action="store_true", help="questions the way people talk")
    args = parser.parse_args()
    file = DIALECT if args.dialect else GENERAL if args.general else QUESTIONS
    questions = json.loads(file.read_text(encoding="utf-8"))
    if args.links:
        compare_links(questions)
        return
    if args.compare:
        pages = load_pages(added=False)
        for analyzer in ANALYZERS:
            print(f"\n{analyzer}")
            show_totals(measure(Index.build(pages, analyzer), questions))
        return
    index = Index.build(load_pages(added=args.all or args.general or args.dialect), args.analyzer)
    check(questions, index)
    rows = measure(index, questions)
    if not args.totals:
        for question, place, first in rows:
            if question["set"] == "tune":
                print(f"{question['id']:>2}. place {place or '-':<3} {question['query']}")
                if place != 1:
                    print(f"      first result was: {first}")
        print()
    show_totals(rows)


if __name__ == "__main__":
    main()
