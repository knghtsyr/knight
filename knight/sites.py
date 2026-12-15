"""The sites we crawl. To add a site, add one Site to SITES."""
from dataclasses import dataclass, field


@dataclass
class Site:
    name: str
    base: str
    quota: int          # pages to keep out of a 500-page crawl
    seeds: list         # paths to start from
    follow: str         # regex: which (decoded) paths may be followed
    content: str        # CSS selector of the main text
    skip: str = r"$^"   # regex: paths to ignore even if they match `follow`
    hub: str = r"$^"    # regex: link lists, followed but not saved
    remove: list = field(default_factory=list)  # CSS selectors of clutter
    tab_title: bool = False  # the browser-tab title is clearer than the h1


WIKI_TITLES = """
بايثون_(لغة_برمجة) جافا_(لغة_برمجة) جافا_سكريبت سي_(لغة_برمجة) سي++ سي_شارب_(لغة_برمجة)
بي_إتش_بي روبي_(لغة_برمجة) رست_(لغة_برمجة) تايب_سكريبت كوتلن لغة_برمجة برمجة
خوارزمية خوارزمية_ترتيب خوارزمية_بحث بحث_ثنائي ترتيب_سريع ترتيب_فقاعي ترتيب_بالدمج
بنية_بيانات قائمة_متصلة جدول_تجزئة مكدس شجرة_ثنائية مصفوفة_(برمجة) استدعاء_ذاتي
برمجة_كائنية_التوجه برمجة_وظيفية وراثة_(برمجة) متغير_(برمجة) نوع_بيانات مترجم_(حوسبة)
قاعدة_بيانات قاعدة_بيانات_علاقية إس_كيو_إل ماي_إس_كيو_إل نو_إس_كيو_إل
لغة_ترميز_النص_الفائق صفحات_الأنماط_الانسيابية جسون إكس_إم_إل واجهة_برمجة_التطبيقات
بروتوكول_نقل_النص_الفائق جيت_(برمجية) جيت_هب لينكس نظام_تشغيل إطار_عمل_برمجي
هندسة_البرمجيات تصحيح_الأخطاء اختبار_البرمجيات تعلم_الآلة ذكاء_اصطناعي تعلم_عميق
محرك_بحث زاحف_الشبكة تشفير دالة_تجزئة أمن_الحاسوب حقن_إس_كيو_إل
""".split()

SITES = [
    Site(
        name="harmash",
        base="https://harmash.com",
        quota=170,
        seeds=["/tutorials/" + topic for topic in (
            "python", "java", "javascript", "html", "css", "sql", "git",
            "cplusplus", "algorithms-and-data-structure", "linux", "react")],
        follow=r"^/tutorials/(python|java|javascript|html|css|sql|git|cplusplus|"
               r"algorithms-and-data-structure|linux|react)(/|$)",
        # Exercises and one-function-per-page maths references are near-duplicates.
        skip=r"/(ex|example|test|drawing)-|-ex-\d|/numbers/|/cmath",
        content="div.page-content",
        remove=["#shortcuts"],  # the lesson's own table of contents
        tab_title=True,  # "أنواع المتغيرات في بايثون" where the h1 omits the language
    ),
    Site(
        name="javascript.info",
        base="https://ar.javascript.info",
        quota=130,
        seeds=["/"],
        follow=r"^/[a-z0-9-]+$",
        skip=r"^/(about|ebook|terms|privacy|search|courses|tutorial)$",
        content="article.formatted",
    ),
    Site(
        name="wikipedia",
        base="https://ar.wikipedia.org",
        quota=80,
        seeds=["/wiki/" + title for title in WIKI_TITLES],
        # Wikipedia links lead everywhere, so only follow titles that look technical.
        follow=r"^/wiki/[^:]*(برمج|خوارزمي|بيانات|حوسبة|حاسوب|شفرة_مصدرية)[^:]*$",
        skip=r"توضيح",
        content="#mw-content-text .mw-parser-output",
        remove=[".mw-editsection", ".navbox", ".reflist", ".references", "sup.reference",
                ".metadata", ".hatnote", "#toc", ".toc", ".infobox", ".infobox_v2",
                ".sistersitebox", ".mw-authority-control", ".noprint"],
    ),
    Site(
        name="python-docs",
        base="https://docs.python.org",
        quota=120,
        seeds=["/3/tutorial/index.html", "/3/howto/index.html", "/3/faq/index.html",
               "/3/reference/index.html"]
              + [f"/3/library/{module}.html" for module in (
                  "functions stdtypes exceptions json re collections datetime math random csv "
                  "sqlite3 os pathlib sys itertools functools dataclasses typing asyncio threading "
                  "subprocess logging argparse unittest venv urllib.request http.server").split()]
              + ["/3/library/index.html"],
        follow=r"^/3/(tutorial|library|howto|faq|reference)/[^/]+\.html$",
        hub=r"/index\.html$",
        content="div.body",
        remove=[".headerlink", ".toctree-wrapper"],
    ),
]
