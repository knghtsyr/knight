"""web/engine.js must search like knight/search.py, as GitHub Pages only has the first."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from knight.index import Index
from knight.publish import build_files, shard, unlisted_words
from knight.search import search

RUNNER = Path(__file__).with_name("engine_runner.mjs")
NODE = shutil.which("node")

PAGES = [
    ("الحلقات في بايثون", "ar", "تستخدم الحلقات في بايثون لتكرار الأوامر. حلقة for وحلقة while."),
    ("لماذا لون السماء أزرق", "ar", "يبدو لون السماء أزرق بسبب تشتت الضوء في الغلاف الجوي."),
    ("Loops in Python", "en", "A for loop repeats code. Python loops go over lists and strings."),
    ("C++ and C# basics", "en", "C++ and C# are languages. The constructor builds an object."),
    ("البرمجة بلغة جافاسكربت", "ar", "المصفوفات في جافاسكربت والبرمجة للمبتدئين، وبالمصفوفات نحفظ القيم."),
    ("Git book", "en", "git commit saves your work. git log shows the commits."),
]
QUESTIONS = ["كيف بعمل لوب بالبايثون", "ليش السما زرقا", "python loop", "c++", "C#", "constructor",
             "ما هي", "toString __proto__", "المصفوفات بالجافاسكربت", "كيف بعمل commit ب git",
             "بالبرمجة", "", "loops loops python"]


def run(site, questions):
    done = subprocess.run([NODE, str(RUNNER), str(site)], input=json.dumps(questions),
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(done.stdout)


@unittest.skipUnless(NODE, "needs Node.js")
class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pages = [{"url": f"https://a.com/{n}", "title": title, "site": "a", "lang": lang,
                  "headings": [], "text": text, "updated": None, "fetched": "2026-12-15"}
                 for n, (title, lang, text) in enumerate(PAGES)]
        cls.index = Index.build(pages)
        cls.folder = tempfile.TemporaryDirectory()
        cls.site = Path(cls.folder.name)
        build_files(pages, cls.index, cls.site / "index")
        cls.answers = run(cls.site, QUESTIONS)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_ranks_like_python(self):
        for question, answer in zip(QUESTIONS, self.answers):
            ranked = search(self.index, question, limit=None)
            with self.subTest(question=question):
                self.assertEqual(answer["total"], len(ranked))
                self.assertEqual([doc for doc, _ in answer["best"]], [doc for _, doc, _ in ranked[:10]])
                for (_, score), (expected, _, _) in zip(answer["best"], ranked):
                    self.assertAlmostEqual(score, expected, places=9)

    def test_reads_the_question_like_python(self):
        answer = self.answers[QUESTIONS.index("كيف بعمل لوب بالبايثون")]
        self.assertEqual(answer["shown"][0], "الحلقات في بايثون")
        self.assertEqual({typed for typed, _ in answer["words"]}, {"لوب", "بالبايثون"})

    def test_words_of_objects_are_only_words(self):
        for question in ("constructor", "toString __proto__"):
            self.assertEqual(self.answers[QUESTIONS.index(question)]["total"],
                             len(search(self.index, question, limit=None)))

    def test_unlisted_words_stay_out_of_the_files(self):
        with tempfile.TemporaryDirectory() as folder:
            listed = Path(folder) / "unlisted.txt"
            listed.write_text("Python\n", encoding="utf-8")
            pages = [{"url": "https://a.com/1", "title": "Python loops", "site": "a", "lang": "en",
                      "headings": [], "text": "python loops", "updated": None, "fetched": None}]
            index = Index.build(pages)
            build_files(pages, index, Path(folder) / "index", unlisted_words(index, listed))
            files = "".join(path.read_text(encoding="utf-8")
                            for kind in ("p", "v") for path in (Path(folder) / "index" / kind).glob("*.json"))
            self.assertNotIn('"python"', files)
            self.assertIn('"loops"', files)

    def test_shards_match(self):
        done = subprocess.run([NODE, "--input-type=module", "-e",
                               "import('./web/engine.js').then(() => console.log('ok'))"],
                              cwd=RUNNER.parent.parent, capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), "ok")
        # The same words go to the same files in Python and in the browser.
        words = ["python", "بايثون", "c++", "ال", "😀"]
        script = ("const e=new TextEncoder();const s=(w,f)=>{let n=0x811c9dc5;for(const b of e.encode(w))"
                  "n=Math.imul(n^b,0x01000193)>>>0;return n%f};"
                  f"console.log(JSON.stringify({json.dumps(words)}.map(w=>s(w,256))))")
        done = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(done.stdout), [shard(word, 256) for word in words])


if __name__ == "__main__":
    unittest.main()
