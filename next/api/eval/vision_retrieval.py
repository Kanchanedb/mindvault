"""Paired retrieval on invented OCR, notes and stored descriptions in a temporary library.

Run python -m eval.vision_retrieval with MINDVAULT_EVAL_DATABASE_URL set per
docs/evaluation-results.md. Add --live to also embed synthetic text on loopback.
"""

import argparse
import json
import re
from datetime import datetime, timezone
from functools import cache
from unittest.mock import patch
from uuid import UUID

import requests
from psycopg.types.json import Jsonb

from app import ask, database, main, services, vision, visual_retrieval
from app.visual_retrieval import MIN_VISUAL_SIMILARITY
from eval.common import temporary_library


MODEL = "nomic-embed-text"
SERVER = "http://127.0.0.1:11434"
QUOTE = "Retries stop after thirty seconds."
# Only the numeric IDs go into filenames. Labels are used for scoring and reporting.
# The last title is deliberately wrong and competes with a real OCR match.
DOCUMENTS = {
    # ID: (OCR, saved note, description, topics, visible titles)
    "diagram": (QUOTE, "", "A diagram with three interconnected services and blue arrows.",
                ["distributed systems", "architecture"], ["Topology"]),
    "weather": ("", "", "An orange bar chart shows rainfall by month.", ["weather", "data"], []),
    "coast": ("", "", "A red lighthouse on a cliff overlooks the ocean.", ["navigation", "seascape"], []),
    "release": ("Release code KX47 enables the preview.", "", "", [], []),
    "agenda": ("Equinox workshop opens at noon.", "", "", [], []),
    "note": ("Bring gloves.", "Try rooftop gardening next spring.", "", [], []),
    "train": ("Morning train leaves at six.", "", "A blue train at a platform.", ["railway"], []),
    "book": ("", "", "A stack of books on a table.", ["reading"], ["Equinox workshop"]),
}
IDS = {key: UUID(int=i) for i, key in enumerate(DOCUMENTS, 1)}
LABELS = {str(value): key for key, value in IDS.items()}
CASES = (
    ("literal", "diagram with three interconnected services", "diagram"),
    ("literal", "orange rainfall bar chart", "weather"),
    ("literal", "red lighthouse on a cliff", "coast"),
    ("paraphrase", "microservices talking to each other", "diagram"),
    ("paraphrase", "monthly precipitation histogram", "weather"),
    ("paraphrase", "coastal beacon above rocks", "coast"),
    ("text", "release code KX47", "release"),
    ("text", "Equinox workshop", "agenda"),
    ("text", "rooftop gardening", "note"),
    ("absent", "passport expiry date", None),
    ("absent", "orange sunset portrait", None),
    ("absent", "aircraft wiring diagram", None),
)


def fixture_embed(text):
    """Orthogonal concept directions exercise plumbing, including three explicit synonym pairs."""
    if not text.strip():
        return None
    terms = set(re.findall(r"\w+", text.lower()))
    concepts = ("interconnected microservices", "rainfall precipitation", "lighthouse beacon",
                "kx47", "equinox", "gardening", "retries", "train", "books", "passport", "sunset", "aircraft")
    vector = [0.0] * services.EMBEDDING_DIMENSIONS
    for i, words in enumerate(concepts):
        if terms.intersection(words.split()):
            vector[i] = 1.0
            return vector
    raise ValueError(f"Missing synthetic embedding for {text!r}")


def local_request(path, data):
    with requests.Session() as client:
        client.trust_env = False
        response = client.request("POST" if data else "GET", SERVER + path, json=data,
                                  timeout=30, allow_redirects=False)
        response.raise_for_status()
        return response.json()


def model_digest():
    info = local_request("/api/show", {"model": MODEL})
    if info.get("remote_host") or info.get("remote_model"):
        raise SystemExit("The live evaluation requires local embeddings.")
    return next(m["digest"] for m in local_request("/api/tags", None)["models"]
                if m["name"] in {MODEL, MODEL + ":latest"})


@cache
def local_embed(text):
    if not text.strip():
        return None
    vector = local_request("/api/embed", {"model": MODEL, "input": text})["embeddings"][0]
    if len(vector) != services.EMBEDDING_DIMENSIONS:
        raise ValueError("Unexpected embedding size")
    return vector


