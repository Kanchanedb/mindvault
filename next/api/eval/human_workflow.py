"""Exercise the owner pilot with invented examples only, never the owner's pilot file."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import database, evaluation_ranking, human_evaluation as pilot, services
from eval.common import report, temporary_library
from eval.vision_retrieval import CASES, IDS, fixture_embed, seed


def evaluate():
    with (temporary_library(), TemporaryDirectory() as folder,
          patch.object(pilot, "PILOT_DIR", Path(folder) / "pilot"),
          patch.object(services, "embed", fixture_embed),
          patch.object(evaluation_ranking, "local_embed", fixture_embed)):
        seed(fixture_embed)
        view = pilot.progress()
        for _, query, _ in CASES:
            assert view["status"] == "writing" and "original_ids" not in view
            view = pilot.write_query(pilot.Search(revision=view["revision"], query=query))
        for _, query, label in CASES:
            assert view == pilot.progress() and view["query"] == query and "results" not in view
            selected = [str(IDS[label])] if label else []
            if label == "agenda":
                selected.append(str(IDS["book"]))
            view = pilot.label_query(pilot.Targets(revision=view["revision"], target_ids=selected))
        assert view["status"] == "locked"
        done = pilot.compare(pilot.Revision(revision=view["revision"]))
        assert done == pilot.progress() and done["status"] == "complete"
        payload = json.dumps(done)
        assert all(query not in payload for _, query, _ in CASES)
        assert all(str(key) not in payload for key in IDS.values())
        with database.connect() as db:
            count = db.execute("SELECT count(*) AS n FROM screenshots").fetchone()["n"]
        return {"sealed": done["written"], "labeled": done["labeled"], "unidentified": done["unidentified"],
                "originals": count, "scores": done["results"]}


if __name__ == "__main__":
    metrics = {"hit_at_1": 9, "hit_at_5": 9, "mrr_at_5": 0.75}
    path = {"before": metrics, "after": metrics, "improved": 0, "tied": 12, "regressed": 0}
    overlap = {"both": 9, "library_only": 0, "ask_only": 0, "neither": 3}
    expected = {"sealed": 12, "labeled": 12, "unidentified": 3, "originals": 8,
                "scores": {"library": path, "ask": path, "overlap": {"before": overlap, "after": overlap}}}
    raise SystemExit(report("synthetic pilot workflow", expected, evaluate()))
