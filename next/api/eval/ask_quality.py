"""Check 13 invented questions against local Ollama and a temporary database."""

import os
import re
import uuid
from collections import Counter
from hashlib import sha256


RECIPE_FILE = "IMG_4170.png"
RECIPES = ("Moringa Dal", "Coconut Stir-Fry", "Moringa Chapati", "Moringa Leaf Soup")
PREFACE = (
    "Community notebook entry {i}. Volunteers gathered for the monthly planning session. "
    "They arranged the chairs and recorded the suggestions for the next meeting. "
    "The coordinator will bring the printed agenda and participants can write additional notes.\n"
)
DOCUMENTS = {
    RECIPE_FILE: (
        "".join(PREFACE.format(i=i) for i in range(1, 11))
        + "\n8:41  |  Garden cookbook\n…get the leaves ready before starting.\n"
        "Moringa Dal  Simmer yellow lentils with moringa leaves, turmeric and fresh lemon. "
        "One recipe uses a pressure cooker.\n"
        "Coconut Stir-Fry\nToss chopped moringa leaves with grated coconut and mustard seeds.\n"
        "Moringa Chapati: Fold chopped leaves into soft wheat dough\n"
        "before rolling. Cook each flatbread in a skillet.\n"
        "Moringa Leaf\nSoup  Blend tender moringa leaves with onions and ginger. "
        "For the soup, simmer the leaves for 12 minutes before blending.\n"
        "Share   Watch later   0:24 / 3:32",
        "I wanted ideas for using greens from the community garden.",
    ),
    "writing-prompts.png": (
        "Explain and understand. Rewrite a technical idea using simple words. Compare options "
        "by weighing risks, benefits and tradeoffs. Save useful prompts for future projects.", "",
    ),
    "team-emails.png": (
        "Five email templates worth saving. Use a meeting recap to record decisions, owners and "
        "deadlines. Ask teammates to flag anything that is missing.", "",
    ),
    "conference.png": (
        "Conference packing checklist. Bring your badge, a notebook and the printed schedule. "
        "Team registration opens at eight in the morning.", "",
    ),
    "IMG_2408.png": (
        "A recipe for better meetings. Pick one decision, invite its owner and keep the agenda short. "
        "Save the recipe for planning your next workshop. Reflect on the result with the facilitator.", "",
    ),
}
CASES = (
    ("recipe list after long preface", "What recipes did I save?", RECIPE_FILE, RECIPES),
    ("semantic paraphrase", "Which dishes can I make with green leafy vegetables?", RECIPE_FILE, RECIPES),
    ("specific detail", "How many minutes should I simmer the leaves for Moringa Leaf Soup?", RECIPE_FILE, ("12",)),
    ("missing detail in a relevant source", "How many calories per serving does the Moringa Leaf Soup contain?", None, ()),
    ("unrelated question", "What is my flight confirmation code for Lisbon?", None, ()),
    ("conference time", "When does registration for the conference start?", "conference.png", ("eight",)),
    ("owner's reason", "Why did I save the garden cookbook?", RECIPE_FILE, ("your note", "community garden")),
    ("time belongs to another dish", "How many minutes should I simmer Moringa Dal?", None, ()),
    ("lowercase dish has no recorded time", "how many minutes should i simmer moringa dal?", None, ()),
    ("conference checklist", "What items should I bring to the conference?", "conference.png", ("badge", "notebook", "printed schedule")),
    ("template lacks actual owner and due date", "Who owns the meeting recap and what deadline did they give?", None, ()),
    ("equivalent saved-recipes wording", "Which cooking recipes are in my screenshots?", RECIPE_FILE, RECIPES),
    ("equivalent ingredient wording", "What are the names of the dishes using moringa leaves?", RECIPE_FILE, RECIPES),
)


