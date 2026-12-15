"""Crawls any site you name, and the search page shows its pages while it works.

    python -m knight.spider                                  asks for everything
    python -m knight.spider https://example.com/docs/ --pages 100 --workers 5
    python -m knight.spider --from topics/sites.txt          addresses out of a file
    python -m knight.spider --roam 10                        finds 10 new sites by itself
    python -m knight.spider --list                           sites in the collection
    python -m knight.spider --forget example.com             take a site out again

It stays on the site, and inside the folder of the address: /docs/ above. Only with
--roam it goes on to other sites, the ones that our pages link to. Ctrl+C stops it. Running it again goes on where it stopped, as visited pages are on disk.
"""
import argparse
import hashlib
import html as html_lib
import ipaddress
import re
import socket
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import store
from .crawler import CACHE, MIN_TEXT, Frontier, load_pages, log
from .extract import extract, normalize_url
from .fetch import Fetcher
from .index import Index
from .sites import SITES, Site

PAGES_PER_SITE, WORKERS = 50, 5
FOUND_SITES, PAGES_PER_FOUND_SITE, FAMILY = 10, 10, 2  # for --roam
MAX_WORDS = 20_000  # for --roam: a longer page is a whole manual, too much for one result
MAX_SITEMAPS, MAX_SITEMAP_LINKS = 10, 5000
VISITS_PER_PAGE = 10  # give up on a site when fewer than one page in ten is worth keeping
# Not worth a request: files that aren't pages, the visitor's account, alphabetical lists.
SKIP = re.compile(
    r"\.(pdf|zip|gz|tar|rar|7z|exe|dmg|apk|iso|jpe?g|png|gif|webp|svg|ico|mp[34]|webm|avi|mov|css|js|"
    r"json|xml|rss|atom|txt|csv|docx?|xlsx?|pptx?|epub|woff2?|ttf)$"
    r"|/(login|logout|signin|sign-in|signup|sign-up|register|cart|checkout|account|wp-admin|cdn-cgi)(/|$)"
    r"|/(gen|py-mod)index(\.html)?$"
    r"|^/(?:wiki/)?(خاص|نقاش|مستخدم|ملف|تصنيف|قالب|مساعدة|بوابة|ويكي[^/:]*|ميدياويكي|وحدة|"
    r"Special|Talk|User|File|Category|Template|Help|Portal|Wiki[^/:]*|MediaWiki|Module)[^/]*:", re.I)

# Linked from everywhere, but not pages to read: social networks, shops, code, short links.
NOT_FOR_READING = set("""facebook.com twitter.com x.com youtube.com youtu.be instagram.com linkedin.com tiktok.com
reddit.com t.me t.co bit.ly discord.com discord.gg play.google.com apps.apple.com amazon.com github.com
gist.github.com gitlab.com web.archive.org archive.org doi.org npmjs.com pypi.org codesandbox.io codepen.io
jsfiddle.net wikidata.org search.worldcat.org vimeo.com addons.mozilla.org example.com example.org
example.net""".split())
PAGE_LANGUAGE = re.compile(r"<html[^>]*\slang\s*=\s*[\"']?([a-z]+)", re.I)


def name(host):
    return host.removeprefix("www.")


def family(host):
    return ".".join(host.split(".")[-2:])


