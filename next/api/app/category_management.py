"""Manage category identities, filing, and the last reversible merge."""

import hashlib
import json
import uuid
from collections import Counter
from typing import Literal

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .category_matching import category_report, profile_vector


class CategoryAction(BaseModel):
    action: Literal["rename", "archive", "restore", "preview_merge", "merge"]
    expected_name: str
    new_name: str = Field(default="", max_length=80)
    target_id: uuid.UUID | None = None
    preview: str | None = None


def valid_name(name):
    name = name.strip()
    if not name or len(name) > 80 or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "Use a category name with 1 to 80 visible characters.")
    if name.casefold() in {"all", "__add_new__", "unsorted"}:
        raise HTTPException(422, "That name is reserved for the library.")
    return name


def check_alias(db, name, own_id=None):
    reserved = db.execute("""
        SELECT c.name FROM categories c, unnest(c.aliases) a
        WHERE lower(a)=lower(%s) AND c.id IS DISTINCT FROM %s::uuid AND c.merged_into IS NULL
    """, (name, own_id)).fetchone()
    if reserved:
        raise HTTPException(409, f"This former name belongs to {reserved['name']}. Choose another name.")


def overview(db):
    report = category_report(db)
    policies = {p["name"]: p["confidence_policy"] for p in report["profiles"]}
    pending = Counter(m["category"] for m in report["matches"])
    strong = Counter(m["category"] for m in report["matches"] if m["confidence"] == "strong")
    items = db.execute("""
        SELECT c.id::text, c.name, c.origin, c.description, c.keywords, c.aliases,
               c.archived_at IS NOT NULL AS archived,
               c.auto_assign_since IS NOT NULL AND c.archived_at IS NULL AS auto_assign,
               count(s.id) AS filed,
               (SELECT count(*) FROM category_feedback f
                WHERE f.category=c.name AND f.decision='rejected') AS dismissed,
               count(s.id) FILTER (WHERE s.review_status IN ('confirmed','category_confirmed')) AS confirmed
        FROM categories c LEFT JOIN screenshots s ON s.category=c.name
        WHERE c.merged_into IS NULL AND c.origin <> 'system'
        GROUP BY c.name ORDER BY c.archived_at IS NOT NULL, lower(c.name)
    """).fetchall()
    for item in items:
        item.update(pending=pending[item["name"]], strong=strong[item["name"]],
                    confidence_policy=policies.get(item["name"]))
    undo = None
    pending_undo = db.execute("SELECT id,source_id,target_id,after_hash FROM category_merge_undo").fetchone()
    if pending_undo:
        a = fetch_profile(db, pending_undo["source_id"])
        b = fetch_profile(db, pending_undo["target_id"])
        if fingerprint(merge_snapshot(db, a, b)) == pending_undo["after_hash"]:
            undo = {"id": pending_undo["id"], "source": a["name"], "target": b["name"]}
    return {"items": items, "undo": undo}


def lock_management(db):
    # Serialize the short preview / write boundary with edits on the other device.
    db.execute("LOCK TABLE categories, screenshots, category_feedback IN SHARE ROW EXCLUSIVE MODE")


def fetch_profile(db, category_id):
    row = db.execute("""
        SELECT id, name, aliases, description, keywords, archived_at, merged_into
        FROM categories WHERE id=%s AND origin <> 'system'
    """, (category_id,)).fetchone()
    if not row:
        raise HTTPException(404, "This category is unavailable. Refresh the list.")
    return row


def merge_snapshot(db, source, target):
    # No OCR, images, notes, visual context or embeddings in the undo record.
    names = [source["name"], target["name"]]
    result = db.execute("""
        SELECT
        (SELECT coalesce(jsonb_agg(jsonb_build_array(id, category, review_status) ORDER BY id), '[]')
         FROM screenshots WHERE category = ANY(%s)) AS assignments,
        (SELECT coalesce(jsonb_agg(to_jsonb(f) ORDER BY screenshot_id, category), '[]')
         FROM category_feedback f WHERE category = ANY(%s) OR previous_category = ANY(%s)) AS feedback,
        (SELECT jsonb_agg(jsonb_build_array(id, name, aliases, archived_at, merged_into,
            description, keywords, auto_assign_since) ORDER BY id)
         FROM categories WHERE name = ANY(%s)) AS profiles
    """, (names, names, names, names)).fetchone()
    return {**result, "source": names[0], "target": names[1], "aliases": target["aliases"]}


