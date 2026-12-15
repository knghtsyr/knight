import re
import unittest

from knight.server import FILES, WEB


class WebFilesTest(unittest.TestCase):
    def test_everything_the_pages_ask_for_is_served(self):
        # Paths are relative, so the same page works under a folder, as on GitHub Pages.
        for name in ("index.html", "style.css", "app.js", "engine.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            for path in re.findall(r"""["'(](?:\./)?([\w][\w/.-]*\.(?:js|css|svg|woff2))\b""", text):
                self.assertIn("/" + path, FILES, f"{name} asks for {path}")

    def test_no_path_starts_from_the_top_of_the_site(self):
        for name in ("index.html", "style.css", "app.js", "engine.js", "rider.js", "tactics.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"""(?:src|href|from|url|fetch)[=( ]*["']?/[\w?]""", name)


if __name__ == "__main__":
    unittest.main()
