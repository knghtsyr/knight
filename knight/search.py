"""BM25 ranking: gives every page a score for a query and sorts by it.

    python -m knight.search "python list append" --explain
    python -m knight.search                 asks for queries until an empty line
"""
import argparse
import math
import sys
from collections import Counter, defaultdict
from urllib.parse import unquote

from .extract import ARABIC
from .index import Index
from .text import ANALYZERS, BEST

K1 = 1.2   # how soon repeating a word stops adding to the score
B = 0.75   # how much long pages are held back: 0 not at all, 1 fully
# An Arabic question with "git" in it fits a whole English book about Git, so Arabic
# pages get a little more. Not much, as the only good answer may well be in English.
SAME_LANGUAGE = 1.1


def idf(total_docs, docs_with_word):
    """Rare words tell pages apart, so they are worth more than common ones."""
    return math.log(1 + (total_docs - docs_with_word + 0.5) / (docs_with_word + 0.5))


def word_score(count, rarity, length, average_length):
    """What one query word adds to one page."""
    length_penalty = 1 - B + B * length / average_length
    return rarity * count * (K1 + 1) / (count + K1 * length_penalty)


def search(index, query, limit=10):
    """Returns [(score, page id, {word: its share of the score})], best first."""
    shares, arabic = defaultdict(dict), ARABIC.search(query)
    for word, times in Counter(word for word, _ in index.text.query(query)).items():
        found = index.postings.get(word, [])
        rarity = idf(len(index.docs), len(found))
        for doc_id, count in found:
            length = index.docs[doc_id]["length"]
            shares[doc_id][word] = times * word_score(count, rarity, length, index.average_length)
            if arabic and index.docs[doc_id]["lang"] == "ar":
                shares[doc_id][word] *= SAME_LANGUAGE
    ranked = [(sum(words.values()), doc_id, words) for doc_id, words in shares.items()]
    ranked.sort(key=lambda result: (-result[0], result[1]))
    return ranked[:limit]


def show(index, query, limit, explain):
    results = search(index, query, limit)
    if not results:
        print("No results")
    for place, (score, doc_id, words) in enumerate(results, 1):
        doc = index.docs[doc_id]
        print(f"{place}. [{score:.2f}] {doc['title']}  ({doc['site']})\n     {unquote(doc['url'])}")
        if explain:
            parts = sorted(words.items(), key=lambda item: -item[1])
            print("     " + " + ".join(f"{word} {share:.2f}" for word, share in parts))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Search with BM25")
    parser.add_argument("query", nargs="*")
    parser.add_argument("--analyzer", choices=ANALYZERS, default=BEST)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--explain", action="store_true", help="show each word's share of the score")
    args = parser.parse_args()
    _, index = Index.ready(args.analyzer)
    if args.query:
        show(index, " ".join(args.query), args.limit, args.explain)
        return
    while query := input("\nsearch> ").strip():
        show(index, query, args.limit, args.explain)


if __name__ == "__main__":
    main()
