import unittest

from knight.index import Index
from knight.search import search
from knight.dictionary import MEANINGS
from knight.text import Analyzer

PAGES = ["بايثون لغة برمجة", "ملف في بايثون", "ملفات بايثون", "قانون", "الحلقات loops", "loop",
         "بحث اثناني وفرز بالمرج", "دمج ثنائي مرج"]


class ArabicTest(unittest.TestCase):
    def setUp(self):
        self.affixes = Analyzer.learn("affixes", PAGES)
        self.full = Analyzer.learn("dictionary", PAGES)

    def same(self, analyzer, *words):
        self.assertEqual(len({tuple(analyzer.words(word)) for word in words}), 1, words)

    def test_letters_people_mix_up(self):
        self.same(Analyzer("letters"), "الأخطاء", "الاخطاء", "الإخطاء")
        self.assertEqual(Analyzer("letters").words("٣ مكتبة"), ["3", "مكتبه"])

    def test_glued_letters_are_removed(self):
        self.same(self.affixes, "بايثون", "ببايثون", "بالبايثون", "والبايثون", "وببايثون", "هالبايثون")
        self.same(self.affixes, "ملف", "الملف", "للملف", "بملف", "ملفات", "والملفات")

    def test_letters_that_belong_to_the_word_stay(self):
        self.assertEqual(self.affixes.words("بايثون قانون"), ["بايثون", "قانون"])
        self.same(self.affixes, "برمجة", "البرمجة")
        self.assertNotEqual(self.affixes.words("برمجة"), self.affixes.words("رمجة"))

    def test_dictionary_joins_dialect_arabic_and_english(self):
        self.same(self.full, "لوب", "حلقة", "الحلقات", "loop", "loops")
        self.assertEqual(self.full.words("قاعدة البيانات"), ["database"])
        self.assertEqual(self.full.words("جافا سكريبت جافا"), ["javascript", "java"])

    def test_two_names_for_binary_search(self):
        self.same(self.full, "البحث الثنائي", "بحث اثناني", "بحث binary")
        self.same(self.full, "فرز بالدمج", "ترتيب بالمرج", "sort merge")

    def test_question_words_are_ignored_but_remember_what_was_typed(self):
        self.assertEqual(self.full.query("كيف بعمل لوب بالبايثون؟"),
                         [("loop", "لوب"), ("python", "بالبايثون")])
        self.assertEqual(self.full.query("شو هي قاعدة البيانات"), [("database", "قاعدة البيانات")])
        self.assertEqual([word for word, _ in self.full.query("ما هي")], ["ما", "هي"])
        self.assertEqual(self.full.query(""), [])

    def test_the_hamza_people_leave_out_at_the_end(self):
        self.same(Analyzer("letters"), "السماء", "السما")
        self.same(Analyzer("letters"), "زرقاء", "زرقا")
        self.assertNotEqual(Analyzer("letters").words("ماء"), Analyzer("letters").words("ما"))

    def test_dialect_words_written_another_way(self):
        self.same(self.full, "التلج", "الثلج", "ثلوج")
        self.same(self.full, "كتير", "كثير")
        self.assertEqual(self.full.query("قديش بتصير التلوج الصبح"), [("ثلج", "التلوج"), ("صباح", "الصبح")])

    def test_no_word_belongs_to_two_meanings(self):
        analyzer, seen = Analyzer("letters"), {}
        for meaning, variants in MEANINGS.items():
            for variant in [meaning, *variants]:
                words = tuple(analyzer.words(variant))
                self.assertIn(seen.setdefault(words, meaning), (meaning,), f"{variant}: {seen[words]} or {meaning}")

    def test_a_saved_vocabulary_gives_the_same_words(self):
        again = Analyzer("dictionary", self.full.vocabulary)
        self.assertEqual(again.words("وببايثون للملف"), self.full.words("وببايثون للملف"))

    def test_dialect_question_finds_the_english_page(self):
        index = Index.build([{"url": text, "title": text, "site": "t", "lang": "ar", "headings": [],
                              "text": text} for text in PAGES])
        self.assertEqual({doc for _, doc, _ in search(index, "كيف بعمل لوب")}, {4, 5})


if __name__ == "__main__":
    unittest.main()
