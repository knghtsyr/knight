import unittest

from knight.index import Index
from knight.search import idf, search, word_score
from knight.text import simple


def page(title, text, headings=()):
    return {"url": "https://a.com/" + title, "title": title, "site": "t", "lang": "en",
            "headings": list(headings), "text": text}


class TextTest(unittest.TestCase):
    def test_splits_mixed_text_and_drops_tashkeel(self):
        self.assertEqual(simple("لغةُ بَرْمَجة Python، و list.append()"),
                         ["لغة", "برمجة", "python", "و", "list", "append"])

    def test_keeps_cpp_and_csharp(self):
        self.assertEqual(simple("C++ و C# و C"), ["c++", "و", "c#", "و", "c"])


class IndexTest(unittest.TestCase):
    def test_postings_count_words_and_weigh_titles(self):
        index = Index.build([page("loops", "for loops and loops"), page("x", "for")])
        self.assertEqual(index.postings["loops"], [[0, 2 + 5]])
        self.assertEqual(index.postings["for"], [[0, 1], [1, 1]])


class Bm25Test(unittest.TestCase):
    def test_matches_a_hand_calculation(self):
        # An average-length page has no length penalty: 2 * 3 * 2.2 / (3 + 1.2)
        self.assertAlmostEqual(word_score(3, 2.0, 100, 100), 13.2 / 4.2)

    def test_rare_words_weigh_more_and_never_negative(self):
        self.assertGreater(idf(100, 1), idf(100, 50))
        self.assertGreater(idf(100, 100), 0)

    def test_repetition_has_diminishing_returns(self):
        score = lambda count: word_score(count, 1, 100, 100)
        self.assertGreater(score(2) - score(1), score(11) - score(10))

    def test_shorter_page_wins_a_tie(self):
        index = Index.build([page("a", "json " + "filler " * 50), page("b", "json filler")])
        self.assertEqual([doc_id for _, doc_id, _ in search(index, "json")], [1, 0])

    def test_arabic_questions_prefer_arabic_pages_a_little(self):
        index = Index.build([page("a", "git x"), {**page("b", "git x"), "lang": "ar"}])
        self.assertEqual([doc_id for _, doc_id, _ in search(index, "git شرح")], [1, 0])
        self.assertEqual([doc_id for _, doc_id, _ in search(index, "git")], [0, 1])
        score, _, words = search(index, "git شرح")[0]
        self.assertAlmostEqual(score, sum(words.values()))

    def test_shares_add_up_and_unknown_words_find_nothing(self):
        index = Index.build([page("a", "read json file"), page("b", "json")])
        score, doc_id, words = search(index, "read json")[0]
        self.assertEqual(doc_id, 0)
        self.assertAlmostEqual(score, sum(words.values()))
        self.assertEqual(search(index, "zzz"), [])


if __name__ == "__main__":
    unittest.main()
