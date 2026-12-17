"""Replay six shortlists from authored labels and recorded local similarities."""

from datetime import datetime, timedelta, timezone

from app.recommendations import MIN_EXAMPLE_SIMILARITY, rank_suggestions
from .common import report


NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
# Each case has a positive and negative example, plus held-out candidates.
# The candidate labels are only consulted after ranking.
CASES = {
    "FDE leadership": {
        "useful": "FDE leadership in delivery. Ask customers to show their current workflow before proposing an integration.",
        "off_topic": "FDE leadership career advice. Prepare salary negotiation notes before accepting an offer.",
        "candidates": {
            "discovery": (True, "FDE leadership guide. During customer discovery, observe a user handling a real exception."),
            "delivery": (True, "FDE leadership checklist. Pilot the integration with customers and agree on a rollout plan."),
            "handoff": (True, "FDE leadership during handoff. Confirm the engineering team owns escalation after launch."),
            "workflow": (True, "Ask customers to walk through their workflow and identify the failure point before delivery."),
            "salary": (False, "FDE leadership salary negotiation guide. Compare competing offers by total compensation."),
            "recruiting": (False, "FDE leadership interviews. Ask the recruiter about the salary band and signing bonus."),
            "email": (False, "Five email templates for writing a short meeting recap and a vacation reply."),
        },
    },
    "Container gardening": {
        "useful": "Container gardening for vegetables. Check soil moisture and drainage before watering tomato plants.",
        "off_topic": "Container gardening photography. Arrange pots and garden lights for better photos.",
        "candidates": {
            "drainage": (True, "Container gardening advice. Drill drainage holes so standing water cannot rot roots."),
            "watering": (True, "Container gardening for vegetables. Water deeply when the first inch of soil feels dry."),
            "fertilizer": (True, "Container gardening calendar. Add slow-release fertilizer when you transplant a vegetable seedling."),
            "tomatoes": (True, "Roots of tomato plants need loose soil, even moisture and a pot with drainage holes."),
            "photography": (False, "Container gardening photography tutorial. Position the camera to capture garden lights."),
            "lights": (False, "Container gardening photo ideas. Arrange empty planters around a candle for soft lighting."),
            "storage": (False, "Storage container sizes for a transatlantic shipment of office supplies."),
        },
    },
    "AI agents": {
        "useful": "AI agents for engineering. Validate tool permissions and log every action during a test run.",
        "off_topic": "AI agents for marketing. Promote your newsletter and generate social media clips.",
        "candidates": {
            "testing": (True, "AI agents need regression tests covering invalid tool inputs and recovery from service errors."),
            "permissions": (True, "AI agents in production. Restrict network permissions and require approval for external actions."),
            "fallback": (True, "AI agents reliability guide. Check tool outputs for errors and retry only safe operations."),
            "audit": (True, "Test every tool before release. Log each action and validate the result using a separate check."),
            "marketing": (False, "AI agents for social media marketing. Grow your newsletter with automated clips."),
            "branding": (False, "AI agents for brand awareness. Schedule daily promotional posts on social media."),
            "estate": (False, "Real estate agents need a license before listing a house for sale."),
        },
    },
}


# Recorded from local nomic-embed-text. Each row contains similarity to
# the goal, the positive example and the negative example, in that order.
SCORES = {
    "FDE leadership": {
        "useful": (0.725921, 1.0, 0.694763),
        "off_topic": (0.687654, 0.694763, 1.0),
        "discovery": (0.703428, 0.752617, 0.643954),
        "delivery": (0.776733, 0.865022, 0.73919),
        "handoff": (0.741867, 0.67632, 0.637288),
        "workflow": (0.381505, 0.73753, 0.467786),
        "salary": (0.680492, 0.674839, 0.847871),
        "recruiting": (0.688856, 0.683922, 0.813811),
        "email": (0.353812, 0.485543, 0.484687),
    },
    "Container gardening": {
        "useful": (0.781821, 1.0, 0.730158),
        "off_topic": (0.778496, 0.730158, 1.0),
        "drainage": (0.787176, 0.815751, 0.739868),
        "watering": (0.788567, 0.890071, 0.733729),
        "fertilizer": (0.772957, 0.77634, 0.739549),
        "tomatoes": (0.556106, 0.794025, 0.583884),
        "photography": (0.751761, 0.705145, 0.927588),
        "lights": (0.739194, 0.676865, 0.877401),
        "storage": (0.530754, 0.495533, 0.530187),
    },
    "AI agents": {
        "useful": (0.744347, 1.0, 0.657634),
        "off_topic": (0.739361, 0.657634, 1.0),
        "testing": (0.679341, 0.74934, 0.585761),
        "permissions": (0.759876, 0.752698, 0.652816),
        "fallback": (0.715168, 0.756005, 0.624825),
        "audit": (0.438014, 0.730936, 0.501937),
        "marketing": (0.692667, 0.62179, 0.935975),
        "branding": (0.711305, 0.631307, 0.85074),
        "estate": (0.459133, 0.468515, 0.487893),
    },
}


def compare(goal_name, case, scores, *, linked):
    goal = {"id": "selected", "name": goal_name, "intent": ""}
    rows, neighbors = [], {}
    for key, (direct, positive, negative) in scores.items():
        example = key in ("useful", "off_topic")
        filed = {"useful": "selected", "off_topic": "another"}.get(key) if linked else None
        rows.append({
            "id": key, "title": key, "original_name": key + ".png",
            "extracted_text": case[key] if example else case["candidates"][key][1],
            "direct": direct, "indexed": True, "goal_id": filed,
            "goal_linked_at": NOW if filed else None, "imported_at": NOW,
            # Snooze unfiled examples for both runs so neither can earn credit
            # for its own rating. The held-out candidate pool stays identical.
            "rating": None, "snoozed_until": NOW + timedelta(days=7) if example and not filed else None,
            "first_shown_at": None, "last_shown_at": None,
        })
        neighbors[key] = {ref: score for ref, score in (("useful", positive), ("off_topic", negative))
                          if score >= MIN_EXAMPLE_SIMILARITY and key != ref}

    def result():
        items = rank_suggestions(goal, rows, neighbors, NOW)["items"]
        return [item["id"] for item in items]

    before = result()
    for row in rows:
        if row["id"] in ("useful", "off_topic"):
            row["rating"] = row["id"]
    return before, result()


def run():
    rows = []
    actual = {"before": 0, "after": 0, "slots": 0}
    for name, case in CASES.items():
        for linked in (True, False):
            before, after = compare(name, case, SCORES[name], linked=linked)
            row = {"goal": name, "examples_linked": linked}
            for phase, ids in (("before", before), ("after", after)):
                if len(set(ids)) != 3 or len(ids) != 3:
                    raise ValueError(f"Expected three distinct items for {name} ({phase}), got {ids}")
                relevant = sum(case["candidates"][key][0] for key in ids)
                row[phase] = {"ids": ids, "relevant": relevant}
                actual[phase] += relevant
            actual["slots"] += len(before)
            rows.append(row)
    return report("recommendations", {"before": 17, "after": 18, "slots": 18}, actual,
                  similarities="recorded nomic-embed-text", shortlists=rows)


if __name__ == "__main__":
    raise SystemExit(run())
