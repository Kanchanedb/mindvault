"""Build the demo's synthetic topic graph with the production grouping code."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "next" / "api"))
from app.topics import build_topic_graph


def capture(key, title, text, *, indexed=True, note=""):
    return dict(id=key, title=title, extracted_text=text, original_name=f"{key}.png",
                indexed=indexed, why_saved=note, category="Unsorted", goal_id=None)


def graph():
    # Same fictional inputs as the repeated slide test in next/api/tests/test_topics.py.
    methods = ("A field notebook records the time and location of every observation. "
               "Use the same instrument settings across the entire survey.")
    rows = [
        capture("methods", "Survey methods", methods, note="Field survey"),
        capture("repeat", "", methods + " Presenter B"),
        capture("example", "Sampling error", "Compare repeat observations to estimate sampling error."),
        capture("solo", "", "An image with no semantic index yet.", indexed=False),
    ]
    edges = [
        dict(source="methods", target="repeat", similarity=.895),
        dict(source="methods", target="example", similarity=.724),
        dict(source="repeat", target="example", similarity=.664),
    ]
    return build_topic_graph(rows, edges, {})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the saved graph without writing")
    args = parser.parse_args()
    path = HERE / "graph.json"
    data = graph()
    if args.check:
        if data != json.loads(path.read_text(encoding="utf-8")):
            sys.exit("Map output changed. Review the grouping and run python demo/fixture.py to update.")
        print("The demo graph matches build_topic_graph.")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
