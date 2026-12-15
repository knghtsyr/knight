# Knight

A search engine built from scratch with pre-Google techniques: a crawler, an inverted index and BM25 ranking, behind a modern interface. It understands Arabic and English, including questions in Levantine Arabic.

**Try it:** [knghtsyr.github.io/knight](https://knghtsyr.github.io/knight/)

[اقرأ بالعربي](README.ar.md)

## What is Knight?

Knight shows how web search worked in the mid-nineties, before PageRank and before AI. Everything is written in Python without a search library, so every step can be read and changed:

- A polite crawler that follows links, respects robots.txt and reads sitemaps
- A text pipeline that normalizes Arabic letters, strips attached prefixes and knows a small hand-written dictionary
- An inverted index stored in a single SQLite file
- BM25 ranking, with a short explanation of why each page scored what it did
- A local web server and a search page
- An evaluation set with Hit@1, Hit@5 and MRR, to check every change against

A question like "كيف بعمل لوب بالبايثون" ("how do I make a loop in Python", in Levantine Arabic) finds the page "الحلقات في بايثون" ("Loops in Python").

> No language model, no embeddings, no external services. It runs entirely on your machine, and needs no internet connection once the pages are crawled.

> Every part is from the same era: crawler and robots.txt (1994), full-text inverted index (1994, like WebCrawler), BM25 (1994), a language filter (about 1997, like AltaVista). PageRank was tried and left out, because it did not help at this scale. Suggestions while typing came in 2004, so there are none.

## Platform Support

Knight was developed and tested on Windows 11 with PowerShell. It is plain Python with one dependency, so it should run on Linux and macOS as well, but that has not been tested. The commands below are for PowerShell; on other systems, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

**Crawling takes time on purpose:** the crawler makes at most one request per second to each site, and longer when a site's robots.txt asks for it. Wikipedia asks for 5 seconds.

## Features

- Search in Arabic, English or both mixed in one question
- Levantine dialect words and spellings mapped to standard Arabic
- Crawl any site from the command line, while the engine keeps running
- Discover new sites through the links found in crawled pages
- Snippets with the matching words highlighted
- A score breakdown for every result: how much each word added
- Last-modified dates read from the pages themselves
- Filter results by language
- A hidden way out to today's search at the bottom of the home page
- Runs as plain files on GitHub Pages too, searching in the browser

## Folder Structure

```
knight/
├── knight/
│   ├── crawler.py      # crawls the four measured sites
│   ├── spider.py       # crawls any site you give it
│   ├── fetch.py        # downloads pages, one request per second per site
│   ├── robots.py       # reads robots.txt
│   ├── extract.py      # title, text and date out of the HTML
│   ├── text.py         # Arabic normalization, prefixes, dialect
│   ├── dictionary.py   # hand-written synonyms: لوب = حلقة = loop
│   ├── index.py        # the inverted index
│   ├── store.py        # the SQLite database
│   ├── search.py       # BM25 ranking
│   ├── snippet.py      # the best passage to show under each title
│   ├── server.py       # the local web server and its JSON API
│   ├── publish.py      # builds the site of plain files for GitHub Pages
│   ├── evaluate.py     # measures accuracy on the question sets
│   ├── links.py        # PageRank experiment, not used by search
│   └── sites.py        # the four measured sites
├── web/                # the search page; engine.js searches without a server
├── eval/               # question sets with their right answers
├── topics/             # ready lists of addresses for general topics
├── tests/              # unit tests
├── docs/               # architecture diagram
└── data/               # crawled pages and the database (not in git)
```

## Getting Started

### Requirements

- Python 3.13
- About 200 MB of disk space for 1,500 pages
- An internet connection for crawling
- Node.js 20 or newer, only to test the search of the browser

### Setup

```powershell
# 1. Create a virtual environment and install the one dependency
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Crawl the four measured sites (about 4 minutes)
.venv\Scripts\python.exe -m knight.crawler --limit 500

# 3. Build the index
.venv\Scripts\python.exe -m knight.index

# 4. Start the engine, then open http://localhost:8420
.venv\Scripts\python.exe -m knight.server
```

### Adding Sites

```powershell
# Asks for the addresses, the number of pages and the number of workers
.venv\Scripts\python.exe -m knight.spider

# Or all at once: 100 pages of the Flask documentation
.venv\Scripts\python.exe -m knight.spider https://flask.palletsprojects.com/en/stable/ --pages 100 --workers 5

# General topics: whole sites, then about 250 Arabic Wikipedia articles (about 20 minutes)
.venv\Scripts\python.exe -m knight.spider --from topics/sites.txt --pages 40
.venv\Scripts\python.exe -m knight.spider --from topics/general.txt --pages 1

# Let it find 10 new sites through links
.venv\Scripts\python.exe -m knight.spider --roam 10

# List, remove or refresh sites
.venv\Scripts\python.exe -m knight.spider --list
.venv\Scripts\python.exe -m knight.spider --forget flask.palletsprojects.com
.venv\Scripts\python.exe -m knight.spider https://flask.palletsprojects.com/en/stable/ --fresh
```

New pages show up in search within seconds, without restarting the engine. The spider stays inside the folder of the address you give it, and `Ctrl+C` stops it; running it again continues where it left off.

### Useful Commands

```powershell
# Search from the terminal, with the score of every word
.venv\Scripts\python.exe -m knight.search "كيف بعمل لوب بالبايثون" --explain

# Measure accuracy
.venv\Scripts\python.exe -m knight.evaluate             # technical questions
.venv\Scripts\python.exe -m knight.evaluate --general   # general topics
.venv\Scripts\python.exe -m knight.evaluate --dialect   # Levantine questions
.venv\Scripts\python.exe -m knight.evaluate --compare   # every text pipeline
.venv\Scripts\python.exe -m knight.evaluate --links     # with and without PageRank

# What is in the database
.venv\Scripts\python.exe -m knight.store

# Run the tests
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

### Publishing on GitHub Pages

GitHub Pages serves plain files and can't run Python, so Knight builds a version that searches in the browser:

```powershell
# Build the site in site/ and save it as the gh-pages branch
.venv\Scripts\python.exe -m knight.publish --branch

# Send the branch to GitHub
git push origin gh-pages
```

Then, in the repository on GitHub: **Settings › Pages › Deploy from a branch**, choose `gh-pages` and `/ (root)`. Run both commands again after crawling new pages.

The page is the same. Without a server it loads `web/engine.js`, which runs the same steps as `text.py` and `search.py` over the index, cut into 320 small files: a question only downloads the files of its words, a few kilobytes. `tests/test_engine.py` checks that both give the same results; on all 1,731 questions of the evaluation sets and page titles, they match to the ninth decimal.

Only the index goes out, with the title, address and first lines of every page, as the engines of the nineties showed them. The text of the pages stays on your computer, so there are no highlighted passages online. To keep some words out of the published index, write them in `data/unlisted.txt`, one a line; that file is not in git.

## Configuration

Knight has no configuration files. The few settings live in the code:

- **Port** - `PORT` in `knight/server.py`, 8420 by default. The server only answers on this computer.
- **Measured sites** - `knight/sites.py`, the four sites the accuracy numbers are based on.
- **Dictionary** - `knight/dictionary.py`. After changing it, run `knight.index` again and measure.
- **Arabic preference** - `SAME_LANGUAGE` in `knight/search.py`. Arabic pages get 10% more for questions with Arabic words in them.

## How It Works

### Crawling Process

1. Read the site's robots.txt and its sitemap, if there is one.
2. Download a page, waiting at least a second between requests to the same site.
3. Take out the title, the headings, the text and the last-modified date, and leave out menus and lines repeated on most pages of the site.
4. Save the page in SQLite, and follow its links that stay inside the starting folder.

The crawler never visits addresses inside your own network, skips addresses with `?` in them and sites without https, and leaves out social networks, shops, pages in other languages and pages over 20,000 words.

### Indexing

1. Split the text into words, and remove Arabic diacritics.
2. Normalize the letters: أ إ آ become ا, ى becomes ي, ة becomes ه, and a final ء after ا is dropped, so "السما" matches "السماء".
3. Strip attached prefixes like و, بـ, لـ and الـ, but only when the shorter word is used at least as often in the pages. So "بالبايثون" becomes "بايثون", while "برمجة" stays "برمجة".
4. Map dialect words and synonyms to one form with the dictionary, and drop question words like "كيف" and "قديش".
5. Store every word with the pages it appears in and how often.

### Search

1. Run the question through the same steps as the pages.
2. Read only the postings of the question's words from the database.
3. Score every page with BM25: rare words count more than common ones, every repetition adds less than the one before, and long pages don't win just for being long.
4. Pick the passage with the most question words for the snippet.
5. Return ten results at a time.

### Response Format

`GET /api/search?q=python+loop&lang=&start=0`

```json
{
  "total": 398,
  "pages": 1674,
  "results": [
    {
      "title": "الحلقات في بايثون",
      "url": "https://harmash.com/tutorials/python/loops",
      "lang": "ar",
      "address": "harmash.com/tutorials/python/loops",
      "score": 8.5099,
      "minutes": 2,
      "updated": null,
      "fetched": "2026-12-14",
      "words": [["python", 4.46], ["loop", 4.05]],
      "snippet": [["… يتم التعامل معها بواسطة ", false], ["الحلقات", true]]
    }
  ],
  "ms": 117.6
}
```

`words` is how much each word added to the score, and `snippet` is the passage in pieces, where `true` marks a matching word.

### The Way Out

A small arrow peeks up from the bottom of the home page. Pressing it brings up a button, "انطلق" ("Go"). When you press that, a rider gallops in, strikes the button with its lance, and takes your question to Google with its AI answer. It goes from a search engine of 1995 to one of today. Nothing is sent by Knight itself; the browser just opens the address.

## Accuracy

Each question has its right pages written down in `eval/`. The engine was tuned on part of every set, and the rest was kept aside. Results over all 1,674 pages from 29 sites:

| Questions | Hit@1 | Hit@5 | MRR |
|---|---|---|---|
| Technical (20) | 80% | 85% | 0.82 |
| General topics (16) | 75% | 100% | 0.82 |
| Levantine, tuned on (8) | 88% | 100% | 0.94 |
| Levantine, kept aside (8) | 62% | 100% | 0.79 |

These are small sets, and one question is worth 5 to 13 points, so they show a direction rather than prove anything. The general questions were written after seeing the page titles, so they flatter the engine. PageRank lowered every number at every weight that was tried, because the pages link to each other too little. The details, with every experiment, are in the [Arabic README](README.ar.md).

## Architecture

```
  Setup, once                                     Search, every question
  ───────────                                     ──────────────────────

  Sites ──► Crawler ──► Text extraction          Question (web page)
                              │                         │
                              ▼                         ▼
                       Word processing ·········· Word processing
                       (same code)                      │
                              │                         ▼
                              ▼                  BM25 ranking ◄── Inverted index
                       Inverted index ─────────────────────────────────┘
                       (SQLite)                         │
                                                        ▼
                                                 Snippet and score breakdown
                                                        │
                                                        ▼
                                                 Results page
```

## Tech Stack

- **Python 3.13** - crawler, index, ranking and server, with the standard library only
- **Beautiful Soup** - reading HTML, the one dependency
- **SQLite** - pages and the inverted index in one file, through Python's `sqlite3`
- **http.server** - the local web server
- **unittest** - the tests
- **HTML, CSS and JavaScript** - the search page, with no framework and no build step
- **Canvas** - the knight animations
- **Amiri and Markazi Text** - the fonts, under the SIL Open Font License
- **Node.js** - only to test the search of the browser against Python

## Limitations

- It only finds pages that were crawled, and pages don't update by themselves.
- Sites that build their pages with JavaScript look empty to the crawler.
- While crawling, the index is rebuilt in memory with every batch of pages. Tested on 1,674 pages; tens of thousands would be slow.
- The dictionary is small and mostly programming terms and Levantine Arabic.
- No spelling correction, and no understanding of meaning: it searches for your words, or their synonyms in the dictionary. That is how search engines worked then, which is the point.

## Content and Fonts

- The crawled pages in `data/` belong to their sites, so they are not in git.
- The site on GitHub Pages has the index, and the title, address and first lines of every page, but not their text.
- The fonts are [Amiri](https://github.com/aliftype/amiri) for titles and [Markazi Text](https://github.com/BornaIz/markazitext) for text, both under the SIL Open Font License. Their licenses are in `web/fonts/`.

## Contributing

Contributions are welcome. Fork the repository, open a pull request, or share an idea. To change how Arabic is handled, measure with `knight.evaluate` before and after.

## License

MIT - free to fork, remix, and learn from. See [LICENSE](LICENSE).