def fingerprint(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def preview_merge(snapshot):
    source, target = snapshot["source"], snapshot["target"]
    moving = [s for s in snapshot["assignments"] if s[1] == source]
    affected = {s[0] for s in snapshot["assignments"]}
    decisions = [f for f in snapshot["feedback"] if f["category"] in (source, target)]
    repeats = Counter(f["screenshot_id"] for f in decisions)
    conflicts = {sid for sid, n in repeats.items() if n > 1}
    conflicts.update(f["screenshot_id"] for f in decisions
                     if f["screenshot_id"] in affected and f["decision"] == "rejected")
    return {"source": source, "target": target, "moving": len(moving),
            "confirmed": sum(s[2] in {"confirmed", "category_confirmed"} for s in moving),
            "filed_after": len(affected), "conflicts": len(conflicts), "preview": fingerprint(snapshot)}


def merge(db, source, target, before):
    a, b = source["name"], target["name"]
    # An assignment under either label takes precedence over a conflicting
    # rejection. For other duplicate pairs, the destination's judgment wins.
    db.execute("""
        DELETE FROM category_feedback f USING screenshots s
        WHERE f.screenshot_id=s.id AND f.category IN (%s,%s)
          AND s.category IN (%s,%s) AND f.decision='rejected'
    """, (a, b, a, b))
    db.execute("""
        DELETE FROM category_feedback f USING category_feedback other
        WHERE f.category=%s AND other.category=%s AND f.screenshot_id=other.screenshot_id
    """, (a, b))
    db.execute("""
        UPDATE category_feedback SET
          category=CASE WHEN category=%s THEN %s ELSE category END,
          previous_category=CASE WHEN previous_category=%s THEN %s ELSE previous_category END,
          batch_id=NULL WHERE category=%s OR previous_category=%s
    """, (a, b, a, b, a, a))
    db.execute("UPDATE screenshots SET category=%s WHERE category=%s", (b, a))
    aliases = list(dict.fromkeys([*target["aliases"], a, *source["aliases"]]))
    db.execute("UPDATE categories SET aliases=%s WHERE id=%s", (aliases, target["id"]))
    db.execute("UPDATE categories SET archived_at=now(), merged_into=%s WHERE id=%s",
               (target["id"], source["id"]))
    after = merge_snapshot(db, source, fetch_profile(db, target["id"]))
    db.execute("""
        INSERT INTO category_merge_undo(source_id, target_id, snapshot, after_hash)
        VALUES (%s,%s,%s,%s)
        ON CONFLICT (singleton) DO UPDATE SET id=gen_random_uuid(), source_id=EXCLUDED.source_id,
            target_id=EXCLUDED.target_id, snapshot=EXCLUDED.snapshot, after_hash=EXCLUDED.after_hash
    """, (source["id"], target["id"], Jsonb(before), fingerprint(after)))


def undo_merge(db, merge_id):
    lock_management(db)
    undo = db.execute("SELECT * FROM category_merge_undo WHERE id=%s", (merge_id,)).fetchone()
    if not undo:
        raise HTTPException(409, "This merge is no longer available to undo.")
    source = fetch_profile(db, undo["source_id"])
    target = fetch_profile(db, undo["target_id"])
    if fingerprint(merge_snapshot(db, source, target)) != undo["after_hash"]:
        raise HTTPException(409, "The categories or their assignments changed. Your later edits were kept.")
    before = undo["snapshot"]
    names = [before["source"], before["target"]]
    moved = [r[0] for r in before["assignments"] if r[1] == names[0]]
    db.execute("UPDATE categories SET archived_at=NULL, merged_into=NULL WHERE id=%s", (source["id"],))
    db.execute("UPDATE categories SET aliases=%s WHERE id=%s", (before["aliases"], target["id"]))
    db.execute("UPDATE screenshots SET category=%s WHERE id=ANY(%s::uuid[])", (names[0], moved))
    db.execute("DELETE FROM category_feedback WHERE category=ANY(%s) OR previous_category=ANY(%s)", (names, names))
    db.execute("INSERT INTO category_feedback SELECT * FROM jsonb_populate_recordset(NULL::category_feedback,%s)",
               (Jsonb(before["feedback"]),))
    db.execute("DELETE FROM category_merge_undo")
    return {"name": names[0]}


def manage(db, category_id, change):
    if change.action != "preview_merge":
        lock_management(db)
    source = fetch_profile(db, category_id)
    if source["name"] != change.expected_name or source["merged_into"]:
        raise HTTPException(409, "The category has changed. Refresh the list.")
    if bool(source["archived_at"]) != (change.action == "restore"):
        raise HTTPException(409, "Check the current archive status and try again.")
    name = source["name"]
    if change.action == "rename":
        new_name = valid_name(change.new_name)
        check_alias(db, new_name, category_id)
        if db.execute("SELECT 1 FROM categories WHERE lower(name)=lower(%s) AND id<>%s",
                      (new_name, category_id)).fetchone():
            raise HTTPException(409, "That name is taken. Choose another name or merge the categories.")
        aliases = [s for s in source["aliases"] if s.casefold() != new_name.casefold()]
        if name.casefold() != new_name.casefold():
            aliases.append(name)
        db.execute("UPDATE categories SET name=%s,aliases=%s,profile_embedding=NULL WHERE id=%s",
                   (new_name, aliases, category_id))
        name = new_name
    elif change.action == "archive":
        db.execute("UPDATE categories SET archived_at=now() WHERE id=%s", (category_id,))
    elif change.action == "restore":
        db.execute("""
            UPDATE categories SET archived_at=NULL,
                auto_assign_since=CASE WHEN auto_assign_since IS NOT NULL THEN now() END
            WHERE id=%s
        """, (category_id,))
    else:
        if not change.target_id or category_id == change.target_id:
            raise HTTPException(422, "Choose another active category.")
        target = fetch_profile(db, change.target_id)
        if target["archived_at"]:
            raise HTTPException(409, "The destination is archived. Choose another category.")
        before = merge_snapshot(db, source, target)
        if change.action == "preview_merge":
            return preview_merge(before)
        if change.preview != fingerprint(before):
            raise HTTPException(409, "The merge has changed. Preview it again before confirming.")
        merge(db, source, target, before)
        name = target["name"]
    return {"name": name}


def refresh_renamed_profile(db, category_id, name):
    row = db.execute("SELECT description,keywords FROM categories WHERE id=%s AND name=%s",
                     (category_id, name)).fetchone()
    if row:
        vector = profile_vector(name, row["description"], row["keywords"])
        db.execute("""
            UPDATE categories SET profile_embedding=%s WHERE id=%s AND name=%s
              AND description=%s AND keywords=%s AND profile_embedding IS NULL
        """, (vector, category_id, name, row["description"], row["keywords"]))