def seed(embed):
    for key, (text, note, description, topics, titles) in DOCUMENTS.items():
        context = dict(description=description, topics=topics, titles=titles, model=vision.MODEL)
        vector = embed(description + "\n" + ", ".join(topics)) if description else None
        idx = IDS[key].int
        with database.connect() as db:
            db.execute("""
                INSERT INTO screenshots
                  (id, original_name, stored_name, media_type, byte_size, sha256, extracted_text,
                   why_saved, visual_context, visual_embedding, imported_at, text_status)
                VALUES (%s, %s, %s, 'image/png', 100, %s, %s, %s, %s, %s::vector,
                        to_timestamp(%s), %s)
            """, (IDS[key], f"item-{idx}.png", f"{idx}.png", f"{idx:064x}", text, note,
                  Jsonb(context) if description else None, vector, idx,
                  "Text extracted" if text else "No text detected"))
        services.save_embedding(str(IDS[key]), text, note)


def hits(query, **options):
    results = services.hybrid_search(query, limit=5, **options)
    return [{"id": LABELS[str(row["id"])], "match_type": row["match_type"],
             **({"visual": row["visual_match"]["method"]} if row.get("visual_match") else {})}
            for row in results]


def rank(case, arm):
    return next((i for i, hit in enumerate(case[arm], 1) if hit["id"] == case["target"]), None)


def visual_scores(query, target):
    """Report the nearest description and the target even below the production cutoff."""
    with database.connect() as db:
        rows = db.execute("""
            SELECT id, 1 - (visual_embedding <=> %s::vector) AS similarity
            FROM screenshots WHERE visual_embedding IS NOT NULL ORDER BY similarity DESC
        """, (local_embed(services.normalize_search_query(query)),)).fetchall()
    return {LABELS[str(row["id"])]: round(row["similarity"], 4)
            for i, row in enumerate(rows) if i == 0 or LABELS[str(row["id"])] == target}


def metrics(cases, arm):
    absent = [case for case in cases if case["target"] is None]
    positive = [case for case in cases if case["target"]]
    return {
        "by_group": {
            group: dict(n=len(rows), hit_at_1=sum(rank(row, arm) == 1 for row in rows),
                        hit_at_5=sum(rank(row, arm) is not None for row in rows))
            for group in ("literal", "paraphrase", "text", "all")
            if (rows := [c for c in positive if c["group"] == group or group == "all"])
        },
        "wrong_first": sum(bool(c[arm]) and rank(c, arm) != 1 for c in positive),
        "off_target_at_5": sum(hit["id"] != c["target"] for c in positive for hit in c[arm]),
        "absent_queries_with_results": sum(bool(c[arm]) for c in absent),
        "absent_queries": len(absent),
        "unwanted_hits": sum(len(c[arm]) for c in absent),
    }


def check_cutoff():
    # The diagram is unit vector 0. Use a fresh, perpendicular axis to set cosine.
    probes = []
    for delta in (-0.001, 0.001):
        score = round(MIN_VISUAL_SIMILARITY + delta, 4)
        vector = [0.0] * services.EMBEDDING_DIMENSIONS
        vector[0], vector[-1] = score, (1 - score**2)**0.5
        with patch.object(services, "embed", return_value=vector):
            probes.append({"cosine": score, "hits": hits("mesh")})
    return probes


def check_ask():
    # Simulate the model proposing a quote. The application must verify and attribute it.
    with patch.object(ask, "local_chat", side_effect=[
        json.dumps({"items": [QUOTE]}), '{"supported_ids":[1]}',
    ]) as chat:
        result = main.ask_mindvault(main.AskQuestion(question="What is in the diagram with three interconnected services?"))
        sources = result["sources"]
        quoted = (len(sources) == 1 and str(sources[0]["id"]) == str(IDS["diagram"])
                  and sources[0]["excerpt"] == QUOTE
                  and result["answer"] == f"{QUOTE} [{sources[0]['citation_number']}]")
        prompts = [call.args[1] for call in chat.call_args_list]
    with patch.object(ask, "local_chat", return_value='{"items":["by month"]}') as chat:
        missing = main.ask_mindvault(main.AskQuestion(question="What is in the orange rainfall bar chart?"))
        prompts.extend(call.args[1] for call in chat.call_args_list)
    with patch.object(ask, "local_chat", side_effect=AssertionError("Browse must bypass chat")):
        browse = main.ask_mindvault(main.AskQuestion(
            question="Show me the architecture diagram with three interconnected services"))
    search = browse.get("library_search", {})
    items = main.list_asset_page(q=search["query"], sort_by="relevance")["items"] if search else []
    leads = [LABELS[str(item["id"])] for item in missing.get("visual_matches", [])]
    return {
        "cited_ocr": quoted, "answer": result["answer"], "visual_only_answer": missing["answer"],
        "visual_only_leads": leads,
        "browse": search,
        "browse_found": (not browse["sources"] and search.get("count") == len(items) == 1
                         and str(items[0]["id"]) == str(IDS["diagram"])),
        "abstained": missing["answer"] == ask.NO_EVIDENCE and not missing["sources"] and "weather" in leads,
        "visual_details_excluded": all(token not in prompt for prompt in prompts
                                       for token in ("blue arrows", "Topology", "distributed systems", "by month")),
    }