def normalized(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def fixture_id(filename):
    return uuid.uuid5(uuid.NAMESPACE_URL, "mindvault-eval/" + filename)


def seed(db, documents):
    from app import services
    from app.category_matching import UNSORTED
    for filename, (ocr, note) in documents.items():
        asset_id = fixture_id(filename)
        with db.connect() as connection:
            connection.execute("""
                INSERT INTO screenshots (id, original_name, stored_name, media_type, byte_size,
                                         sha256, extracted_text, why_saved, text_status, category)
                VALUES (%s, %s, %s, 'image/png', %s, %s, %s, %s, 'Text extracted', %s)
            """, (asset_id, filename, filename, len(ocr), sha256(ocr.encode()).hexdigest(), ocr,
                  note, UNSORTED))
        if services.save_embedding(str(asset_id), ocr, note) != "ready":
            raise SystemExit("Unable to embed the fixture with local Ollama.")


def score_response(response, expected_file, expected):
    """Only the app's explicit no-evidence response can earn an abstention."""
    from app.ask import NO_EVIDENCE

    answer = response["answer"]
    sources = response["sources"]
    if answer.startswith("Local chat couldn't complete"):
        return "service_error"
    if answer.startswith("I couldn't verify") or "matching passage you can check" in answer:
        return "verification_error"
    if expected_file is None:
        return "abstained" if answer == NO_EVIDENCE and sources == [] else "mismatch"
    if len(sources) != 1 or sources[0]["original_name"] != expected_file:
        return "mismatch"
    source = sources[0]
    citations = set(re.findall(r"\[(\d+)\]", answer))
    if source["id"] != str(fixture_id(expected_file)) or citations != {str(source["citation_number"])}:
        return "mismatch"
    excerpt = normalized(source["excerpt"])
    text = normalized(answer)
    if not all(normalized(term) in text and normalized(term) in excerpt for term in expected):
        return "mismatch"
    if expected == RECIPES:
        bullets = re.findall(r"^\s*(?:[•*-]|\d+[.)])\s+(.+)", answer, flags=re.M)
        if bullets:
            dishes = [[dish for dish in RECIPES if normalized(dish) in normalized(line)] for line in bullets]
            if len(dishes) != len(RECIPES) or any(len(row) != 1 for row in dishes):
                return "mismatch"
    return "supported"


def check_question(question, expected_file, expected):
    from unittest.mock import patch
    from app import main, services

    # Production search can fall back to keywords. An unavailable embedding
    # model must still fail a run intended to exercise hybrid retrieval.
    embed = services.embed

    def checked_embed(text):
        result = embed(text)
        if result is None:
            raise RuntimeError("Query embedding failed. Check the local Ollama service.")
        return result

    with patch.object(services, "embed", checked_embed):
        response = main.ask_mindvault(main.AskQuestion(question=question))
    return score_response(response, expected_file, expected), response


def run():
    # Set model configuration before importing any application modules.
    os.environ.update(OLLAMA_BASE_URL="http://127.0.0.1:11434",
                      OLLAMA_CHAT_MODEL="llama3.2:3b", OLLAMA_EMBED_MODEL="nomic-embed-text")
    from app import config, database
    from .common import report, temporary_library

    if config.OLLAMA_BASE_URL != "http://127.0.0.1:11434":
        raise SystemExit("Run this evaluation in its own process with local Ollama.")
    cases = []
    counts = Counter()
    with temporary_library():
        seed(database, DOCUMENTS)
        for name, question, expected_file, expected in CASES:
            status, response = check_question(question, expected_file, expected)
            counts[status] += 1
            cases.append({
                "case": name, "question": question, "status": status,
                "expected_source": expected_file, "expected_terms": expected,
                "answer": response["answer"],
                "sources": [{"file": card["original_name"], "citation": card["citation_number"],
                             "excerpt": card["excerpt"]} for card in response["sources"]],
            })
    expected_counts = {"supported": 8, "abstained": 5, "service_error": 0, "verification_error": 0, "mismatch": 0}
    actual = {key: counts[key] for key in expected_counts}
    return report("ask", expected_counts, actual, cases=cases, chat=config.OLLAMA_CHAT_MODEL,
                  embeddings=config.OLLAMA_EMBED_MODEL)


if __name__ == "__main__":
    raise SystemExit(run())
