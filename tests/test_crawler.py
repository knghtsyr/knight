import unittest

from knight.crawler import Frontier
from knight.extract import extract, normalize_url
from knight.robots import Robots
from knight.sites import SITES, Site


class RobotsTest(unittest.TestCase):
    def test_our_own_group_beats_the_star_group(self):
        robots = Robots.parse("User-agent: *\nDisallow: /\n\nUser-agent: KnightBot\nDisallow: /x",
                              "KnightBot")
        self.assertTrue(robots.allowed("/page"))
        self.assertFalse(robots.allowed("/x/1"))

    def test_other_bots_rules_are_ignored(self):
        robots = Robots.parse("User-agent: BadBot\nDisallow: /\nCrawl-delay: 9", "KnightBot")
        self.assertTrue(robots.allowed("/page"))
        self.assertEqual(robots.crawl_delay, 0)

    def test_agents_listed_together_share_rules(self):
        robots = Robots.parse("User-agent: A\nUser-agent: *\nCrawl-delay: 5\nDisallow: /x", "KnightBot")
        self.assertFalse(robots.allowed("/x"))
        self.assertEqual(robots.crawl_delay, 5)

    def test_longest_rule_wins(self):
        robots = Robots.parse("User-agent: *\nDisallow: /w/\nAllow: /w/load.php", "KnightBot")
        self.assertFalse(robots.allowed("/w/index.php"))
        self.assertTrue(robots.allowed("/w/load.php"))

    def test_wildcards_end_anchor_and_encoding(self):
        robots = Robots.parse("User-agent: *\nDisallow: /*/files/\nDisallow: /*.pdf$\n"
                              "Disallow: /wiki/%D8%AE%D8%A7%D8%B5:", "KnightBot")
        self.assertFalse(robots.allowed("/en/files/a"))
        self.assertFalse(robots.allowed("/a.pdf"))
        self.assertTrue(robots.allowed("/a.pdf.html"))
        self.assertFalse(robots.allowed("/wiki/خاص:بحث"))

    def test_empty_disallow_allows_everything_and_deny_all_nothing(self):
        self.assertTrue(Robots.parse("User-agent: *\nDisallow:", "KnightBot").allowed("/a"))
        self.assertFalse(Robots.deny_all().allowed("/a"))


class LinksAndTextTest(unittest.TestCase):
    def test_same_page_has_one_url(self):
        expected = normalize_url("https://a.com/wiki/بايثون", "https://a.com")
        self.assertEqual(normalize_url("/wiki/%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/#x",
                                       "https://a.com"), expected)
        self.assertIsNone(normalize_url("/p?action=edit", "https://a.com"))
        self.assertIsNone(normalize_url("mailto:a@b.c", "https://a.com"))

    def test_frontier_alternates_sections_and_never_repeats(self):
        frontier = Frontier()
        for path in ("java/1", "java/2", "java/1", "css/1"):
            frontier.add("https://a.com/tutorials/" + path)
        self.assertEqual([frontier.pop()[-6:] for _ in range(3)], ["java/1", "/css/1", "java/2"])
        self.assertIsNone(frontier.pop())

    def test_extract_keeps_code_together_and_drops_clutter(self):
        site = Site("t", "https://a.com", 1, [], "", "main", remove=[".ad"])
        page, links = extract(
            "<h1>عنوان</h1><main><p>نص عربي طويل</p><div class=ad>إعلان</div>"
            "<pre><span>list</span><span>.append</span></pre><a href='/b#x'>رابط</a></main>",
            "https://a.com/a", site)
        self.assertIn("list.append", page["text"])
        self.assertNotIn("إعلان", page["text"])
        self.assertEqual((page["title"], page["lang"]), ("عنوان", "ar"))
        self.assertEqual(links, ["https://a.com/b"])

    def test_title_comes_from_h1_or_tab_and_leaves_the_text(self):
        html = "<title>الحلقات في بايثون</title><main><h1>الحلقات</h1><p>شرح</p></main>"
        for tab_title, expected in ((False, "الحلقات"), (True, "الحلقات في بايثون")):
            site = Site("t", "https://a.com", 1, [], "", "main", tab_title=tab_title)
            page, _ = extract(html, "https://a.com/a", site)
            self.assertEqual((page["title"], page["text"]), (expected, "شرح"))

    def test_backwards_cpp_is_turned_around(self):
        site = Site("t", "https://a.com", 1, [], "", "main")
        page, _ = extract("<h1>المصفوفات في ++C</h1><main><p>لغة #C و C++ و #Cat</p></main>",
                          "https://a.com/a", site)
        self.assertEqual((page["title"], page["text"]), ("المصفوفات في C++", "لغة C# و C++ و #Cat"))

    def test_source_line_breaks_and_hidden_comments(self):
        site = Site("t", "https://a.com", 1, [], "", "main")
        page, _ = extract("<main><!-- hidden\nnote --><p>one\nsentence</p><pre>a = 1\nb = 2</pre></main>",
                          "https://a.com/a", site)
        self.assertEqual(page["text"], "one sentence\na = 1\nb = 2")

    def test_quotas_add_up_to_500(self):
        self.assertEqual(sum(site.quota for site in SITES), 500)


if __name__ == "__main__":
    unittest.main()
