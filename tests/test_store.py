import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from knight import store
from knight.crawler import load_pages
from knight.index import Index
from knight.search import search


def page(url, text, title="t"):
    return {"url": url, "title": title, "site": "s", "lang": "en", "headings": ["h"], "text": text}


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        patcher = patch.object(store, "DB", Path(folder.name) / "knight.db")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_newer_version_takes_the_old_ones_place(self):
        store.add([page("a", "old"), page("b", "two")])
        store.add([page("a", "new")])
        self.assertEqual([(p["url"], p["text"]) for p in store.read()], [("a", "new"), ("b", "two")])
        self.assertEqual(store.read()[0]["headings"], ["h"])

    def test_pages_keep_their_dates(self):
        store.add([{**page("a", "x"), "updated": "2024-05-01"}, page("b", "y")])
        first, second = store.read()
        self.assertEqual((first["updated"], second["updated"]), ("2024-05-01", None))
        self.assertRegex(second["fetched"], r"^\d{4}-\d{2}-\d{2}$")  # today, when not given

    def test_crawling_again_keeps_the_added_pages(self):
        store.replace_crawled([page("a", "one"), page("b", "two")])
        store.add([page("c", "three")])
        store.replace_crawled([page("b", "again")])
        self.assertEqual([(p["url"], p["text"]) for p in load_pages()], [("b", "again"), ("c", "three")])
        self.assertEqual([p["url"] for p in load_pages(added=False)], ["b"])

    def test_every_change_gives_a_new_version(self):
        first = store.version()
        store.add([page("a", "x")])
        second = store.version()
        store.remove(["a"])
        self.assertTrue(first < second < store.version())

    def test_the_saved_index_finds_the_same_as_a_new_one(self):
        store.add([page("a", "read a json file"), page("b", "json"), page("c", "loops", "json loops")])
        _, built = Index.renew()
        saved = Index.load()
        self.assertIsInstance(saved.postings, store.Postings)
        for query in ("json file", "loops", "nothing"):
            self.assertEqual(search(saved, query), search(built, query))

    def test_an_index_of_older_pages_is_not_used(self):
        store.add([page("a", "json")])
        Index.renew()
        saved = Index.load()
        store.add([page("b", "json")])
        self.assertIsNone(Index.load())
        _, index = Index.ready()  # builds it again
        self.assertEqual(len(index.docs), 2)
        # The one loaded before finds nothing now, rather than pages under wrong numbers.
        self.assertEqual(search(saved, "json"), [])


    def test_a_new_dictionary_means_a_new_index(self):
        store.add([page("a", "json")])
        Index.renew()
        with patch("knight.index.recipe", lambda analyzer: "another dictionary"):
            self.assertIsNone(Index.load())


if __name__ == "__main__":
    unittest.main()
