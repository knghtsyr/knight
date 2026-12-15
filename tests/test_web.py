import re
import unittest

from knight.server import FILES, WEB


class WebFilesTest(unittest.TestCase):
    def test_everything_the_pages_ask_for_is_served(self):
        for name in ("index.html", "style.css", "app.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            for path in re.findall(r"""["'(](/[\w/.-]+\.(?:js|css|svg|woff2))""", text):
                self.assertIn(path, FILES, f"{name} asks for {path}")


if __name__ == "__main__":
    unittest.main()
