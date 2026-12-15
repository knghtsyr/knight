import unittest

from knight.extract import extract
from knight.links import importance, links_between
from knight.sites import Site


def page(name, links=(), site="s", **more):
    return {"url": name, "site": site, "links": list(links), **more}


class LinksTest(unittest.TestCase):
    def test_only_links_in_the_text_are_kept(self):
        site = Site("t", "https://a.com", 1, [], "", "main")
        html = ("<nav><a href='/menu'>m</a></nav><main><p>see <a href='b#part'>b</a>, "
                "<a href='/x/b'>b again</a> and <a href='#top'>top</a></p></main>")
        found, every = extract(html, "https://a.com/x/a", site)
        self.assertEqual(found["links"], ["https://a.com/x/b"])
        self.assertIn("https://a.com/menu", every)  # the crawler still follows menus

    def test_links_go_to_known_pages_by_either_address(self):
        pages = [page("a", ["old", "b", "unknown", "a"]), page("b", visited="old"), page("c", ["a"])]
        self.assertEqual(links_between(pages), [[1], [], [0]])

    def test_a_page_many_point_to_is_more_important(self):
        rank = importance([page("a"), page("b", ["a"]), page("c", ["a"]), page("d", ["b"])])
        self.assertEqual(sorted(range(4), key=lambda doc_id: -rank[doc_id])[:2], [0, 1])
        self.assertAlmostEqual(rank[2], rank[3])
        self.assertAlmostEqual(sum(rank), 4)

    def test_a_site_without_links_is_not_held_back(self):
        rank = importance([page("a", ["b"]), page("b", ["a", "x"]), page("x", site="t"), page("y", site="t")])
        for number in rank[2:]:
            self.assertAlmostEqual(number, 1)


if __name__ == "__main__":
    unittest.main()
