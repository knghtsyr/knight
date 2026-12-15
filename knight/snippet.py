"""Picks the part of a page that best shows why it matched the query."""
import re

TOKEN = re.compile(r"c\+\+|c#|[\w\u0610-\u061a\u064b-\u065f\u0670\u0640]+", re.I)
WINDOW = 34   # words
LEAD = 12     # how far back to look for the start of the sentence
STRETCH = 8   # how many words to add or drop to stop at the end of one
SHORT_LINES = 6  # lines of fewer words on average are a list of terms, not an explanation
SENTENCE_END = re.compile(r"\n|[.!?؟]+[\"'”»)\]]*\s")


def snippet(text, shares, analyze):
    """Returns [[text, is_match], ...]. `shares` maps each matched word to its
    share of the score, so the window with the most telling words wins.
    `analyze` turns text into the words of the index."""
    tokens = list(TOKEN.finditer(text))
    if not tokens:
        return []
    # Words that hardly count, like "in", would only be noise when highlighted.
    least = max(shares.values(), default=0) * 0.15
    shares = {word: share for word, share in shares.items() if share >= least}
    known, hits = {}, []  # hits: (token number, matched word)
    for number, token in enumerate(tokens):
        raw = token.group()
        if raw not in known:
            known[raw] = next((word for word in analyze(raw) if word in shares), None)
        if known[raw]:
            hits.append((number, known[raw]))

    # A token starts a sentence when one ended somewhere in the gap before it.
    starts = {0} | {number for number in range(1, len(tokens))
                    if SENTENCE_END.search(text, tokens[number - 1].end(), tokens[number].start())}

    lines = [0]  # how many lines of the page ended before each token
    for number in range(1, len(tokens)):
        lines.append(lines[-1] + ("\n" in text[tokens[number - 1].end():tokens[number].start()]))

    def begin(number):
        """The start of the sentence around a word, or a few words before it."""
        near = range(number, max(-1, number - LEAD - 1), -1)
        return next((place for place in near if place in starts), max(0, number - 4))

    first, best = 0, 0
    for i, (number, _) in enumerate(hits):
        start, words = begin(number), set()
        for later, word in hits[i:]:
            if later >= start + WINDOW:
                break
            words.add(word)
        value = sum(shares[word] for word in words)
        end = min(len(tokens), start + WINDOW) - 1
        if (end - start + 1) / (lines[end] - lines[start] + 1) < SHORT_LINES:
            value /= 2
        if value > best:
            first, best = start, value
    stop = min(len(tokens), first + WINDOW)  # the first token left out
    last_hit = max((number for number, _ in hits if first <= number < stop), default=first)
    ends = [place for place in (*starts, len(tokens)) if abs(place - stop) <= STRETCH and place > last_hit]
    stop = min(ends, key=lambda place: abs(place - stop), default=stop)
    while stop < len(tokens) and not re.search(r"\s", text[tokens[stop - 1].end():tokens[stop].start()]):
        stop += 1  # never cut inside something like 3.14 or os.path

    pieces, position = [["" if first in starts else "… ", False]], tokens[first].start()
    for number, _ in hits:
        if first <= number < stop:
            pieces.append([text[position:tokens[number].start()], False])
            pieces.append([tokens[number].group(), True])
            position = tokens[number].end()
    if stop in starts or stop == len(tokens):  # keep the full stop
        rest = text[position:tokens[stop].start() if stop < len(tokens) else len(text)]
        pieces.append([rest.split("\n")[0] if position == tokens[stop - 1].end() else rest.rstrip(), False])
    else:
        pieces.append([text[position:tokens[stop - 1].end()] + " …", False])
    return [[_one_line(piece), hit] for piece, hit in pieces if piece]


def _one_line(piece):
    """Separate lines of the page stay apart with a dot, unless punctuation does it."""
    piece = re.sub(r"(?<![.!?؟:;،,{(\[\n])[ ]*\n\s*(?=\S|$)", " · ", piece)
    return re.sub(r"\s+", " ", piece)
