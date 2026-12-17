"""Recognize requests for an overview of the whole saved collection."""

import re


_COLLECTION = (
    r"(?:(?:(?:all (?:of )?)?(?:my|the|our) |all )?(?:whole |entire )?"
    r"(?:library|collection|(?:saved )?(?:screenshots|items|materials?|captures)(?: (?:i've|i have|i) saved)?)"
    r"|(?:what|everything|the things) (?:i have|i've|i) (?:saved|collected))"
)
_SCOPE = rf"(?:across|in|throughout|among|from|of) {_COLLECTION}"
_THEMES = (
    r"(?:(?:main|most common|common|recurring|repeated|shared|overall|key|top|major|dominant|central) )*"
    r"(?:themes|patterns|topics|threads|subjects)(?: and (?:themes|patterns|topics))?"
)
_LEAD = r"(?:(?:what|which)(?: are)? |(?:identify|summari[sz]e|list|describe|find|show me|highlight|give me a summary of) )?"
_THEME_REQUESTS = (
    # “What themes appear across my library?” or “What patterns do you see?”
    rf"{_LEAD}(?:(?:the|some|any) )?{_THEMES}(?: (?:appear|emerge|recur|come up|keep (?:appearing|coming up|showing up)|show up|stand out|"
    rf"are present|do you (?:see|notice|find)|can you (?:see|identify|find)|are there))?(?: {_SCOPE})?",
    # “What topics do I keep saving?”
    rf"(?:what|which) {_THEMES} (?:do i (?:keep|usually|often) sav(?:e|ing)|have i saved most(?: often)?)",
    rf"what (?:do|does) {_COLLECTION} (?:have in common|tend to cover)",
    rf"(?:what|which) {_THEMES} (?:do|does) {_COLLECTION} (?:share|have in common)",
    rf"what (?:keeps coming up|comes up (?:repeatedly|most often)) {_SCOPE}",
    rf"what(?: is|'s) (?:the )?(?:main |overall |recurring |common )?(?:theme|thread|pattern) {_SCOPE}",
    rf"(?:summari[sz]e|give me (?:an overview|a summary) of) {_COLLECTION}",
    rf"what (?:is|are) {_COLLECTION} (?:mainly|mostly|generally) about",
)


def is_library_theme_question(question: str) -> bool:
    """Only match unqualified overviews. Extra subject or source qualifiers stay with Ask."""
    text = " ".join(question.casefold().replace("’", "'").split()).strip(" .?!")
    text = re.sub(r"^(?:please[, ]+)?(?:(?:can|could|would) you (?:please )?)?", "", text)
    text = re.sub(rf"^{_SCOPE}[,:] +", "", text)
    text = re.sub(r",? please$", "", text)
    return any(re.fullmatch(pattern, text) for pattern in _THEME_REQUESTS)
