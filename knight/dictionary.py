"""The small hand-made dictionary behind the "stopwords" and "dictionary" analyzers.

Spelling, ال and plurals with ات are handled before the dictionary is asked, so one
form of each word is enough. Irregular plurals (جدول، جداول) need to be listed.
"""

# Words of a question that don't say what it is about. They are only dropped from
# questions. English words that are also code (for, if, in, is, this, not) stay.
STOPWORDS = """
    كيف كيفية شو ايش شنو ماذا ما ماهو ماهي لماذا ليش ليه وين اين متى هل مين اي
    هو هي هم هذا هذه هاد هاي هدا ذلك تلك الذي التي يلي اللي
    في من على عن الى مع ب ل ال بال لل عال و او ثم قد كان يكون لا لم لن
    بدي بدنا بدك اريد ابغى عايز حابب لازم ممكن فيني فيي اقدر بقدر يمكن
    بعمل اعمل نعمل عمل تعمل يعني يعمل بستعمل بستخدم طريقة الطريقة
    انا انت نحن لي لك عندي مشان عشان علشان منشان لحتى حتى لما بس كمان هيك هلق
    بين عند بدون قبل بعد كل شي شيء حدا
    قديش اديش قدي شقد قداش شلون ايمتى امتى منين لوين وينو ليش ليه شو
    عم رح راح بدو بدها فيه فيها هيدا هيدي هدول هودي هيك شوي
    خبرني قلي احكيلي فهمني عطيني بتعرف بتعرفي يا
    بيصير يصير بتصير بيطلع بتطلع
    how what why when where which who to a an the of my i me it its do does did can could
    should would want need be are was am with from by on at please
""".split()

# What the index stores -> everything that means the same.
MEANINGS = {
    # Languages and tools
    "python": ["بايثون", "بايتون", "البايثن"],
    "javascript": ["جافاسكربت", "جافاسكريبت", "جافا سكربت", "جافا سكريبت", "java script", "js"],
    "java": ["جافا"],
    "typescript": ["تايبسكريبت", "تايب سكريبت"],
    "c++": ["سي++", "سي بلس", "cpp"],
    "c#": ["سي شارب"],
    "html": ["اتشتيامال"],
    "css": ["سياساس"],
    "react": ["رياكت", "ريأكت"],
    "git": ["جيت", "غيت"],
    "linux": ["لينكس", "لينوكس"],
    "windows": ["ويندوز"],
    "json": ["جيسون", "جايسون"],
    # The building blocks of code
    "loop": ["لوب", "حلقة", "حلقات", "looping"],
    "array": ["مصفوفة", "اراي", "أريه"],
    "list": ["ليست", "قائمة", "قوائم", "لستة"],
    "function": ["دالة", "دوال", "فنكشن", "فانكشن"],
    "variable": ["متغير", "فاريبل"],
    "class": ["كلاس", "صنف", "أصناف", "classes"],
    "object": ["كائن", "اوبجكت", "أوبجكت"],
    "string": ["سترينج", "سلسلة نصية", "سلاسل نصية"],
    "number": ["رقم", "أرقام", "عدد", "أعداد", "نمبر"],
    "condition": ["شرط", "شروط", "كونديشن"],
    "comment": ["تعليق", "كومنت"],
    "inheritance": ["وراثة", "توريث"],
    "recursion": ["عودية", "تكرار ذاتي", "ريكرجن", "recursive"],
    "module": ["موديول", "وحدة برمجية"],
    "library": ["مكتبة", "لايبراري", "libraries"],
    "code": ["كود", "أكواد", "شيفرة", "شفرة"],
    "algorithm": ["خوارزمية", "الغوريثم"],
    "error": ["خطأ", "أخطاء", "غلط", "ايرور", "إيرور", "exception", "استثناء", "إكسبشن"],
    "event": ["حدث", "أحداث", "ايفنت"],
    # Files and data
    "file": ["ملف", "فايل"],
    "folder": ["مجلد", "فولدر", "directory", "directories"],
    "database": ["داتابيز", "داتابيس", "قاعدة بيانات", "قواعد بيانات", "data base", "db"],
    "table": ["جدول", "جداول", "تيبل"],
    "server": ["سيرفر", "خادم", "خوادم"],
    "browser": ["متصفح", "براوزر"],
    "website": ["موقع", "مواقع", "ويبسايت"],
    "project": ["مشروع", "مشاريع", "بروجكت"],
    "user": ["مستخدم", "يوزر"],
    # What people do
    "delete": ["حذف", "احذف", "يحذف", "مسح", "امسح", "remove"],
    "sort": ["فرز", "ترتيب", "sorting"],
    "merge": ["دمج", "مرج", "بالمرج", "merging"],
    "binary": ["ثنائي", "اثناني"],
    "install": ["تثبيت", "ثبت", "تنصيب", "installation"],
    "print": ["طباعة", "اطبع", "برينت"],
    # The dialect: words said one way and written another. The dialect says ت, د and
    # ض where the books write ث, ذ and ظ, but only in some words (تمر is not ثمر),
    # so those words are listed one by one.
    "ثلج": ["تلج", "ثلوج", "تلوج"],
    "ثلاثة": ["تلاتة", "تلاته", "تلات"],
    "اثنين": ["تنين", "اتنين"],
    "ثمانية": ["تمانية", "تماني"],
    "كثير": ["كتير"],
    "اكثر": ["اكتر"],
    "ثاني": ["تاني"],
    "ذهب": ["دهب"],
    "ذيل": ["ديل"],
    "ثوم": ["توم"],
    "ثعلب": ["تعلب"],
    "ظهر": ["ضهر"],
    "ماء": ["مياه"],
    "عالم": ["الدنيا", "دنيا"],
    "صباح": ["الصبح", "صبح"],
    "بيت": ["بيوت", "منزل", "منازل"],
    "طبيب": ["دكتور", "اطباء", "دكاترة"],
    "دواء": ["ادوية"],
    "تكون": ["تشكل", "يتشكل", "تتشكل", "يتكون", "تتكون", "تكوين", "تشكيل"],
    # Not here, though the dialect uses them: words with another meaning in the
    # books, like شتى (various) for شتي (rain), عربية (Arabic) for a car, ولد (was
    # born) for a boy, or حدث, which is already an event above.
}