def public(host):
    """Whether the name belongs to the open internet. A page could also link to the
    router at home or to a program on this computer, and those are none of our business."""
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z][a-z0-9-]+", host):  # no ports, passwords or bare numbers
        return False
    try:
        found = {answer[4][0] for answer in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except (OSError, UnicodeError):
        return False
    return bool(found) and all(ipaddress.ip_address(address).is_global for address in found)


def linked_sites(pages, taken):
    """[(site, its linked pages)] of sites we don't have. First come those that the most
    different sites link to, as one site may link to a friend from every page."""
    votes = {}
    for page in pages:
        here = urlsplit(page["url"]).netloc
        for link in page.get("links", ()):
            parts = urlsplit(link)
            if (name(parts.netloc) not in taken and name(parts.netloc) not in NOT_FOR_READING
                    and parts.netloc != here and not SKIP.search(unquote(parts.path))):
                sites, links = votes.setdefault(parts.netloc, (set(), Counter()))
                sites.add(here)
                links[link] += 1
    order = sorted(votes, key=lambda host: (-len(votes[host][0]), -votes[host][1].total(), host))
    return [(host, [link for link, _ in votes[host][1].most_common()]) for host in order]


class Target:
    """One address to crawl, with its own queue and its own count."""

    def __init__(self, address, quota):
        if "://" not in address:
            address = "https://" + address
        seed = normalize_url(address, address)
        if not seed or "." not in urlsplit(seed).netloc:
            raise ValueError(f"{address} should look like https://example.com/docs/, without a ? part")
        path = unquote(urlsplit(address).path)
        self.folder = path[:path.rfind("/") + 1] or "/"
        self.quota, self.saved, self.visits, self.failures = quota, 0, 0, 0
        self.frontier, self.skipped = Frontier(), Counter()
        self.started = self.done = False
        self.languages = {"ar", "en"}  # and the one of the address itself
        self.found, self.others = False, []  # found by --roam, and more of its pages to start from
        self.move(seed)
        # As typed, but with Arabic letters in the %D8 form that requests need.
        self.typed = quote(address.split("#")[0], safe="%/:?=&+,;@!$'()*~[]")

    @classmethod
    def from_links(cls, links, quota):
        target = cls(links[0], quota)
        target.folder, target.found, target.others = "/", True, links[1:]
        return target

    def move(self, url):
        """The site may live at another name than the one typed: www.example.com."""
        self.seed, self.typed, self.host = url, None, urlsplit(url).netloc
        known = next((site for site in SITES if urlsplit(site.base).netloc == self.host), None)
        # For the sites in sites.py we also know where exactly their text is.
        self.site = known or Site(name=name(self.host), base=f"https://{self.host}",
                                  quota=0, seeds=[], follow="", content="")

    def wants(self, url):
        parts = urlsplit(url)
        path = unquote(parts.path)
        # /docs/ itself is stored as /docs.
        inside = (path + "/").startswith(self.folder)
        return parts.netloc == self.host and inside and not SKIP.search(path)


class Spider:
    """Several workers take pages from the queues of all the sites."""

    def __init__(self, targets, pages, fresh=False, fetcher=Fetcher):
        self.targets, self.fresh = targets, fresh
        self.make_fetcher, self.fetchers = fetcher, {}
        self.changed = threading.Condition(threading.RLock())  # guards all the workers share
        self.busy, self.stopping = 0, False
        self.known = {page["url"] for page in pages}
        self.texts = {self.fingerprint(page) for page in pages}
        self.new = []

    @staticmethod
    def fingerprint(page):
        return hashlib.sha256(page["text"].encode()).digest()

    def fetcher(self, target):
        with self.changed:  # two addresses on one site share its one request per second
            if target.host not in self.fetchers:
                self.fetchers[target.host] = self.make_fetcher(f"https://{target.host}", CACHE, self.fresh)
            return self.fetchers[target.host]

    def run(self, workers):
        threads = [threading.Thread(target=self.work, daemon=True) for _ in range(workers)]
        for thread in threads:
            thread.start()
        try:
            while any(thread.is_alive() for thread in threads):
                time.sleep(0.05)
        except KeyboardInterrupt:
            log("\nStopping, the pages in progress are being finished...")
            with self.changed:
                self.stopping = True
                self.changed.notify_all()
            for thread in threads:
                thread.join(25)

    def work(self):
        while job := self.next_job():
            target, url = job
            try:
                if url:
                    self.visit(target, url)
                else:
                    self.start(target)
            except Exception as error:  # one strange page must not end the crawl
                target.skipped["errors"] += 1
                log(f"  x {unquote(url or target.seed)}: {type(error).__name__}: {error}")
            with self.changed:
                self.busy -= 1
                self.changed.notify_all()

    def next_job(self):
        """(site, page), or (site, None) to start a site, or None when all is done."""
        with self.changed:
            while not self.stopping:
                # The site whose turn comes first, so nobody sleeps while another site is free.
                for target in sorted(self.targets, key=lambda target: self.fetcher(target).next_slot):
                    first = not target.started
                    url = None if first or target.done else target.frontier.pop()
                    if first or url:
                        target.started = True
                        self.busy += 1
                        return target, url
                if not self.busy:  # nobody is left who could still find links
                    return None
                self.changed.wait()

    def start(self, target):
        html = status = None
        for _ in range(3):
            fetcher = self.fetcher(target)
            if not fetcher.robots.allowed(urlsplit(target.seed).path):
                log(f"  ! {target.host}: robots.txt doesn't allow this address, or can't be read")
                return
            status, html, redirect = fetcher.page(target.seed, target.typed)
            if not redirect:
                if html is None and target.others:  # an old link, try the next one
                    target.move(target.others.pop(0))
                    continue
                break
            if target.found and not self.same_owner(target, urlsplit(redirect).netloc):
                status = "it sends us to another site"
                break
            target.move(redirect)
            if not target.wants(redirect):  # the folder moved as well
                target.folder = unquote(urlsplit(redirect).path.rpartition("/")[0] + "/")
        if html is None:
            log(f"  ! {target.host}: {status}, so there is nothing to start from")
            return
        target.frontier.seen.add(target.seed)
        if not target.found and (language := PAGE_LANGUAGE.search(html[:5000])):
            target.languages.add(language[1].lower())
        self.consider(target, target.others)  # the pages that others link to go first
        self.take(target, target.seed, html)
        if not target.done and not target.found:
            self.read_sitemaps(target, fetcher)

    @staticmethod
    def same_owner(target, host):
        return host == target.host or (family(host) == family(target.host) and public(host))

    def read_sitemaps(self, target, fetcher):
        """The site's own list of its pages. A list may also point to more lists."""
        lists = list(fetcher.robots.sitemaps) or [f"https://{target.host}/sitemap.xml"]
        read, found = set(), 0
        while lists and len(read) < MAX_SITEMAPS and found < MAX_SITEMAP_LINKS and not self.stopping:
            url = lists.pop(0)
            if url in read or urlsplit(url).netloc != target.host:
                continue
            read.add(url)
            text = fetcher.sitemap(url)
            inside = [html_lib.unescape(loc) for loc in re.findall(r"<loc>\s*(\S+?)\s*</loc>", text)]
            if "<sitemapindex" in text:
                # Lists that name our folder first, as a big site has hundreds.
                lists += sorted(inside, key=lambda loc: target.folder.strip("/") not in loc)
            else:
                found += self.consider(target, [normalize_url(loc, url)
                                                for loc in inside[:MAX_SITEMAP_LINKS - found]])
        if found:
            log(f"  {target.host}: {found} more pages from the sitemap")

    def consider(self, target, links):
        """Queues the links we want. Returns how many were new."""
        with self.changed:
            before = len(target.frontier.seen)
            for link in links:
                if link and target.wants(link):
                    target.frontier.add(link)
            self.changed.notify_all()
            return len(target.frontier.seen) - before

    def visit(self, target, url):
        fetcher = self.fetcher(target)
        if not fetcher.robots.allowed(urlsplit(url).path):
            target.skipped["not allowed by robots.txt"] += 1
            return
        status, html, redirect = fetcher.page(url)
        if html is not None:
            target.failures = 0
            self.take(target, url, html)
        elif redirect:
            self.consider(target, [redirect])
        elif status != "not-html":
            target.skipped["errors"] += 1
            # A missing page is normal; a refusing or failing site is a sign to stop.
            target.failures = 0 if status in (404, 410) else target.failures + 1
            log(f"  x {status} {unquote(url)}")
            if target.failures >= 5:
                target.done = True
                log(f"  ! {target.host}: five failures in a row, stopping this site")

    def take(self, target, url, html):
        """Saves the page if it is worth it, and puts its links in the queue."""
        page, links = extract(html, url, target.site)
        self.consider(target, links)
        with self.changed:
            if target.done or (page and page["url"] in self.known and not self.fresh):
                return
            target.visits += 1
            language = PAGE_LANGUAGE.search(html[:5000])
            if language and language[1].lower() not in target.languages:
                target.skipped["another language"] += 1
            elif SKIP.search(unquote(urlsplit(url).path)):  # a list typed as the address
                target.skipped["only a list of pages"] += 1
            elif target.found and page and len(page["text"].split()) > MAX_WORDS:
                target.skipped["too long"] += 1
            elif not page or len(page["text"]) < MIN_TEXT:
                target.skipped["hardly any text"] += 1
            elif self.fingerprint(page) in self.texts:
                target.skipped["same text as another page"] += 1
            else:
                self.texts.add(self.fingerprint(page))
                self.known.add(page["url"])
                self.save(page)
                self.new.append(page)
                target.saved += 1
                log(f"  + {target.host} {target.saved}/{target.quota}  {page['title']}")
            if target.saved >= target.quota:
                target.done = True
            elif target.visits >= (target.quota * VISITS_PER_PAGE if target.saved else 0) + 25:
                target.done = True
                log(f"  ! {target.host}: too few of its pages are worth keeping, stopping this site")

    def save(self, page):
        store.add([page])  # one page at a time, so the engine shows it while we go on


def roam(spider, pages, count, quota, workers):
    """Goes on to `count` new sites that the pages link to. Sites that give nothing
    don't count, and what they are replaced by may also come from the new pages."""
    taken = {name(urlsplit(url).netloc) for url in spider.known}
    opened, families = [], Counter()
    while not spider.stopping and len(opened) < count * 4:
        missing = count - sum(target.saved > 0 for target in opened)
        batch = []
        for host, links in linked_sites(pages + spider.new, taken):
            if len(batch) >= missing:
                break
            taken.add(name(host))
            # Not twenty languages of one encyclopedia.
            if families[family(host)] < FAMILY and public(host):
                families[family(host)] += 1
                batch.append(Target.from_links(links, quota))
        if not batch:
            break
        log("\nFound " + ", ".join(target.host for target in batch))
        spider.targets = batch
        spider.run(workers)
        opened += batch
    return opened


def forget(site):
    """Takes a site out of the added pages. Returns how many pages it had."""
    site = name(site.removeprefix("https://").strip("/").lower())
    gone = [page["url"] for page in store.read(added=True)
            if name(urlsplit(page["url"]).netloc) == site]
    if gone:
        store.remove(gone)
    return len(gone)


def read_list(file):
    """The addresses in a text file, one per line. Lines with # are notes."""
    try:
        lines = Path(file).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as error:
        raise SystemExit(f"Can't read {file}: {error}")
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def ask():
    print("Which sites? One address per line, an empty line to start.")
    addresses = []
    while address := input(f"  {len(addresses) + 1}: ").strip():
        addresses.append(address)
    def number(question, usual):
        answer = input(f"{question} [{usual}]: ").strip()
        return int(answer) if answer.isdecimal() else usual

    count = number("How many pages from each?", PAGES_PER_SITE) if addresses else PAGES_PER_SITE
    sites = number("How many other sites may it find by itself?", 0 if addresses else FOUND_SITES)
    if not addresses and not sites:
        raise SystemExit("No address, nothing to do.")
    return addresses, count, number("How many workers?", WORKERS), sites


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Add any site to Knight")
    parser.add_argument("addresses", nargs="*", help="where to start, like https://example.com/docs/")
    parser.add_argument("--from", dest="file", metavar="FILE", help="more addresses, one per line")
    parser.add_argument("--pages", type=int, default=PAGES_PER_SITE, help="new pages from each address")
    parser.add_argument("--roam", type=int, nargs="?", const=FOUND_SITES, default=0, metavar="SITES",
                        help="go on to this many new sites, found through links")
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--fresh", action="store_true", help="download again and replace old versions")
    parser.add_argument("--list", action="store_true", help="show the sites in the collection")
    parser.add_argument("--forget", metavar="SITE", nargs="+", help="take added sites out again")
    args = parser.parse_args()
    if args.list:
        for site, count in Counter(urlsplit(page["url"]).netloc for page in load_pages()).most_common():
            print(f"{count:5}  {site}")
        return
    if args.forget:
        for site in args.forget:
            print(f"{site}: {forget(site)} pages taken out")
        Index.renew()
        return
    if args.file:
        args.addresses += read_list(args.file)
    given = args.addresses or args.roam
    addresses, count, workers, sites = (args.addresses, args.pages, args.workers, args.roam) if given else ask()
    workers = min(32, max(1, workers))
    try:
        targets = [Target(address, max(1, count)) for address in addresses]
    except ValueError as error:
        raise SystemExit(str(error))

    CACHE.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    pages = load_pages()
    spider = Spider(targets, pages, args.fresh)
    if targets:
        spider.run(workers)
    if sites > 0:
        # From the addresses just given, or else from everything we have.
        targets += roam(spider, [] if targets else pages, sites, PAGES_PER_FOUND_SITE, workers)
    log(f"\n{sum(target.saved for target in targets)} new pages in {time.monotonic() - started:.0f}s")
    for target in targets:
        skipped = ", ".join(f"{number} {why}" for why, number in target.skipped.items())
        log(f"  {target.host}: {target.saved} saved" + (f"; left out: {skipped}" if skipped else ""))
    Index.renew()


if __name__ == "__main__":
    main()
