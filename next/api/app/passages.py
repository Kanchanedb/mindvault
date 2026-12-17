"""Bounded, verbatim OCR passages for an already-retrieved screenshot."""

import re
from bisect import bisect_left
from collections import Counter, deque
from math import log


PASSAGE_CHARS = 600
SEARCH_FRAMING_WORDS = {
    "a", "about", "all", "an", "and", "any", "are", "can", "could", "did",
    "do", "does", "find", "for", "from", "have", "i", "in", "is", "it", "list",
    "me", "my", "of", "on", "please", "show", "tell", "that", "the", "these",
    "this", "to", "was", "were", "what", "when", "where", "which", "who", "why",
    "with", "would", "you", "your", "saved", "save", "screenshot", "screenshots",
    "library", "memory", "remember", "remembered", "kept", "keep",
}
_PASSAGE_STOP = SEARCH_FRAMING_WORDS | {"anything", "has", "how", "related", "some", "there"}
_BOUNDARY = re.compile(r"\n+|(?<=[.!?])(?<!\d\.)\s+|\Z")


def normalize_search_query(query: str) -> str:
    """Remove library-question framing while retaining the subject terms."""
    terms = re.findall(r"[\w'-]+", query.casefold())
    subject_terms = [term for term in terms if term not in SEARCH_FRAMING_WORDS]
    return " ".join(subject_terms) or query.strip()


def passage_terms(text: str) -> set[str]:
    """Content words for lexical passage ranking, with simple plural matching."""
    terms = set()
    for word in re.findall(r"[^\W_]+", text.casefold()):
        if word in _PASSAGE_STOP:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        terms.add(word)
    return terms


def _units(text: str) -> list[tuple[int, int]]:
    """Offsets allow neighboring OCR lines to retain their original whitespace."""
    spans = []
    start = 0
    for boundary in _BOUNDARY.finditer(text):
        end = boundary.start()
        while start < end:
            if text[start].isspace():
                start += 1
                continue
            cut = min(end, start + PASSAGE_CHARS)
            if cut < end:
                space = text.rfind(" ", start, cut + 1)
                if space > start:
                    cut = space
            spans.append((start, cut))
            start = cut
        start = boundary.end()
    return spans


def select_passages(text: str, question: str, limit: int = 3) -> list[str]:
    """Rank OCR units by question terms and include adjacent lines in each quote.

    With no lexical overlap, supply representative windows to the answer model:
    the screenshot may have been retrieved by semantic similarity alone.
    """
    if limit <= 0 or not text.strip():
        return []
    if len(text.strip()) <= limit * PASSAGE_CHARS:
        # Keep complete sources together: the date, heading or last item in an
        # unnumbered list may never repeat the subject from the question.
        return [text.strip()]

    spans = _units(text)
    terms = passage_terms(question)
    matches = [terms & passage_terms(text[start:end]) for start, end in spans]
    frequency = Counter(term for hit in matches for term in hit)
    weights = {term: 1 + log(len(spans) / count) for term, count in frequency.items()}
    anchors = sorted(
        (i for i, hit in enumerate(matches) if hit),
        key=lambda i: (-sum(weights[term] for term in sorted(matches[i])), i),
    )
    representative_windows = not anchors
    if representative_windows:
        # Sample across long screenshots when the question uses different wording.
        slots = min(limit, len(spans))
        starts = [start for start, _ in spans]
        last_start = max(0, spans[-1][1] - PASSAGE_CHARS)
        anchors = [bisect_left(starts, i * last_start // max(1, slots - 1)) for i in range(slots)]

    pending = deque(anchors)
    used = set()
    passages = []
    while pending:
        anchor = pending.popleft()
        if representative_windows:
            while anchor in used:
                anchor += 1
            if anchor >= len(spans):
                break
        if anchor in used:
            continue
        first = anchor
        start, end = spans[anchor]
        # OCR often puts the name or date immediately before the sentence
        # with the search term, sometimes across two wrapped lines.
        while not representative_windows and first > 0 and first - 1 not in used:
            prev_start = spans[first - 1][0]
            if (anchor - first >= 2 or spans[anchor][0] - prev_start > PASSAGE_CHARS // 3
                    or end - prev_start > PASSAGE_CHARS):
                break
            first -= 1
            start = prev_start
        following = anchor + 1
        while (following < len(spans) and following not in used
               and spans[following][1] - start <= PASSAGE_CHARS):
            end = spans[following][1]
            following += 1
        passages.append(text[start:end].strip())
        used.update(range(first, following))
        if len(passages) == limit:
            break
        # After all ranked matches, spend any unused budget on adjoining text.
        # Unnumbered lists and instructions often name the subject only once.
        if not representative_windows and following < len(spans):
            pending.append(following)
    return passages
