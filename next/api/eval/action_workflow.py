"""Measure reviews, source reuse and deletion with four fictional actions."""

from uuid import uuid4

from app import actions, database
from app.analytics import library_analytics
from app.briefing import daily_briefing
from .common import report, temporary_library


def seed():
    first, second = uuid4(), uuid4()
    with database.connect() as db:
        for key, title, text in (
            (first, "Herb cuttings", "Root basil cuttings in clean water before planting."),
            (second, "Growing basil", "Measure the roots of basil cuttings after seven days."),
        ):
            db.execute("""
                INSERT INTO screenshots(id, title, original_name, stored_name, sha256, byte_size, media_type, extracted_text)
                VALUES (%s,%s,%s,%s,%s,100,'image/png',%s)
            """, (key, title, title + ".png", str(key), str(key), text))
    return first, second


def run():
    with temporary_library():
        first, second = seed()
        today = actions.today()
        experiment = actions.create_action(actions.CreateAction(
            kind="experiment", title="Measure basil growth", origin="answer",
            source_ids=[second, first], citations=[2, 4], review_on=today,
            question="How do I start?", answer="Measure after seven days [2]. Use water [4].",
        ))["id"]
        actions.change_action(experiment, actions.ChangeState(version=1, action="done"))
        pending, = daily_briefing()["reviews"]
        actual = {
            "review_due_after_completion": pending["id"] == experiment and pending["status"] == "pending_review",
            "reviewed_before_outcome": library_analytics()["impact"]["totals"]["reviewed"],
        }
        actions.change_action(experiment, actions.ChangeState(version=2, action="outcome", outcome="worked"))
        for kind in ("decision", "draft", "task"):
            other = actions.create_action(actions.CreateAction(kind=kind, title="Try again", source_ids=[first]))
            actions.change_action(other["id"], actions.ChangeState(version=1, action="outcome", outcome="partial"))

        analytics = library_analytics()
        totals = analytics["impact"]["totals"]
        actual.update({key: totals[key] for key in ("done", "reviewed", "sources_used", "worked", "partial")})
        actual["quick_applied"] = analytics["summary"]["applied"]
        actual["remaining_due"] = len(daily_briefing()["reviews"])

        with database.connect() as db:
            db.execute("DELETE FROM screenshots WHERE id=%s", (second,))
        retained = next(item for item in actions.list_actions()["items"] if item["id"] == experiment)
        actual["after_deletion"] = {
            "answer_cleared": not retained["answer"] and not retained["question"],
            "outcome": retained["outcome"], "sources": len(retained["sources"]),
        }
    return report("actions", {
        "review_due_after_completion": True, "reviewed_before_outcome": 0,
        "done": 4, "reviewed": 4, "sources_used": 2, "worked": 1, "partial": 3,
        "quick_applied": 0, "remaining_due": 0,
        "after_deletion": {"answer_cleared": True, "outcome": "worked", "sources": 1},
    }, actual)


if __name__ == "__main__":
    raise SystemExit(run())
