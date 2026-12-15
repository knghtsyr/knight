import io
import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from knight import crawler, spider, store
from knight.extract import extract, page_date
from knight.fetch import Fetcher, _answer, _decode
from knight.robots import Robots
from knight.sites import Site
from knight.spider import Spider, Target

UNKNOWN = Site("a.com", "https://a.com", 0, [], "", "")


def html(title, *links, words=120):
    text = f"{title} " * words
    menu = "".join(f"<a href='{link}'>x</a>" for link in links)
    return f"<h1>{title}</h1><nav>{menu}</nav><main><p>{text}</p></main>"


def page(address, *links):
    return {"url": "https://" + address, "text": address, "links": ["https://" + link for link in links]}


class FakeFetcher:
    """Answers from a dictionary: address -> html, or a status, or ("to", address)."""
    web, robots_txt, maps, asked = {}, "", {}, []

    def __init__(self, base, cache, fresh):
        self.robots, self.next_slot = Robots.parse(self.robots_txt, "KnightBot"), 0

    def page(self, url, typed=None):
        self.asked.append(url)
        answer = self.web.get(url, 404)
        if isinstance(answer, tuple):
            return 301, None, answer[1]
        return (200, answer, None) if isinstance(answer, str) else (answer, None, None)

    def sitemap(self, url):
        return self.maps.get(url, "")


class SpiderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patcher in (patch.object(store, "DB", Path(folder.name) / "knight.db"),
                        patch.object(spider, "log", lambda message: None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def crawl(self, web, *addresses, quota=50, pages=(), robots="", maps={}, fresh=False):
        self.fetcher = type("F", (FakeFetcher,), {"web": web, "robots_txt": robots, "maps": maps, "asked": []})
        self.targets = [Target(address, quota) for address in addresses]
        Spider(self.targets, pages, fresh, self.fetcher).run(workers=4)
        return sorted(page["url"] for page in crawler.load_pages())

    def test_follows_links_but_stays_in_the_folder_of_the_address(self):
        web = {"https://a.com/docs": html("home", "/docs/one", "/shop", "https://b.com/docs/x", "/docs/f.pdf"),
               "https://a.com/docs/one": html("one", "/docs/two"), "https://a.com/docs/two": html("two"),
               "https://a.com/shop": html("shop"), "https://b.com/docs/x": html("other")}
        self.assertEqual(self.crawl(web, "a.com/docs/"),
                         ["https://a.com/docs", "https://a.com/docs/one", "https://a.com/docs/two"])
        self.assertNotIn("https://a.com/docs/f.pdf", self.fetcher.asked)

    def test_a_list_gives_links_but_is_no_result(self):
        web = {"https://a.com/Category:Rivers": html("list", "/nile", "/Category:Seas"), "https://a.com/nile": html("nile")}
        self.assertEqual(self.crawl(web, "a.com/Category:Rivers"), ["https://a.com/nile"])
        self.assertNotIn("https://a.com/Category:Seas", self.fetcher.asked)

    def test_only_the_languages_that_were_asked_for(self):
        web = {"https://a.com/": '<html lang="en">' + html("home", "/es", "/ar"), "https://a.com/ar": '<html lang="ar">' + html("ar"),
               "https://a.com/es": '<html lang="es-MX">' + html("es"), "https://a.com/es/mas": '<html lang="es">' + html("mas")}
        self.assertEqual(self.crawl(web, "a.com"), ["https://a.com/", "https://a.com/ar"])
        store.remove([page["url"] for page in store.read()])
        web["https://a.com/es"] = '<html lang="es">' + html("es", "/es/mas")
        self.assertEqual(self.crawl(web, "a.com/es/"), ["https://a.com/es", "https://a.com/es/mas"])

    def test_stops_at_the_wanted_number_even_with_many_workers(self):
        web = {"https://a.com/": html("home", *(f"/{n}" for n in range(30)))}
        web |= {f"https://a.com/{n}": html(f"page{n}") for n in range(30)}
        self.assertEqual(len(self.crawl(web, "https://a.com", quota=7)), 7)

    def test_robots_txt_is_obeyed(self):
        web = {"https://a.com/": html("home", "/private/x", "/open"), "https://a.com/open": html("open"),
               "https://a.com/private/x": html("secret")}
        found = self.crawl(web, "a.com", robots="User-agent: *\nDisallow: /private")
        self.assertEqual(found, ["https://a.com/", "https://a.com/open"])
        self.assertNotIn("https://a.com/private/x", self.fetcher.asked)
        store.remove([page["url"] for page in store.read()])
        self.assertEqual(self.crawl(web, "a.com", robots="User-agent: *\nDisallow: /"), [])
        self.assertEqual(self.fetcher.asked, [])

    def test_sitemaps_and_lists_of_sitemaps(self):
        maps = {"https://a.com/all.xml": "<sitemapindex><loc>https://a.com/s1.xml</loc></sitemapindex>",
                "https://a.com/s1.xml": "<urlset><url><loc> https://a.com/hidden </loc></url></urlset>"}
        web = {"https://a.com/": html("home"), "https://a.com/hidden": html("hidden")}
        found = self.crawl(web, "a.com", robots="Sitemap: https://a.com/all.xml", maps=maps)
        self.assertEqual(found, ["https://a.com/", "https://a.com/hidden"])

    def test_moves_along_when_the_site_has_another_name(self):
        web = {"https://a.com/": ("to", "https://www.a.com/ar"), "https://www.a.com/ar": html("home", "/about"),
               "https://www.a.com/about": html("about")}
        self.assertEqual(self.crawl(web, "a.com"), ["https://www.a.com/about", "https://www.a.com/ar"])

    def test_known_and_repeated_and_empty_pages_are_left_out(self):
        web = {"https://a.com/": html("home", "/same", "/short", "/old"), "https://a.com/same": html("home"),
               "https://a.com/short": html("short", words=2), "https://a.com/old": html("old", "/behind"),
               "https://a.com/behind": html("behind")}
        known = [{"url": "https://a.com/old", "text": "before"}]
        self.assertEqual(self.crawl(web, "a.com", pages=known), ["https://a.com/", "https://a.com/behind"])
        self.assertEqual(dict(self.targets[0].skipped), {"same text as another page": 1, "hardly any text": 1})

    def test_fresh_replaces_the_old_version(self):
        self.crawl({"https://a.com/": html("before")}, "a.com")
        self.crawl({"https://a.com/": html("after")}, "a.com", pages=crawler.load_pages(), fresh=True)
        self.assertEqual([page["title"] for page in crawler.load_pages()], ["after"])

    def test_a_site_without_text_is_left_early(self):
        web = {"https://a.com/": html("home", *(f"/{n}" for n in range(90)), words=1)}
        web |= {f"https://a.com/{n}": html(f"page{n}", words=1) for n in range(90)}
        self.assertEqual(self.crawl(web, "a.com"), [])
        self.assertLess(len(self.fetcher.asked), 35)

    def test_a_failing_site_is_left_alone_and_others_go_on(self):
        web = {"https://a.com/": html("home", *(f"/{n}" for n in range(40))),
               "https://b.com/": html("fine", "/more"), "https://b.com/more": html("more")}
        web |= {f"https://a.com/{n}": 500 for n in range(40)}
        self.assertEqual(self.crawl(web, "a.com", "b.com"),
                         ["https://a.com/", "https://b.com/", "https://b.com/more"])
        self.assertLess(sum(url.startswith("https://a.com") for url in self.fetcher.asked), 12)

    def roam(self, web, pages, count, quota=5):
        self.fetcher = type("F", (FakeFetcher,), {"web": web, "asked": []})
        going = Spider([], pages, False, self.fetcher)
        with patch.object(spider, "public", lambda host: "home" not in host):
            opened = spider.roam(going, pages, count, quota, workers=3)
        return [target.host for target in opened if target.saved]

    def test_roams_to_the_sites_most_others_link_to(self):
        pages = [page("a.com/1", "b.com/x", "c.com/y", "www.youtube.com/v"), page("a.com/2", "b.com/x", "b.com/z"),
                 page("d.com/1", "c.com/y", "www.a.com/3")]
        web = {"https://b.com/x": html("bx"), "https://b.com/z": html("bz"), "https://c.com/y": html("cy", "/more"),
               "https://c.com/more": html("more"), "https://www.youtube.com/v": html("video")}
        self.assertEqual(self.roam(web, pages, 1), ["c.com"])
        self.assertEqual(sorted(p["url"] for p in crawler.load_pages()), ["https://c.com/more", "https://c.com/y"])
        self.assertEqual(sorted(self.roam(web, pages, 9)), ["b.com", "c.com"])
        self.assertNotIn("https://www.youtube.com/v", self.fetcher.asked)

    def test_a_site_that_gives_nothing_is_replaced(self):
        pages = [page("a.com/1", "b.com/gone", "b.com/old", "c.com/x", "d.com/x")]
        french = html("fr").replace("<h1>", "<html lang='fr-FR'><h1>", 1)
        web = {"https://b.com/old": french, "https://c.com/x": html("cx", "https://e.com/x"), "https://e.com/x": html("ex")}
        self.assertEqual(self.roam(web, pages, 1), ["c.com"])
        self.assertIn("https://b.com/old", self.fetcher.asked)

    def test_leaves_out_whole_manuals(self):
        web = {"https://b.com/x": html("long", "/y", words=20_001), "https://b.com/y": html("short")}
        self.roam(web, [page("a.com/1", "b.com/x")], 1)
        self.assertEqual([p["url"] for p in crawler.load_pages()], ["https://b.com/y"])

    def test_goes_on_from_the_new_pages_too(self):
        inside = html("one").replace("</main>", "<a href='https://c.com/x'>x</a></main>")
        web = {"https://b.com/x": inside, "https://c.com/x": html("two")}
        self.assertEqual(self.roam(web, [page("a.com/1", "b.com/x")], 5), ["b.com", "c.com"])

    def test_never_leaves_the_open_internet(self):
        pages = [page("a.com/1", "router.home.com/x", "b.com/x", "c.com/x")]
        web = {"https://b.com/x": ("to", "https://home.b.com/x"), "https://c.com/x": ("to", "https://d.com/x"),
               "https://home.b.com/x": html("secret"), "https://d.com/x": html("other")}
        self.assertEqual(self.roam(web, pages, 5), [])
        self.assertEqual(sorted(self.fetcher.asked), ["https://b.com/x", "https://c.com/x"])

    def test_public(self):
        def answers(*addresses):
            return patch.object(spider.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (x, 443)) for x in addresses])

        with answers("93.184.215.14"):
            self.assertTrue(spider.public("a.com"))
            for wrong in ("localhost", "a.com:8080", "me:pw@a.com", "93.184.215.14", "[::1]"):
                self.assertFalse(spider.public(wrong), wrong)
        for address in ("127.0.0.1", "192.168.1.1", "10.0.0.5", "169.254.169.254", "::1", "fe80::1"):
            with answers("93.184.215.14", address):
                self.assertFalse(spider.public("a.com"), address)

    def test_only_a_few_from_one_family(self):
        pages = [page("a.com/1", *(f"{n}.wiki.org/x" for n in "bcdef"))]
        web = {f"https://{n}.wiki.org/x": html(n) for n in "bcdef"}
        self.assertEqual(len(self.roam(web, pages, 5)), spider.FAMILY)

    def test_forget_takes_out_one_site(self):
        self.crawl({"https://a.com/": html("first"), "https://www.b.com/": html("second")}, "a.com", "www.b.com")
        self.assertEqual(spider.forget("https://b.com/"), 1)
        self.assertEqual([page["url"] for page in crawler.load_pages()], ["https://a.com/"])


    def test_a_menu_on_every_page_is_left_out(self):
        pages = [{"url": f"https://a.com/{n}", "title": f"{n}", "headings": [], "text": f"Chapters\nOne\nTwo\npage {n}\nfn main() {{\nend {n}\nNext"}
                 for n in range(8)]
        self.assertEqual(crawler.without_menus(pages)[3]["text"], "page 3\nfn main() {\nend 3")
        self.assertEqual(crawler.without_menus(pages[:7]), pages[:7])  # too few to judge
        same = [{"url": f"https://a.com/{n}", "title": f"{n}", "headings": [], "text": "all\nthe same"} for n in range(8)]
        self.assertEqual(crawler.without_menus(same), same)

    def test_one_title_for_all_pages_gets_the_chapter(self):
        pages = [{"url": f"https://a.com/{n}", "title": "HTML", "headings": [f"Part {n}"], "text": f"{n}"} for n in range(8)]
        self.assertEqual(crawler.without_menus(pages)[2]["title"], "Part 2 - HTML")
        self.assertEqual(crawler.without_menus(pages[:5])[2]["title"], "HTML")

    def test_addresses(self):
        self.assertEqual(Target("Example.com", 1).seed, "https://example.com/")
        self.assertTrue(Target("https://ar.wikipedia.org/wiki/جبر", 1).site.remove)
        self.assertFalse(Target("https://en.wikipedia.org/wiki/A", 1).wants("https://en.wikipedia.org/wiki/Talk:A"))
        wiki = Target("https://ar.wikibooks.org/wiki/", 1)
        self.assertFalse(wiki.wants("https://ar.wikibooks.org/wiki/ويكي_كتب:كشاف"))
        self.assertTrue(wiki.wants("https://ar.wikibooks.org/wiki/ويكي"))
        self.assertEqual(Target("https://a.com/جبر/#b", 1).typed, "https://a.com/%D8%AC%D8%A8%D8%B1/")
        self.assertEqual(Target("https://a.com/%D8%AC", 1).typed, "https://a.com/%D8%AC")
        for wrong in ("", "hello", "https://a.com/?id=3", "ftp://a.com/"):
            with self.assertRaises(ValueError):
                Target(wrong, 1)


