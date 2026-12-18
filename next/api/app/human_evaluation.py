"""Owner-only, query-first pilot. Raw inputs stay outside both Git and the web root."""

import fcntl
import hashlib
import json
import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from . import evaluation_ranking
from .config import PROJECT_ROOT
from .database import connect


REQUIRED = 12
PILOT_DIR = PROJECT_ROOT / ".mindvault-next" / "evaluation"


def no_cache(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/api/evaluation", dependencies=[Depends(no_cache)])


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str


class Search(Revision):
    query: str = Field(min_length=1, max_length=500)


class Targets(Revision):
    target_ids: list[str]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read():
    try:
        return json.loads((PILOT_DIR / "pilot.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"revision": "new", "entries": []}


@contextmanager
def _edit(expected):
    # Separate lock inode so atomic replacement and concurrent tabs cannot lose a save.
    PILOT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (PILOT_DIR / "pilot.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = _read()
        if expected != state["revision"]:
            raise HTTPException(409, "This pilot has changed. Refresh to continue.")
        state["revision"] = secrets.token_hex(16)
        yield state
        with NamedTemporaryFile(mode="w", dir=PILOT_DIR, delete=False) as temp:
            try:
                json.dump(state, temp)
                temp.flush()
                os.fsync(temp.fileno())
                os.replace(temp.name, PILOT_DIR / "pilot.json")
            finally:
                if os.path.exists(temp.name):
                    os.unlink(temp.name)


def _originals(db):
    # UUID order is stable and independent of search, recency, and saved labels.
    rows = db.execute("SELECT id, sha256 FROM screenshots ORDER BY id").fetchall()
    fingerprint = hashlib.sha256()
    for row in rows:
        fingerprint.update(f"{row['id']}:{row['sha256']}\n".encode())
    return [str(row["id"]) for row in rows], fingerprint.hexdigest()


def _view(state, pool=None):
    entries = state["entries"]
    labeled = sum("target_ids" in item for item in entries)
    view = dict(revision=state["revision"], required=REQUIRED, written=len(entries), labeled=labeled)
    if "results" in state:
        return dict(view, status="complete", results=state["results"], library_size=state["library_size"],
                    unidentified=sum(not item["target_ids"] for item in entries))
    if len(entries) < REQUIRED:
        return dict(view, status="writing")
    if pool is None:
        with connect() as db:
            pool = _originals(db)
    ids, digest = pool
    if digest != state["pool"]:
        return dict(view, status="changed")
    if labeled == REQUIRED:
        return dict(view, status="locked")
    return dict(view, status="labeling", original_ids=ids, query=entries[labeled]["query"])


def _require(view, phase):
    if view["status"] != phase:
        raise HTTPException(409, "That step is unavailable. Refresh to see the current step.")


def _start_labeling(state, pool):
    if not pool[0]:
        raise HTTPException(409, "Your library is empty. Add originals before labeling.")
    state["pool"] = pool[1]
    state["library_size"] = len(pool[0])
    for item in state["entries"]:
        item.pop("target_ids", None)
    return _view(state, pool)


@router.get("")
def progress():
    return _view(_read())


@router.post("/queries")
def write_query(body: Search):
    query = body.query.strip()
    if not query or "\x00" in query:
        raise HTTPException(422, "Enter a search phrase.")
    with _edit(body.revision) as state:
        _require(_view(state), "writing")
        entries = state["entries"]
        if any(item["query"].casefold().split() == query.casefold().split() for item in entries):
            raise HTTPException(409, "You already saved that search. Choose another from memory.")
        entries.append({"query": query})
        if len(entries) == REQUIRED:
            state["sealed_at"] = _now()
            with connect() as db:
                return _start_labeling(state, _originals(db))
        return _view(state)


@router.post("/targets")
def label_query(body: Targets):
    with _edit(body.revision) as state, connect() as db:
        pool = _originals(db)
        view = _view(state, pool)
        _require(view, "labeling")
        selected = set(body.target_ids)
        if len(selected) != len(body.target_ids) or not selected.issubset(pool[0]):
            raise HTTPException(422, "Choose each intended original once from this library.")
        # An explicit empty selection is unidentifiable. Never discard hard cases.
        state["entries"][view["labeled"]]["target_ids"] = body.target_ids
        if view["labeled"] + 1 == REQUIRED:
            state["locked_at"] = _now()
        return _view(state, pool)


@router.post("/relabel")
def relabel(body: Revision):
    with _edit(body.revision) as state, connect() as db:
        pool = _originals(db)
        _require(_view(state, pool), "changed")
        state.pop("locked_at", None)
        return _start_labeling(state, pool)


@router.post("/score")
def compare(body: Revision):
    with _edit(body.revision) as state, connect() as db:
        # pgvector registration may have already issued a catalog query.
        db.commit()
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        _require(_view(state, _originals(db)), "locked")
        try:
            state["results"] = evaluation_ranking.score(state["entries"], db)
        except evaluation_ranking.EvaluationUnavailable:
            raise HTTPException(503, "Check local Ollama, nomic-embed-text and the library's text "
                                "and visual embeddings. Your labels are locked. Retry when ready.") from None
        state["scored_at"] = _now()
        return _view(state)
