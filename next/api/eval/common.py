"""Shared reporting and isolated PostgreSQL fixtures for the public evaluations."""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
from psycopg import sql

from app import database


def report(suite, expected, actual, **details):
    passed = expected == actual
    print(json.dumps({
        "suite": suite, "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": passed, "expected": expected, "actual": actual, **details,
    }, indent=2, ensure_ascii=False))
    return 0 if passed else 1


@contextmanager
def temporary_library():
    """Never read or initialize the configured library. Use a separate test server."""
    admin_url = os.environ.get("MINDVAULT_EVAL_DATABASE_URL", "")
    url = urlsplit(admin_url)
    if (url.scheme not in {"postgres", "postgresql"} or url.path != "/postgres"
            or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.query or url.fragment
            or os.environ.get("PGHOSTADDR") or os.environ.get("PGSERVICE")):
        raise SystemExit("Set MINDVAULT_EVAL_DATABASE_URL to the local test server's /postgres "
                         "database without overrides. See docs/evaluation-results.md.")
    name = "mindvault_eval_" + uuid4().hex
    fixture_url = url._replace(path="/" + name).geturl()
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with patch.object(database, "DATABASE_URL", fixture_url):
                database.initialize_database()
                yield
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