class ListTest(unittest.TestCase):
    def test_addresses_from_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "list.txt")
            file.write_text("\ufeff# Weather\n\nhttps://a.com/\n  b.com \n", encoding="utf-8")
            self.assertEqual(spider.read_list(file), ["https://a.com/", "b.com"])
            with self.assertRaises(SystemExit):
                spider.read_list(Path(folder, "missing.txt"))


class UnknownSiteTest(unittest.TestCase):
    def test_finds_the_text_without_settings(self):
        page, links = extract("<title>tab</title><header><a href='/m'>menu</a></header><aside>ads</aside>"
                              "<article><header><h1>Real title</h1></header><p>" + "the text " * 40 + "</p></article>",
                              "https://a.com/x", UNKNOWN)
        self.assertEqual(page["title"], "Real title")
        self.assertTrue(page["text"].startswith("the text") and "menu" not in page["text"] and "ads" not in page["text"])
        self.assertEqual(links, ["https://a.com/m"])

    def test_a_wiki_without_its_tabs_and_edit_links(self):
        page, _ = extract("<main><h1>T</h1><div>54 languages</div><div id='mw-content-text'><div class='mw-parser-output'>"
                          "<h2>Part<span class='mw-editsection'>[edit]</span></h2><p>" + "the text " * 40 +
                          "</p></div></div></main>", "https://a.com/wiki/T", UNKNOWN)
        self.assertTrue(page["text"].startswith("Part\nthe text"), page["text"][:40])
        self.assertEqual(page["title"], "T")

    def test_the_name_of_the_site_is_not_the_title(self):
        text = "<div><h1>The Book</h1></div><main><p>" + "the text " * 40 + "</p></main>"
        for tab, title in (("Loops - The Book", "Loops"), ("The Book", "The Book"), ("Other", "The Book")):
            self.assertEqual(extract(f"<title>{tab}</title>" + text, "https://a.com/x", UNKNOWN)[0]["title"], title)

        article = "<article><h1>The Moon</h1><p>" + "the text " * 40 + "</p></article>"
        self.assertEqual(extract("<title>Space Site - The Moon</title>" + article, "https://a.com/x", UNKNOWN)[0]["title"], "The Moon")

    def test_the_wishes_of_a_page_are_respected(self):
        text = html("t", "/b")
        self.assertIsNone(extract("<meta name=Robots content=noindex>" + text, "https://a.com/", UNKNOWN)[0])
        self.assertEqual(extract("<meta name=robots content='index, nofollow'>" + text, "https://a.com/", UNKNOWN)[1], [])
        self.assertEqual(extract("<a rel=nofollow href=/x>x</a>" + text, "https://a.com/", UNKNOWN)[1], ["https://a.com/b"])

    def test_links_are_relative_to_the_base(self):
        _, links = extract("<base href='https://a.com/docs/'>" + html("t", "intro"), "https://a.com/docs", UNKNOWN)
        self.assertEqual(links, ["https://a.com/docs/intro"])


