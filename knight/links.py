"""Importance from links: a page that many pages point to is probably worth more.

    python -m knight.links        show the most important pages of every site

This is PageRank, the idea Google started with. Imagine a reader who keeps clicking
links at random, and now and then gets bored and opens any other page. The share of
the time the reader spends on a page is its importance.

The search does not use it: on our 500 pages it made the answers worse. To see that,
run python -m knight.evaluate --links
"""
import sys
from collections import defaultdict

from .crawler import load_pages

FOLLOW = 0.85  # how often the reader follows a link instead of opening any page
ROUNDS = 50    # the numbers stop moving long before this


def links_between(pages):
    """For every page, the ids of the pages in our collection that its text points to."""
    address = {page.get("visited", page["url"]): doc_id for doc_id, page in enumerate(pages)}
    address |= {page["url"]: doc_id for doc_id, page in enumerate(pages)}
    return [sorted({address[url] for url in page.get("links", []) if url in address} - {doc_id})
            for doc_id, page in enumerate(pages)]


def importance(pages):
    """One number per page. The average of every site is 1.

    The bored reader stays on the same site. Our sites hardly link to each other, and
    some hardly link at all, so their pages can't be compared fairly across sites."""
    sites = defaultdict(list)
    for doc_id, page in enumerate(pages):
        sites[page["site"]].append(doc_id)
    links = [[to for to in found if pages[to]["site"] == pages[doc_id]["site"]]
             for doc_id, found in enumerate(links_between(pages))]
    rank = [1.0] * len(pages)
    for _ in range(ROUNDS):
        coming = [0.0] * len(pages)
        for doc_id, found in enumerate(links):
            for to in found:
                coming[to] += FOLLOW * rank[doc_id] / len(found)
        for members in sites.values():
            # What was not passed on by a link is spread over the whole site.
            rest = (len(members) - sum(coming[doc_id] for doc_id in members)) / len(members)
            for doc_id in members:
                rank[doc_id] = coming[doc_id] + rest
    return rank


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    pages = load_pages()
    rank, links = importance(pages), links_between(pages)
    pointed_at = {to for found in links for to in found}
    for site in dict.fromkeys(page["site"] for page in pages):
        members = [doc_id for doc_id, page in enumerate(pages) if page["site"] == site]
        print(f"\n{site}: {sum(len(links[doc_id]) for doc_id in members)} links, "
              f"{len(pointed_at.intersection(members))} of {len(members)} pages are pointed at")
        for doc_id in sorted(members, key=lambda doc_id: -rank[doc_id])[:5]:
            print(f"  {rank[doc_id]:5.1f}  {pages[doc_id]['title']}")


if __name__ == "__main__":
    main()
