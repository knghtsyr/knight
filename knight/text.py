"""Text processing: turns text into the list of words that the index stores.

Pages and queries must go through the same processing, otherwise they never match.
"simple" is the basic start. Each later analyzer adds one step to the one before
it, so the effect of every step can be measured:

    simple      split into words, drop the tashkeel
    letters     one spelling for letters people mix up: الأخطاء = الاخطاء, السماء = السما
    affixes     remove letters glued to a word: بالبايثون = بايثون
    stopwords   ignore words of the question that say nothing: كيف، شو، how
    dictionary  words with one meaning become one word: لوب = حلقة = loop
"""
import re
from collections import Counter

from .dictionary import MEANINGS, STOPWORDS

# Tashkeel (vowel marks) and tatweel (the stretching line) don't change the word.
MARKS = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
# "c++" and "c#" would lose their meaning without the symbols.
WORD = re.compile(r"\bc\+\+|\bc#|\w+")

ANALYZERS = ["simple", "letters", "affixes", "stopwords", "dictionary"]
BEST = "dictionary"

LETTERS = str.maketrans("أإآٱىةؤئ٠١٢٣٤٥٦٧٨٩", "اااايهوي0123456789")
# Up to three things can be glued to the front: و/ف, then ب/ك/ل (or the dialect's
# ع/ه, which need the article), then ال. "لل" is ل + ال.
FRONT = re.compile("[وف]?(?:[بكلعه]?ال|لل|[بكل])?")
ENDINGS = ("ون", "ين", "ها", "هم", "s")
SHORTEST = 3  # never cut a word down to less than this


def simple(text):
    return WORD.findall(MARKS.sub("", text).lower())


def spell(word):
    """One spelling. Talking, people drop the hamza at the end: السما، زرقا، صحرا."""
    word = word.translate(LETTERS)
    return word[:-1] if word.endswith("اء") and len(word) >= 4 else word


def bare(word):
    """Without a plain ال, which is safe to remove from any word."""
    return word[2:] if word.startswith("ال") and len(word) >= 2 + SHORTEST else word


class Analyzer:
    def __init__(self, name=BEST, vocabulary=None):
        self.steps = ANALYZERS[1:ANALYZERS.index(name) + 1]
        self.vocabulary = vocabulary or {}  # word -> number of pages that use it
        self.forms = {}                     # results of form(), as words repeat a lot
        self.meanings, self.pairs = {}, {}
        if "dictionary" in self.steps:
            for meaning, variants in MEANINGS.items():
                for variant in [meaning, *variants]:
                    words = tuple(self.split(variant))
                    if len(words) == 1:
                        self.meanings[words[0]] = meaning
                    else:
                        self.pairs[words] = meaning
        self.pair_starts = {words[0] for words in self.pairs}
        self.ignored = {spell(word) for text in STOPWORDS for word in simple(text)}

    @classmethod
    def learn(cls, name, texts):
        """Counts in how many pages each word appears, for stem() to consult."""
        if "affixes" not in ANALYZERS[:ANALYZERS.index(name) + 1]:
            return cls(name)
        seen = Counter()
        for text in texts:
            seen.update({bare(spell(word)) for word in set(simple(text))})
        return cls(name, dict(seen))

    def form(self, word):
        """The one form that stands for all the spellings of a word."""
        if word not in self.forms:
            form = spell(word) if "letters" in self.steps else word
            self.forms[word] = self.stem(form) if "affixes" in self.steps else form
        return self.forms[word]

    def stem(self, word):
        """Cuts letters only when the pages use what is left at least as often as the
        whole word. So ببايثون becomes بايثون, but برمجة doesn't become رمجة."""
        stem, seen = bare(word), self.vocabulary.get
        longest = FRONT.match(stem).end()
        starts = [stem[cut:] for cut in range(1, longest + 1)
                  if len(stem) - cut >= SHORTEST and FRONT.fullmatch(stem[:cut])]
        common = max(starts, key=lambda rest: seen(rest, 0), default=stem)
        if seen(common, 0) >= max(1, seen(stem, 0)):
            stem = common
        for ending in ENDINGS:
            rest = stem.removesuffix(ending)
            if SHORTEST <= len(rest) < len(stem) and seen(rest, 0) >= max(1, seen(stem, 0)):
                stem = rest
                break
        # One feminine ending for singular and plural: مصفوفة، مصفوفات.
        if stem.endswith("ات") and len(stem) > SHORTEST:
            stem = stem[:-2] + "ه"
        if stem.endswith("ه") and len(stem) > SHORTEST:
            stem = stem[:-1]
        return stem

    def split(self, text):
        return [self.form(word) for word in simple(text)]

    def unite(self, words):
        """Yields (word of the index, how many words it was written with)."""
        place = 0
        while place < len(words):
            word = words[place]
            pair = word in self.pair_starts and self.pairs.get(tuple(words[place:place + 2]))
            if pair:
                yield pair, 2
                place += 2
            else:
                yield self.meanings.get(word, word), 1
                place += 1

    def words(self, text):
        """The words of a page."""
        words = self.split(text)
        return [word for word, _ in self.unite(words)] if self.pairs else words

    def query(self, text):
        """The words of a question, as [(word of the index, as it was typed)]."""
        typed = simple(text)
        if "stopwords" in self.steps:
            # A question made only of such words, like "ما هي", is searched as it is.
            typed = [word for word in typed if not self.is_ignored(word)] or typed
        # split() gives one word for each typed word, so the places match.
        words, place, found = self.split(" ".join(typed)), 0, []
        for word, count in self.unite(words):
            found.append((word, " ".join(typed[place:place + count])))
            place += count
        return found

    def is_ignored(self, word):
        word = spell(word)
        return word in self.ignored or (word[0] in "وف" and word[1:] in self.ignored)