class FetcherTest(unittest.TestCase):
    def test_a_slash_at_the_end_is_the_same_page(self):
        class Opener:
            asked = []

            def open(self, request, timeout):
                self.asked.append(request.full_url)
                headers = Message()
                if not request.full_url.endswith("/"):
                    headers["Location"] = "/docs/"
                    raise urllib.error.HTTPError(request.full_url, 301, "moved", headers, io.BytesIO())
                headers["Content-Type"] = "text/html"
                answer = io.BytesIO(b"<a href=intro>x</a>")
                answer.headers = headers
                return answer

        with tempfile.TemporaryDirectory() as folder:
            fetcher = Fetcher("https://a.com", Path(folder))
            fetcher.opener, fetcher.delay = Opener(), 0
            for _ in range(2):  # the second time from disk
                status, text, redirect = fetcher.page("https://a.com/docs")
                self.assertEqual((status, redirect), (200, None))
                self.assertEqual(extract(text, "https://a.com/docs", UNKNOWN)[1], ["https://a.com/docs/intro"])
            self.assertEqual(Opener.asked, ["https://a.com/docs", "https://a.com/docs/"])

    def test_an_address_that_only_exists_with_the_slash(self):
        class Opener:
            def open(self, request, timeout):
                if not request.full_url.endswith("/"):
                    raise urllib.error.HTTPError(request.full_url, 404, "none", Message(), io.BytesIO())
                answer = io.BytesIO(b"<p>book")
                answer.headers = Message()
                answer.headers["Content-Type"] = "text/html"
                return answer

        with tempfile.TemporaryDirectory() as folder:
            fetcher = Fetcher("https://a.com", Path(folder))
            fetcher.opener, fetcher.delay = Opener(), 0
            target = Target("https://a.com/book/", 1)
            self.assertEqual(target.seed, "https://a.com/book")
            self.assertEqual(fetcher.page(target.seed)[0], 404)
            self.assertEqual(fetcher.page(target.seed, target.typed)[0], 200)

    def test_a_page_that_only_sends_on(self):
        stub = "<meta http-equiv='refresh' content='0; url=/book/one'><h1>Redirecting</h1>"
        self.assertEqual(_answer(stub, "https://a.com/1"), (302, None, "https://a.com/book/one"))
        self.assertEqual(_answer(stub, "https://a.com/book/one")[0], 200)  # only refreshes itself
        self.assertEqual(_answer(stub + "text " * 900, "https://a.com/1")[0], 200)

    def test_encoding_from_the_page_itself(self):
        body = "<meta charset='windows-1256'>مرحبا".encode("windows-1256")
        self.assertIn("مرحبا", _decode(body, None))
        self.assertIn("é", _decode("é".encode(), "no-such-encoding"))


class DateTest(unittest.TestCase):
    def test_the_date_of_the_last_change_comes_first(self):
        html = ('<script type="application/ld+json">{"datePublished":"2005-06-11T12:37:57Z",'
                '"dateModified":"2025-03-04T10:00:00Z"}</script>')
        self.assertEqual(page_date(html), "2025-03-04")
        self.assertEqual(page_date('<time datetime="2023-01-07 20:29:00">'), "2023-01-07")

    def test_dates_written_in_words(self):
        self.assertEqual(page_date("<p>Last updated on Dec 14, 2025 (09:00 UTC).</p>"), "2025-12-14")
        self.assertEqual(page_date('<meta itemprop="dateModified" content="١٣:٥٧ ، ٤ أكتوبر ٢٠٢١">'), "2021-10-04")

    def test_dates_that_cant_be_true_are_left_out(self):
        self.assertIsNone(page_date('{"dateModified":"1444-12-01T04:00:00"}'))  # another calendar
        self.assertIsNone(page_date('{"dateModified":"2999-01-01"}'))
        self.assertIsNone(page_date('<meta property="article:modified_time" content="1797291174">'))
        self.assertIsNone(page_date("<p>no date</p>"))


if __name__ == "__main__":
    unittest.main()