def evaluate(mode):
    embed = local_embed if mode == MODEL else fixture_embed
    with (temporary_library(), patch.object(services, "embed", embed),
          patch.object(visual_retrieval, "OLLAMA_EMBED_MODEL", MODEL)):
        seed(embed)
        cutoff = check_cutoff() if mode == "fixture" else None
        with patch.object(services, "embed", (lambda text: None) if mode == "offline" else embed):
            cases = [dict(group=group, query=query, target=target,
                          baseline=hits(query, include_visual=False), assisted=hits(query))
                     for group, query, target in CASES]
            if mode == MODEL:
                for case in cases:
                    case["nearest_and_target_visual_cosines"] = visual_scores(case["query"], case["target"])
            qa = check_ask()
            main.remove_visual_context(IDS["diagram"])
            removal = {"visual_query": hits(CASES[0][1]), "ocr_query": hits(QUOTE)}
    regressions = [case["query"] for case in cases if rank(case, "baseline")
                   and (rank(case, "assisted") or 6) > rank(case, "baseline")]
    assisted = metrics(cases, "assisted")
    checks = {
        "unique_hits": all(len({hit["id"] for hit in c[arm]}) == len(c[arm]) <= 5
                           for c in cases for arm in ("baseline", "assisted")),
        "baseline_excludes_visual": not any("visual" in hit for c in cases for hit in c["baseline"]),
        "citation": qa["cited_ocr"], "abstention": qa["abstained"], "prompt": qa["visual_details_excluded"],
        "browse": qa["browse_found"],
        "removal": (not any(hit["id"] == "diagram" for hit in removal["visual_query"])
                    and any(hit["id"] == "diagram" for hit in removal["ocr_query"])),
    }
    if mode != MODEL:
        checks.update(
            expected_hits=all(rank(c, "assisted") == (None if mode == "offline" and c["group"] == "paraphrase" else 1)
                              for c in cases if c["target"]),
            expected_baseline=all(rank(c, "baseline") == (1 if c["group"] == "text" else None) for c in cases),
            no_unwanted_hits=assisted["unwanted_hits"] == 0, no_regressions=not regressions,
        )
    if cutoff:
        checks["cutoff"] = not cutoff[0]["hits"] and [h["id"] for h in cutoff[1]["hits"]] == ["diagram"]
    return dict(mode=mode, passed=all(checks.values()), checks=checks,
                baseline=metrics(cases, "baseline"), assisted=assisted, regressions=regressions,
                ask=qa, removal=removal, cutoff=cutoff, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Also run local nomic-embed-text on synthetic strings")
    args = parser.parse_args()
    digest = model_digest() if args.live else None
    modes = ["fixture", "offline"] + ([MODEL] if args.live else [])
    runs = [evaluate(mode) for mode in modes]
    passed = all(run["passed"] for run in runs)
    print(json.dumps({
        "suite": "vision_retrieval", "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": passed, "documents": len(DOCUMENTS),
        "visual_cutoff": MIN_VISUAL_SIMILARITY, "live_model_digest": digest,
        "scope": "Synthetic descriptions, OCR and notes. Stubbed chat. No images, OCR engine or vision model.",
        "modes": "Fixture vectors encode synonyms explicitly. Offline disables query embeddings. Live uses local text embeddings.",
        "metrics": "One target per positive query. Wrong-first excludes empty lists. Off-target counts all other positive-query hits. Unwanted counts all absent-query hits. Regressions are target rank drops.",
        "runs": runs,
    }, indent=2))
    raise SystemExit(0 if passed else 1)
