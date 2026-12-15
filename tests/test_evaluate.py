import json
import unittest

from knight.evaluate import QUESTIONS, check, measure, place_of, totals
from knight.index import Index


class EvaluateTest(unittest.TestCase):
    def test_place_is_the_first_right_page_however_it_is_encoded(self):
        found = ["https://a.com/x", "https://a.com/%D8%A8", "https://a.com/y"]
        self.assertEqual(place_of(["https://a.com/y", "https://a.com/ب"], found), 2)
        self.assertIsNone(place_of(["https://a.com/z"], found))

    def test_totals_match_a_hand_calculation(self):
        score = totals([1, 2, 10, None])
        self.assertEqual((score["hit1"], score["hit5"]), (0.25, 0.5))
        self.assertAlmostEqual(score["mrr"], (1 + 0.5 + 0.1) / 4)

    def test_measure_and_mistyped_address(self):
        index = Index.build([{"url": f"https://a.com/{word}", "title": word, "site": "t", "lang": "en",
                              "headings": [], "text": word} for word in ("loops", "lists")])
        question = {"query": "lists", "pages": ["https://a.com/lists"]}
        self.assertEqual(measure(index, [question])[0][1], 1)
        with self.assertRaises(SystemExit):
            check([{"query": "x", "pages": ["https://a.com/typo"]}], index)

    def test_question_file_has_12_to_tune_on_and_8_held_back(self):
        sets = [question["set"] for question in json.loads(QUESTIONS.read_text(encoding="utf-8"))]
        self.assertEqual((sets.count("tune"), sets.count("final")), (12, 8))


if __name__ == "__main__":
    unittest.main()
