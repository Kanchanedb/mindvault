"""Build cited answers from identifiable statements in the owner's saved material."""

import json
import re
from dataclasses import dataclass

import requests

from .config import OLLAMA_BASE_URL, OLLAMA_CHAT_MODEL
from .fact_verifier import verify_fact_choices
from .grounding import (
    ANSWER_CHECK_FORMAT,
    ANSWER_CHECK_INSTRUCTIONS,
    GROUNDING_FORMAT,
    GROUNDING_INSTRUCTIONS,
    checked_choice_ids,
    selected_answers,
    statements,
)
from .passages import passage_terms, select_passages


NO_EVIDENCE = "I couldn't find a passage in your saved material that answers this question."
NOTE_QUESTION = re.compile(
    r"\bwhy\s+(?:did|have|would)\s+i\s+(?:save|keep|bookmark)|\b(?:my )?reason for (?:saving|keeping)\b",
    re.I,
)


def asks_for_list(question: str) -> bool:
    """A list needs each supported item. A specific fact also needs its subject checked."""
    if re.search(r"\b(?:how many|how much|how long|when|time|date|cost|price|minutes|hours)\b", question, re.I):
        return False
    if re.search(r"\b(?:list|names of)\b", question, re.I):
        return True
    noun_phrase = re.match(r"\s*(?:what|which)\s+(.+)", question, re.I)
    if not noun_phrase:
        return False
    for word in re.findall(r"[\w-]+", noun_phrase[1].casefold())[:3]:
        if word in {"is", "was", "has", "does", "do", "are", "were", "did", "can", "should"}:
            break
        if len(word) >= 4 and word.endswith("s"):
            return True
    return False


@dataclass(frozen=True)
class Evidence:
    source: int
    kind: str
    text: str
    context: str


def collect_evidence(question, matches):
    choices = {}
    blocks = []
    asking_why_saved = NOTE_QUESTION.search(question)
    for number, item in enumerate(matches, 1):
        ocr = item.get("extracted_text", "")
        # Rank to choose the windows; present them in the original reading order.
        passages = sorted(select_passages(ocr, question), key=ocr.find)
        title = item.get("title") or item["original_name"]
        kind = item.get("goal_kind") or "goal or project"
        groups = [] if asking_why_saved else [("Screenshot text", p) for p in passages]
        groups.append(("Your note", item.get("why_saved") or ""))
        if not asking_why_saved:
            groups.append((f"Linked {kind}", item.get("goal_name") or ""))

        parts = []
        seen = set()
        for label, passage in groups:
            if not passage.strip():
                continue
            lines = statements(passage)
            for i, line in enumerate(lines):
                if (label, line) in seen:
                    continue
                seen.add((label, line))
                context = " ".join(lines[max(0, i - 1):i + 2])
                if label != "Screenshot text":
                    # A note can refer to its screenshot indirectly ("try this at home").
                    context = passages[0][:350] if passages else title
                choices[len(choices) + 1] = Evidence(number, label, line, context)
            prefix = "" if label == "Screenshot text" else label + ": "
            parts.append(prefix + passage.replace("\n", " "))
        if parts:
            if asking_why_saved:
                # Identify the source separately so subject text cannot become a personal reason.
                parts.insert(0, "Screenshot: " + title)
            blocks.append("\n".join(parts))
    return choices, blocks


