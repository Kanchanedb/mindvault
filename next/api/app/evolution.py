"""Read the public product journey for the signed-in timeline."""

import re

from .config import PROJECT_ROOT

RECORD = PROJECT_ROOT / "docs" / "product-journey.md"


def plain(text):
    # Keep the link text. The downloadable Markdown retains its source links.
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text).replace("**", "").strip()


def timeline(markdown):
    """Read numbered chapters, excluding the introduction and further reading."""
    _, _, body = markdown.partition("## Seven decisions\n")
    chapters = re.split(r"^## ", body, maxsplit=1, flags=re.M)[0]
    entries = []
    for block in re.split(r"^### ", chapters, flags=re.M)[1:]:
        heading, _, content = block.partition("\n")
        parts = heading.split(" · ", 2)
        if len(parts) != 3 or not parts[0].isdigit():
            continue
        number, track, title = parts
        trigger, _, _ = content.strip().partition("\n\n")
        fields = {key.lower(): plain(value) for key, value in
                  re.findall(r"^\*\*(Decision|Trade-off|Evidence)\*\* (.+)$", content, re.M)}
        if not trigger or trigger.startswith("**") or len(fields) != 3:
            continue
        entries.append({"id": number, "title": title, "track": track, "trigger": plain(trigger),
                        "date": "", "status": "Implemented", **fields})
    # Keep the existing response keys for clients using the undated public guide.
    return {"updated": "", "entries": entries, "pending": []}
