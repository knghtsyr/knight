"""Turns a raw HTML page into clean text, a title and a list of links."""
import re
from datetime import date
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString

CLUTTER = ["script", "style", "noscript", "svg", "nav", "footer", "form", "iframe", "button"]
BLOCKS = ["p", "div", "section", "article", "li", "ul", "ol", "dl", "dt", "dd", "pre", "br", "tr",
          "table", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"]
# For a site we have no settings for. An h1 inside the page header is still the title.
GENERIC_CLUTTER = ["header:not(:has(h1))", "aside", "[role=navigation]", "[role=complementary]",
                   "[role=contentinfo]", "[hidden]", ".headerlink", ".breadcrumb", ".breadcrumbs",
                   # Wikis: edit links, boxes of related pages, footnotes.
                   ".mw-editsection", ".navbox", ".reflist", "sup.reference", ".noprint", ".toc"]
ARABIC = re.compile(r"[ء-ي]")
LATIN = re.compile(r"[A-Za-z]")
ROBOTS = re.compile(r"^(robots|knightbot)$", re.I)
# Some Arabic pages type "C++" backwards so that it looks right in right-to-left text.
BACKWARDS = re.compile(r"(?<![\w+#])(\+\+|#)C\b")


def normalize_url(href, base):
    """One spelling per page: absolute, no #fragment, consistent %-encoding."""
    try:
        parts = urlsplit(urljoin(base, href.strip()))
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or parts.query:
        return None
    path = quote(unquote(parts.path or "/"), safe="/:()+,;=@!$&'*~")
    if len(path) > 1:
        path = path.rstrip("/")
    return f"https://{parts.netloc.lower()}{path}"


# Where pages say when they were last changed, best first; the date of writing comes after.
DATES = [re.compile(pattern, re.I) for pattern in (
    r'"dateModified"\s*:\s*"([^"]+)"',
    r'(?:article:modified_time|og:updated_time)["\'][^>]*content=["\']([^"\']+)',
    r'itemprop=["\']dateModified["\'][^>]*content=["\']([^"\']+)',
    r'Last updated on ([A-Z][a-z]{2,8}\.? \d{1,2}, \d{4})',
    r'"datePublished"\s*:\s*"([^"]+)"',
    r'article:published_time["\'][^>]*content=["\']([^"\']+)',
    r'itemprop=["\']datePublished["\'][^>]*content=["\']([^"\']+)',
    r'<time[^>]*datetime=["\']([^"\']+)',
)]
MONTHS = {name: number for number, names in enumerate((
    "jan يناير كانون الثاني", "feb فبراير شباط", "mar مارس آذار", "apr أبريل ابريل نيسان", "may مايو أيار",
    "jun يونيو حزيران", "jul يوليو تموز", "aug أغسطس آب", "sep سبتمبر أيلول", "oct أكتوبر اكتوبر تشرين الأول",
    "nov نوفمبر تشرين الثاني", "dec ديسمبر كانون الأول"), 1) for name in names.split()}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def page_date(html):
    """When the page says it was last changed (or else written), as "2025-03-04", or None."""
    for pattern in DATES:
        for found in pattern.finditer(html):
            when = _date(found[1])
            if when:
                return when
    return None


def _date(text):
    text = text.translate(DIGITS).strip()
    iso = re.match(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        year, month, day = map(int, iso.groups())
    else:  # "Dec 14, 2026" or "١٣:٥٧ ، ٤ أكتوبر ٢٠٢١"; the time of day is no date
        words = re.findall(r"\d+|[^\W\d]+", re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", " ", text.lower()))
        month = next((MONTHS[word[:3] if word.isascii() else word] for word in words
                      if (word[:3] if word.isascii() else word) in MONTHS), None)
        numbers = [int(word) for word in words if word.isdigit()]
        years = [n for n in numbers if n > 1000]
        days = [n for n in numbers if 1 <= n <= 31]
        if not (month and years and days):
            return None
        year, day = years[-1], days[0]
    try:
        when = date(year, month, day)
    except ValueError:
        return None
    # Some sites give a year of another calendar, or a date in the future: not to be trusted.
    return when.isoformat() if 1990 <= year and when <= date.today() else None


def extract(html, url, site):
    """Returns (page or None, links). page is None when there is no real content."""
    soup = BeautifulSoup(html, "html.parser")
    base_tag = soup.find("base", href=True)
    base = urljoin(url, base_tag["href"]) if base_tag else url
    # A page can ask robots not to keep it, or not to follow its links.
    wishes = " ".join(tag.get("content", "").lower() for tag in soup.find_all("meta", attrs={"name": ROBOTS}))
    wanted = [] if "nofollow" in wishes else soup.find_all("a", href=True)
    links = dict.fromkeys(normalize_url(a["href"], base) for a in wanted
                          if "nofollow" not in (a.get("rel") or []))
    links = [link for link in links if link]
    if "noindex" in wishes:
        return None, links

    canonical = soup.find("link", rel="canonical", href=True)
    canonical_url = normalize_url(canonical["href"], base) if canonical else None
    h1 = soup.find("h1")
    over_text = bool(h1 and h1.find_parent(["main", "article"]))  # so not the name of the site
    for junk in soup.select(", ".join(CLUTTER + (site.remove if site.content else GENERIC_CLUTTER))):
        junk.decompose()
    title = ""
    if h1 and not h1.decomposed:
        title = "" if site.tab_title else _tidy(h1.get_text())
        h1.decompose()  # stored on its own, so keep it out of the text
    tab = _tidy(soup.title.get_text()) if soup.title else ""
    if title and not site.content and not over_text:
        # "Installation - The Rust Book" in the tab, over an h1 that says "The Rust Book"
        # on every page: then the first part is the page's own title.
        own = re.fullmatch(r"(.+?)\s+[-–—|·:]\s+" + re.escape(title), tab)
        title = own[1] if own else title
    title = title or tab

    body = soup.select_one(site.content) if site.content else _main_part(soup)
    if body is None:
        return None, links
    headings = [_tidy(h.get_text()) for h in body.find_all(["h2", "h3"])]
    # Links inside the text are a writer's choice. Those in menus, which are gone by
    # now, stand on every page alike and say nothing about which page matters.
    inside = dict.fromkeys(normalize_url(a["href"], base) for a in body.find_all("a", href=True))
    # Line breaks go around blocks only, so highlighted code like
    # <span>list</span><span>.append</span> stays "list.append".
    # A line break typed in the HTML source is only a space, except in code.
    for string in body.find_all(string=re.compile(r"[\r\n]")):
        # Comments are a kind of string too, and must stay hidden.
        if type(string) is NavigableString and not string.find_parent("pre"):
            string.replace_with(re.sub(r"\s+", " ", string))
    for cell in body.find_all(["td", "th"]):
        cell.append(" ")
    for block in body.find_all(BLOCKS):
        block.insert_before("\n")
        block.insert_after("\n")
    text = _tidy_lines(body.get_text())
    for code in body.find_all(["pre", "code"]):
        code.decompose()
    page = {
        "url": canonical_url if _same_host(canonical_url, url) else url,
        "visited": url,  # links may use this address instead of the page's official one
        "site": site.name,
        "lang": _language(body.get_text()),
        "title": title,
        "headings": [h for h in headings if h],
        "text": text,
        "updated": page_date(html),
        "links": [link for link in inside if link and link != url],
    }
    return page, links


def _main_part(soup):
    """Where the text probably is, on a site we know nothing about."""
    # First the text of a wiki: its <main> also holds tabs and a list of languages.
    for found in (soup.select("#mw-content-text > .mw-parser-output"),
                  soup.select("main, [role=main]"), soup.select("article")):
        # Several articles are usually a list of posts, so the whole page is better.
        if len(found) == 1 and len(found[0].get_text()) > 200:
            return found[0]
    return soup.body or soup


def _same_host(a, b):
    return bool(a) and urlsplit(a).netloc == urlsplit(b).netloc


def _language(prose):
    """Judged on prose without code, because Arabic lessons are full of English code."""
    arabic, latin = len(ARABIC.findall(prose)), len(LATIN.findall(prose))
    return "ar" if arabic > latin else "en"


def _tidy(text):
    text = BACKWARDS.sub(r"C\1", text.replace("¶", ""))
    return re.sub(r"\s+", " ", text).strip()


def _tidy_lines(text):
    lines = (_tidy(line) for line in text.splitlines())
    return "\n".join(line for line in lines if line)