def local_chat(instructions, prompt, schema=None):
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={"model": OLLAMA_CHAT_MODEL, "stream": False, **({"format": schema} if schema else {}),
              "messages": [{"role": "system", "content": instructions},
                           {"role": "user", "content": prompt}],
              "options": {"temperature": 0, "seed": 42, "num_ctx": 8192}},
        timeout=60,
    )
    response.raise_for_status()
    content = response.json()["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("Expected a text response from local chat")
    return content


def matching_choices(question, choices):
    # Used only for a clearly marked retrieval-only fallback.
    # A keyword match alone never becomes a verified answer.
    terms = passage_terms(question)
    scores = []
    for ref, candidate in choices.items():
        overlap = len(terms & passage_terms(candidate.text))
        if overlap and overlap * 2 >= len(terms):
            scores.append((ref, overlap))
    scores.sort(key=lambda pair: -pair[1])
    return [ref for ref, _ in scores]


def answer_from_library(question: str, matches: list[dict]) -> dict:
    choices, blocks = collect_evidence(question, matches)
    if not choices:
        return {"answer": NO_EVIDENCE, "sources": []}
    if NOTE_QUESTION.search(question):
        subject = passage_terms(NOTE_QUESTION.sub("", question)) - {"reason", "saving", "keeping", "bookmark"}
        targets = [n for n, item in enumerate(matches, 1) if subject and subject <= passage_terms(" ".join(
            item.get(key) or "" for key in ("title", "original_name", "extracted_text", "why_saved")
        ))]
        if len(targets) == 1:
            notes = [(ref, entry.text) for ref, entry in choices.items() if entry.source == targets[0]]
            if notes:
                return render_answer(notes, choices, matches)
            return {"answer": "That screenshot has no saved note explaining why you kept it.", "sources": []}

    try:
        prompt = "\n\n".join(blocks) + "\n\nQuestion: " + question
        selection = local_chat(GROUNDING_INSTRUCTIONS, prompt, GROUNDING_FORMAT)
        inventory = asks_for_list(question)
        proposed = selected_answers(selection, {ref: entry.text for ref, entry in choices.items()},
                                    check_all_matches=not inventory)
        if proposed:
            if inventory:
                return render_answer(proposed, choices, matches)
            review = []
            for i, (ref, answer) in enumerate(proposed, 1):
                entry = choices[ref]
                item = matches[entry.source - 1]
                review.append({"id": i, "answer": answer, "quote": entry.text, "kind": entry.kind,
                               "source_title": item.get("title") or item["original_name"], "context": entry.context})
            allowed = verify_fact_choices(question, review, local_chat, (entry.text for entry in choices.values()))
            if allowed is None:
                check = local_chat(ANSWER_CHECK_INSTRUCTIONS, json.dumps({"candidates": review, "question": question}, ensure_ascii=False), ANSWER_CHECK_FORMAT)
                allowed = checked_choice_ids(check, set(range(1, len(proposed) + 1)))
            if allowed:
                return render_answer([proposed[i - 1] for i in allowed], choices, matches)
        return {"answer": NO_EVIDENCE, "sources": []}
    except requests.RequestException:
        reason = "Local chat couldn't complete the answer."
    except (KeyError, ValueError, TypeError):
        reason = "I couldn't verify an answer against the saved text."

    nearby = matching_choices(question, choices)
    if nearby:
        ref = nearby[0]
        return render_answer([(ref, choices[ref].text)], choices, matches,
                             intro=reason + " Here is a matching passage you can check.")
    return {"answer": reason + " Try again or search your library for a specific phrase.", "sources": []}


def render_answer(claims, choices, matches, intro=""):
    cards = {}
    excerpts = {}
    lines = []
    for ref, answer in claims:
        entry = choices[ref]
        number = entry.source
        item = matches[number - 1]
        prefix = "" if entry.kind == "Screenshot text" else f"{entry.kind}: "
        line = f"{prefix}{answer} [{number}]"
        if line not in lines:
            lines.append(line)
        if number not in cards:
            cards[number] = {
                "id": str(item["id"]), "citation_number": number,
                "title": item.get("title") or item["original_name"], "original_name": item["original_name"],
                "why_saved": item.get("why_saved", ""), "goal_name": item.get("goal_name"),
                "goal_kind": item.get("goal_kind"),
            }
            excerpts[number] = []
        if prefix + entry.text not in excerpts[number]:
            excerpts[number].append(prefix + entry.text)
    for number, card in cards.items():
        card["excerpt"] = " … ".join(excerpts[number])
    answer = lines[0] if len(lines) == 1 else "\n".join(f"• {line}" for line in lines)
    return {"answer": f"{intro}\n\n{answer}" if intro else answer, "sources": list(cards.values())}
