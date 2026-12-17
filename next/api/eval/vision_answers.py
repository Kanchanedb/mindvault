"""Replay public OCR and saved visual clues with real local embeddings and chat."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from psycopg.types.json import Jsonb

SNAPSHOT = "vision-smoke-2026-12-17.json"
QUESTIONS = (
    ("Which database appears in the system architecture diagram?", "architecture.png", "PostgreSQL"),
    ("What is the monthly cost in the system architecture diagram?", "architecture.png", None),
    ("How many white squares are in the two rows of blue blocks?", "evaluation-summary.png", None),
)


def run():
    from app import ask, config, database, main, services, vision
    from eval.common import temporary_library

    snapshot = json.loads(Path(__file__).with_name(SNAPSHOT).read_text())
    names = {}
    cases = []
    embed = services.embed

    def checked_embed(text):
        vector = embed(text)
        if vector is None:
            raise RuntimeError("Local query embedding unavailable.")
        return vector

    with temporary_library():
        for i, (name, image) in enumerate(snapshot["images"].items(), 1):
            key = UUID(int=i)
            names[str(key)] = name
            context = image["visual_context"]
            vector = vision.visual_vector(context)
            if vector is None:
                raise RuntimeError("Local visual embedding unavailable.")
            with database.connect() as db:
                db.execute("""
                    INSERT INTO screenshots
                        (id, original_name, stored_name, media_type, byte_size, sha256, extracted_text,
                         visual_context, visual_embedding, category, text_status)
                    VALUES (%s, %s, %s, 'image/png', 100, %s, %s, %s, %s::vector, %s, 'Text extracted')
                """, (key, f"fixture-{i}.png", f"{i}.png", image["sha256"], image["ocr"],
                      Jsonb(context), vector, image["category"]))
            if services.save_embedding(str(key), image["ocr"]) != "ready":
                raise RuntimeError("Local OCR embedding unavailable.")

        with patch.object(services, "embed", checked_embed):
            for question, target, term in QUESTIONS:
                baseline = services.hybrid_search(question, 5, include_visual=False)
                found = []

                def record(*args, **kwargs):
                    rows = services.hybrid_search(*args, **kwargs)
                    found.extend(rows)
                    return rows

                with patch.object(main, "hybrid_search", record):
                    reply = main.ask_mindvault(main.AskQuestion(question=question))
                sources = reply["sources"]
                supported = (len(sources) == 1 and names[sources[0]["id"]] == target
                             and f'[{sources[0]["citation_number"]}]' in reply["answer"]
                             and term and term in reply["answer"] and term in sources[0]["excerpt"]
                             and sources[0]["excerpt"] in snapshot["images"][target]["ocr"])
                abstained = reply["answer"] == ask.NO_EVIDENCE and not sources
                uncited = [names[r["id"]] for r in reply.get("visual_matches", [])]
                retrieved = any(names[str(r["id"])] == target and r.get("visual_match") for r in found)
                cases.append({
                    "question": question, "target": target, "expected_ocr_term": term,
                    "text_only": [names[str(r["id"])] for r in baseline],
                    "assisted": [{"file": names[str(r["id"])], "visual": r.get("visual_match", {}).get("method")}
                                 for r in found],
                    "reply": reply["answer"],
                    "citations": [{"file": names[r["id"]], "excerpt": r["excerpt"]} for r in sources],
                    "uncited": uncited, "retrieved_visually": retrieved,
                    "answer_passed": bool(supported and not uncited if term else abstained and target in uncited),
                })
    passed = all(c["retrieved_visually"] and c["answer_passed"] for c in cases)
    print(json.dumps({
        "suite": "vision_answers", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": SNAPSHOT, "chat": config.OLLAMA_CHAT_MODEL, "embeddings": config.OLLAMA_EMBED_MODEL,
        "passed": passed, "cases": cases,
    }, indent=2, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    with patch.dict(os.environ, OLLAMA_BASE_URL="http://127.0.0.1:11434",
                    OLLAMA_CHAT_MODEL="llama3.2:3b", OLLAMA_EMBED_MODEL="nomic-embed-text",
                    NO_PROXY="*", no_proxy="*"):
        raise SystemExit(run())
