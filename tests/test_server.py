import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from knight import server, store
from knight.server import PAGE_SIZE, Engine
from knight.index import Index
from knight.snippet import snippet
from knight.text import simple


class SnippetTest(unittest.TestCase):
    def test_picks_the_window_with_the_best_words_and_marks_them(self):
        text = "json " + "filler " * 80 + "read the JSON file here"
        pieces = snippet(text, {"json": 1.0, "file": 2.0}, simple)
        self.assertEqual([piece for piece, hit in pieces if hit], ["JSON", "file"])
        self.assertEqual(pieces[0], ["… ", False])

    def test_tashkeel_does_not_hide_a_match_or_change_the_text(self):
        pieces = snippet("هذه بَرْمَجة سهلة", {"برمجة": 1.0}, simple)
        self.assertIn(["بَرْمَجة", True], pieces)
        self.assertEqual("".join(piece for piece, _ in pieces), "هذه بَرْمَجة سهلة")

    def test_prefers_an_explanation_to_a_list_of_terms(self):
        terms = "\n".join(f"term {n}" for n in range(20))
        text = f"{terms}\nmerge sort\n{terms}\nHere merge sort splits the list in two halves and joins them."
        shown = "".join(piece for piece, _ in snippet(text, {"merge": 1.0, "sort": 1.0}, simple))
        self.assertTrue(shown.startswith("Here merge sort splits"), shown)

    def test_shows_whole_sentences(self):
        text = "Skip this one. The array exists here and nothing else. " + "More words follow. " * 20
        shown = "".join(piece for piece, _ in snippet(text, {"array": 1.0}, simple))
        self.assertTrue(shown.startswith("The array exists"), shown)
        self.assertTrue(shown.endswith("follow."), shown)

    def test_a_very_long_sentence_is_cut_with_dots(self):
        text = "word " * 40 + "array " + "word " * 80
        shown = "".join(piece for piece, _ in snippet(text, {"array": 1.0}, simple))
        self.assertTrue(shown.startswith("… ") and shown.endswith(" …"), shown)

    def test_never_cuts_inside_a_number(self):
        text = "array " + "word " * 32 + "3.14 " + "word " * 40
        shown = "".join(piece for piece, _ in snippet(text, {"array": 1.0}, simple))
        self.assertTrue(shown.endswith("3.14 …"), shown)

    def test_words_that_hardly_count_are_not_highlighted(self):
        pieces = snippet("read it in csv", {"csv": 4.0, "in": 0.2}, simple)
        self.assertEqual([piece for piece, hit in pieces if hit], ["csv"])

    def test_lines_of_the_page_stay_apart(self):
        shown = "".join(piece for piece, _ in snippet("About array\nWhen using array objects.\nNext", {"array": 1.0}, simple))
        self.assertEqual(shown, "About array · When using array objects. Next")


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = Engine.__new__(Engine)
        self.engine.pages = [
            {"url": f"https://a.com/{n}", "title": f"t{n}", "site": "t", "headings": [],
             "lang": "ar" if n % 2 else "en", "text": "python"} for n in range(24)]
        self.engine.index = Index.build(self.engine.pages)

    def test_paging_and_language_filter(self):
        first = self.engine.answer("python")
        self.assertEqual((first["total"], len(first["results"])), (24, PAGE_SIZE))
        self.assertEqual(len(self.engine.answer("python", start=20)["results"]), 4)
        arabic = self.engine.answer("python", lang="ar")
        self.assertEqual(arabic["total"], 12)
        self.assertEqual({r["lang"] for r in arabic["results"]}, {"ar"})

    def test_new_pages_show_up_without_a_restart(self):
        page = {"url": "https://a.com/new", "title": "new", "site": "t", "headings": [], "lang": "en",
                "text": "pelican"}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            with patch.object(store, "DB", Path(folder) / "knight.db"):
                engine = Engine()
                self.assertEqual(engine.answer("pelican")["total"], 0)
                self.assertFalse(engine.refresh())
                store.add([page])
                self.assertTrue(engine.refresh())
                answer = engine.answer("pelican")
                self.assertEqual((answer["total"], answer["pages"]), (1, 1))

    def test_nothing_found(self):
        self.assertEqual(self.engine.answer("؟؟ zzz")["results"], [])


if __name__ == "__main__":
    unittest.main()
