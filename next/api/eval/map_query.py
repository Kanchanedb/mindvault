"""Time only the production similarity query and row fetch, using invented vectors.

From next/api, set MINDVAULT_EVAL_DATABASE_URL as in docs/evaluation-results.md
and run python -m eval.map_query. Uses the isolated evaluation database.
"""

import json
from datetime import datetime, timezone
from random import Random
from statistics import median
from time import perf_counter
from uuid import UUID

from app import database
from app.topics import MIN_CONNECTION_SIMILARITY, library_similarities
from eval.common import temporary_library


def fixtures(size):
    # Ten items per group share a strong direction plus independent noise.
    # Each vector is synthetic. No image, Ollama call or user input is needed.
    rng = Random(42)
    for index in range(size):
        vector = [rng.uniform(-1, 1) for _ in range(768)]
        vector[index // 10] += 28
        yield (UUID(int=index + 1), f"item-{index}.png", f"{index:064x}", json.dumps(vector))


def measure(size):
    with temporary_library(), database.connect() as db:
        with db.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO screenshots
                  (id, original_name, stored_name, sha256, byte_size, media_type, embedding)
                VALUES (%s, %s, gen_random_uuid()::text, %s, 100, 'image/png', %s::vector)
            """, fixtures(size))
        db.execute("ANALYZE screenshots")
        samples = []
        for _ in range(6):
            started = perf_counter()
            rows = library_similarities(db)
            samples.append(round((perf_counter() - started) * 1000, 2))
            if len(rows) != size // 10 * 45:
                raise ValueError(f"Check the threshold and expected number of matches for {size} rows.")
        return {
            "indexed_items": size, "candidate_pairs": size * (size - 1) // 2, "returned_edges": len(rows),
            "first_ms": samples[0], "warm_ms": samples[1:], "median_warm_ms": median(samples[1:]),
        }


if __name__ == "__main__":
    print(json.dumps({
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "minimum_similarity": MIN_CONNECTION_SIMILARITY,
        "measurements": [measure(n) for n in (100, 1000)],
    }, indent=2))
