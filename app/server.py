#!/usr/bin/env python3
"""Small, single-user, loopback-only MindVault Layer 1 prototype."""

from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.parse
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
WEB_DIR = APP_DIR / "web"
DATA_DIR = ROOT / ".mindvault-local"
IMAGE_DIR = DATA_DIR / "originals"
PG_DATA = DATA_DIR / "postgres"
MAX_UPLOAD = 20 * 1024 * 1024
MAX_ZIP_UPLOAD = 100 * 1024 * 1024
MAX_ZIP_IMAGE_BYTES = 250 * 1024 * 1024
MAX_ZIP_IMAGES = 200
DB_NAME = "mindvault"
APP_PORT = 8765
PG_BIN = Path(subprocess.check_output(["pg_config", "--bindir"], text=True).strip())
PG_CTL = PG_BIN / "pg_ctl"
INITDB = PG_BIN / "initdb"
PSQL = PG_BIN / "psql"
PG_ISREADY = PG_BIN / "pg_isready"
CURRENT_USER = os.environ.get("USER") or os.environ.get("USERNAME") or "postgres"
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic", "image/heif"}
ZIP_IMAGE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".heic": "image/heic", ".heif": "image/heif",
}


def run(args: list[str], *, input_text: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({"PGHOST": "127.0.0.1", "PGPORT": str(PORT), "PGUSER": CURRENT_USER})
    return subprocess.run(args, input=input_text, text=True, capture_output=True, env=env, check=check)


def sql_literal(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text cannot contain a null character.")
    return "'" + value.replace("'", "''") + "'"


def sql_text_array(values: list[str]) -> str:
    if not values:
        return "'{}'::text[]"
    return "ARRAY[" + ", ".join(sql_literal(value) for value in values) + "]::text[]"


def normalize_tags(value: object) -> list[str]:
    if isinstance(value, str):
        raw_tags = re.split(r"[,\n]", value)
    elif isinstance(value, list) and all(isinstance(tag, str) for tag in value):
        raw_tags = value
    else:
        raise ValueError("Tags must be a list of words or comma-separated text.")
    tags: list[str] = []
    seen: set[str] = set()
    for raw in raw_tags:
        tag = " ".join(raw.split())[:40]
        key = tag.casefold()
        if tag and key not in seen:
            tags.append(tag)
            seen.add(key)
    if len(tags) > 20:
        raise ValueError("Use 20 tags or fewer per screenshot.")
    return tags


CATEGORY_RULES = {
    "Work": ("career", "resume", "interview", "recruiter", "job", "leadership", "linkedin", "manager", "employee", "customer success", "sales", "team", "company goals", "professional"),
    "Technology": ("ai", "software", "code", "developer", "programming", "security", "technology", "app", "data", "automation", "agent", "cloud", "cybersecurity", "machine learning", "startup", "infrastructure", "prompt"),
    "Money": ("finance", "investment", "money", "retirement", "social security", "tax", "budget", "income", "wealth", "banking", "payment", "dollar"),
    "Food": ("recipe", "food", "grocery", "ingredient", "cook", "curry leaves", "fenugreek", "moringa", "restaurant", "supermarket"),
    "Health": ("health", "wellness", "medical", "fitness", "healing", "doctor", "therapy", "symptom", "exercise", "nutrition"),
    "Travel & places": ("travel", "museum", "hotel", "itinerary", "boston", "free admission", "tickets", "airport", "historic site", "park", "visit"),
    "Learning": ("learn", "course", "tutorial", "guide", "masterclass", "education", "lesson", "how to", "explainer"),
    "Shopping": ("shop", "buy", "where to buy", "product", "price", "store", "brand", "deal"),
    "Personal": ("family", "home", "personal", "birthday", "vacation", "hobby", "friends", "relationship"),
}
CATEGORY_OPTIONS = ["Needs review", *CATEGORY_RULES.keys()]


def classify_screenshot_text(text: str) -> dict[str, object]:
    normalized = " " + re.sub(r"\s+", " ", text.casefold()) + " "
    matches: dict[str, list[str]] = {}
    for category, keywords in CATEGORY_RULES.items():
        matches[category] = [
            keyword for keyword in keywords
            if re.search(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", normalized)
        ]

    ranked = sorted(matches, key=lambda category: len(matches[category]), reverse=True)
    best = ranked[0] if ranked and matches[ranked[0]] else ""
    best_score = len(matches[best]) if best else 0
    second_score = len(matches[ranked[1]]) if len(ranked) > 1 else 0
    confident = best_score >= 2 and best_score > second_score
    if confident:
        category = best
        confidence = round(min(0.95, 0.68 + 0.07 * (best_score - 2) + 0.03 * max(0, best_score - second_score - 1)), 2)
        suggested_category = ""
    else:
        category = "Needs review"
        confidence = round(min(0.64, 0.35 + 0.08 * best_score), 2) if best else 0.0
        suggested_category = best

    suggested_tags = []
    for keyword in matches.get(best, [])[:3]:
        suggested_tags.append("AI" if keyword == "ai" else " ".join(word.capitalize() for word in keyword.split()))
    return {
        "category": category,
        "category_source": "auto",
        "category_confidence": confidence,
        "suggested_category": suggested_category,
        "suggested_tags": suggested_tags,
    }


def pg_ready() -> bool:
    result = subprocess.run(
        [str(PG_ISREADY), "-h", "127.0.0.1", "-p", str(PORT), "-U", CURRENT_USER],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def choose_port() -> int:
    DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    port_path = DATA_DIR / "port"
    if port_path.exists():
        try:
            port = int(port_path.read_text().strip())
            if 1024 <= port <= 65535:
                return port
        except ValueError:
            pass
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    port_path.write_text(str(port))
    return port


PORT = choose_port()


def ensure_database() -> None:
    DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not PG_DATA.joinpath("PG_VERSION").exists():
        if not INITDB.exists():
            raise RuntimeError(f"PostgreSQL initdb was not found at {INITDB}.")
        subprocess.run(
            [str(INITDB), "-D", str(PG_DATA), "--username", CURRENT_USER, "--auth-local=trust", "--auth-host=trust", "--no-locale", "-E", "UTF8"],
            check=True,
            capture_output=True,
            text=True,
        )

    if not pg_ready():
        subprocess.run(
            [str(PG_CTL), "-D", str(PG_DATA), "-l", str(DATA_DIR / "postgres.log"), "-o", f"-h 127.0.0.1 -p {PORT} -c listen_addresses=127.0.0.1", "start"],
            check=True,
            capture_output=True,
            text=True,
        )
        for _ in range(50):
            if pg_ready():
                break
            time.sleep(0.1)
        else:
            raise RuntimeError(f"The local PostgreSQL server did not start. See {DATA_DIR / 'postgres.log'}.")

    exists = run([str(PSQL), "-X", "-qAt", "-d", "postgres", "-c", f"SELECT 1 FROM pg_database WHERE datname = {sql_literal(DB_NAME)};"]).stdout.strip()
    if exists != "1":
        run([str(PSQL), "-X", "-q", "-d", "postgres", "-c", f"CREATE DATABASE {DB_NAME};"])

    schema = """
    CREATE TABLE IF NOT EXISTS screenshot_assets (
      id UUID PRIMARY KEY,
      original_name TEXT NOT NULL,
      stored_name TEXT NOT NULL UNIQUE,
      media_type TEXT NOT NULL,
      byte_size BIGINT NOT NULL,
      sha256 TEXT NOT NULL,
      imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      extracted_text TEXT NOT NULL DEFAULT '',
      text_status TEXT NOT NULL DEFAULT 'needs review',
      tags TEXT[] NOT NULL DEFAULT '{}',
      category TEXT NOT NULL DEFAULT '',
      category_source TEXT NOT NULL DEFAULT 'auto',
      category_confidence REAL NOT NULL DEFAULT -1,
      suggested_category TEXT NOT NULL DEFAULT '',
      suggested_tags TEXT[] NOT NULL DEFAULT '{}'
    );
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS tags TEXT[] NOT NULL DEFAULT '{}';
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT '';
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS category_source TEXT NOT NULL DEFAULT 'auto';
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS category_confidence REAL NOT NULL DEFAULT -1;
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS suggested_category TEXT NOT NULL DEFAULT '';
    ALTER TABLE screenshot_assets ADD COLUMN IF NOT EXISTS suggested_tags TEXT[] NOT NULL DEFAULT '{}';
    CREATE INDEX IF NOT EXISTS screenshot_assets_imported_idx ON screenshot_assets (imported_at DESC);
    CREATE INDEX IF NOT EXISTS screenshot_assets_category_idx ON screenshot_assets (category);
    """
    run([str(PSQL), "-X", "-q", "-d", DB_NAME], input_text=schema)
    backfill_auto_categories()


def backfill_auto_categories() -> None:
    query = "SELECT COALESCE(json_agg(json_build_object('id', id, 'extracted_text', extracted_text)), '[]'::json)::text FROM screenshot_assets WHERE category_confidence < 0 AND category_source = 'auto';"
    rows = json.loads(run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", query]).stdout.strip() or "[]")
    statements = []
    for row in rows:
        result = classify_screenshot_text(row.get("extracted_text", ""))
        statements.append(
            "UPDATE screenshot_assets SET category = " + sql_literal(str(result["category"]))
            + ", category_confidence = " + str(float(result["category_confidence"]))
            + ", suggested_category = " + sql_literal(str(result["suggested_category"]))
            + ", suggested_tags = " + sql_text_array(result["suggested_tags"])
            + " WHERE id = " + sql_literal(row["id"])
            + " AND category_confidence < 0 AND category_source = 'auto';"
        )
    if statements:
        run([str(PSQL), "-X", "-q", "-d", DB_NAME], input_text="\n".join(statements))


OCR_BIN = DATA_DIR / "mindvault-ocr"


def prepare_ocr() -> tuple[str, str]:
    # Tesseract is a fast, fully local fallback. Prefer it when installed so a
    # broken or restricted Swift module-cache/toolchain does not disable OCR.
    tesseract = shutil.which("tesseract")
    if tesseract:
        return "tesseract", tesseract

    swiftc = shutil.which("swiftc")
    source = APP_DIR / "ocr.swift"
    if not swiftc or not source.exists():
        return "", ""
    # Keep Swift's generated module cache with the app's local data instead of
    # writing to a user-global cache directory. This also works in restricted
    # development environments where the home-directory cache is not writable.
    module_cache = DATA_DIR / "swift-module-cache"
    module_cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = subprocess.run(
        [swiftc, "-module-cache-path", str(module_cache), "-O", str(source), "-o", str(OCR_BIN)],
        capture_output=True,
        text=True,
    )
    return ("vision", str(OCR_BIN)) if result.returncode == 0 else ("", "")


OCR_ENGINE = ""
OCR_COMMAND = ""


def recognize_image(path: Path) -> str:
    if not OCR_COMMAND:
        return ""
    command = [OCR_COMMAND, str(path), "stdout"] if OCR_ENGINE == "tesseract" else [OCR_COMMAND, str(path)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=45)
    if result.returncode != 0:
        return ""
    return result.stdout.strip()[:100_000]


def json_response(handler: BaseHTTPRequestHandler, payload: object, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    server_version = "MindVaultLayer1/0.1"

    def log_message(self, fmt: str, *args: object) -> None:
        # Avoid logging request bodies, filenames, or extracted screenshot text.
        sys.stderr.write("MindVault local server: " + (fmt % args) + "\n")

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        super().end_headers()

    def local_request_ok(self) -> bool:
        host = self.headers.get("Host", "")
        return host in {f"127.0.0.1:{APP_PORT}", f"localhost:{APP_PORT}"}

    def require_local(self) -> bool:
        if self.local_request_ok():
            return True
        json_response(self, {"error": "Use the local MindVault address shown in the terminal."}, 403)
        return False

    def do_GET(self) -> None:
        if not self.require_local():
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/" or path == "/index.html":
            self.serve_file(WEB_DIR / "index.html", "text/html; charset=utf-8")
            return
        if path == "/api/assets":
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self.list_assets(
                params.get("q", [""])[0], params.get("category", [""])[0],
                params.get("limit", ["24"])[0], params.get("offset", ["0"])[0],
                params.get("sort", ["recent"])[0],
            )
            return
        match = re.fullmatch(r"/files/([0-9a-f-]{36})", path)
        if match:
            self.serve_image(match.group(1))
            return
        json_response(self, {"error": "Not found"}, 404)

    def do_POST(self) -> None:
        if not self.require_local():
            return
        if self.headers.get("X-MindVault-Local") != "1":
            json_response(self, {"error": "Request rejected."}, 403)
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/assets":
            self.import_asset()
            return
        if path == "/api/import-zip":
            self.import_zip()
            return
        match = re.fullmatch(r"/api/assets/([0-9a-f-]{36})/ocr", path)
        if match:
            self.retry_ocr(match.group(1))
            return
        json_response(self, {"error": "Not found"}, 404)

    def do_PUT(self) -> None:
        if not self.require_local():
            return
        if self.headers.get("X-MindVault-Local") != "1":
            json_response(self, {"error": "Request rejected."}, 403)
            return
        match = re.fullmatch(r"/api/assets/([0-9a-f-]{36})", urllib.parse.urlsplit(self.path).path)
        if not match:
            json_response(self, {"error": "Not found"}, 404)
            return
        self.save_text(match.group(1))

    def do_DELETE(self) -> None:
        if not self.require_local():
            return
        if self.headers.get("X-MindVault-Local") != "1":
            json_response(self, {"error": "Request rejected."}, 403)
            return
        match = re.fullmatch(r"/api/assets/([0-9a-f-]{36})", urllib.parse.urlsplit(self.path).path)
        if not match:
            json_response(self, {"error": "Not found"}, 404)
            return
        self.delete_asset(match.group(1))

    def body(self, max_size: int) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > max_size:
            limit_mb = max(1, max_size // (1024 * 1024))
            raise ValueError(f"The request is empty or exceeds the {limit_mb} MB limit.")
        return self.rfile.read(length)

    def import_asset(self) -> None:
        try:
            content = self.body(MAX_UPLOAD)
            media_type = self.headers.get("Content-Type", "").split(";", 1)[0].lower()
            raw_name = urllib.parse.unquote(self.headers.get("X-File-Name", "screenshot"))
            result = self.store_image(raw_name, content, media_type)
            json_response(self, result)
        except ValueError as exc:
            json_response(self, {"error": str(exc)}, 400)
        except (subprocess.SubprocessError, OSError) as exc:
            json_response(self, {"error": f"Could not save the screenshot locally: {exc}"}, 500)

    def store_image(self, raw_name: str, content: bytes, media_type: str) -> dict[str, object]:
        extension = image_extension(content, media_type)
        if not extension:
            raise ValueError("Choose a PNG, JPEG, WebP, or HEIC screenshot.")
        original_name = Path(raw_name.replace("\\", "/")).name.strip()[:255] or "screenshot"
        digest = hashlib.sha256(content).hexdigest()
        existing = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", "SELECT id FROM screenshot_assets WHERE sha256 = " + sql_literal(digest) + " LIMIT 1;"]).stdout.strip()
        if existing:
            return {"id": existing, "original_name": original_name, "duplicate": True, "text_status": "Already in your library"}

        asset_id = str(uuid.uuid4())
        stored_name = asset_id + extension
        stored_path = IMAGE_DIR / stored_name
        stored_path.write_bytes(content)
        text = recognize_image(stored_path)
        status = "OCR done — review text" if text else "OCR unavailable — enter text manually"
        classification = classify_screenshot_text(text)
        statement = (
            "INSERT INTO screenshot_assets (id, original_name, stored_name, media_type, byte_size, sha256, extracted_text, text_status, category, category_source, category_confidence, suggested_category, suggested_tags) VALUES ("
            + ", ".join([
                sql_literal(asset_id), sql_literal(original_name), sql_literal(stored_name), sql_literal(media_type),
                str(len(content)), sql_literal(digest), sql_literal(text), sql_literal(status),
                sql_literal(str(classification["category"])), sql_literal(str(classification["category_source"])),
                str(float(classification["category_confidence"])), sql_literal(str(classification["suggested_category"])),
                sql_text_array(classification["suggested_tags"]),
            ])
            + ");"
        )
        run([str(PSQL), "-X", "-q", "-d", DB_NAME], input_text=statement)
        return {"id": asset_id, "original_name": original_name, "duplicate": False, "text_status": status}

    def import_zip(self) -> None:
        try:
            content = self.body(MAX_ZIP_UPLOAD)
            try:
                archive = zipfile.ZipFile(io.BytesIO(content))
            except zipfile.BadZipFile as exc:
                raise ValueError("That file is not a readable ZIP archive.") from exc

            candidates = [entry for entry in archive.infolist() if not entry.is_dir() and Path(entry.filename.replace("\\", "/")).suffix.lower() in ZIP_IMAGE_TYPES]
            if len(candidates) > MAX_ZIP_IMAGES:
                raise ValueError(f"A ZIP can contain at most {MAX_ZIP_IMAGES} supported images.")
            declared_bytes = sum(entry.file_size for entry in candidates)
            if declared_bytes > MAX_ZIP_IMAGE_BYTES:
                raise ValueError("The uncompressed images in this ZIP exceed the 250 MB limit.")

            imported = duplicates = skipped = 0
            errors: list[str] = []
            for entry in candidates:
                mode = (entry.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode) or entry.flag_bits & 0x1 or entry.file_size > MAX_UPLOAD:
                    skipped += 1
                    continue
                safe_name = Path(entry.filename.replace("\\", "/")).name[:255] or "screenshot"
                try:
                    with archive.open(entry) as stream:
                        raw = stream.read(MAX_UPLOAD + 1)
                    if len(raw) > MAX_UPLOAD:
                        skipped += 1
                        continue
                    media_type = ZIP_IMAGE_TYPES[Path(safe_name).suffix.lower()]
                    result = self.store_image(safe_name, raw, media_type)
                    if result["duplicate"]:
                        duplicates += 1
                    else:
                        imported += 1
                except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
                    skipped += 1
                    errors.append(safe_name)

            json_response(self, {"imported": imported, "duplicates": duplicates, "skipped": skipped, "error_files": errors[:10]})
        except (ValueError, zipfile.BadZipFile) as exc:
            json_response(self, {"error": str(exc)}, 400)
        except (subprocess.SubprocessError, OSError) as exc:
            json_response(self, {"error": f"Could not import the ZIP locally: {exc}"}, 500)

    def list_assets(self, query: str, selected_category: str = "", raw_limit: str = "24", raw_offset: str = "0", sort: str = "recent") -> None:
        try:
            limit = max(1, min(50, int(raw_limit)))
            offset = max(0, min(1_000_000, int(raw_offset)))
        except ValueError:
            limit, offset = 24, 0
        order_by = {
            "recent": "imported_at DESC, id DESC",
            "oldest": "imported_at ASC, id ASC",
            "name": "lower(original_name) ASC, imported_at DESC",
        }.get(sort, "imported_at DESC, id DESC")

        query = query.strip().casefold()
        if query:
            needle = sql_literal(query)
            search_clause = "(POSITION(" + needle + " IN lower(original_name)) > 0 OR POSITION(" + needle + " IN lower(extracted_text)) > 0 OR POSITION(" + needle + " IN lower(category)) > 0 OR POSITION(" + needle + " IN lower(suggested_category)) > 0 OR EXISTS (SELECT 1 FROM unnest(tags || suggested_tags) AS candidate_tag WHERE POSITION(" + needle + " IN lower(candidate_tag)) > 0))"
        else:
            search_clause = "TRUE"

        category_statement = (
            "SELECT COALESCE(json_agg(json_build_object('name', category, 'count', total) ORDER BY (category <> 'Needs review'), category), '[]'::json)::text "
            "FROM (SELECT category, COUNT(*) AS total FROM screenshot_assets WHERE " + search_clause + " GROUP BY category) category_counts;"
        )
        category_counts = json.loads(run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", category_statement]).stdout.strip() or "[]")
        counts_by_category = {item["name"].casefold(): int(item["count"]) for item in category_counts}
        selected_key = selected_category.strip().casefold()
        available_categories = [
            {"name": name, "count": counts_by_category.get(name.casefold(), 0)}
            for name in CATEGORY_OPTIONS
            if counts_by_category.get(name.casefold(), 0) > 0 or name.casefold() == selected_key
        ]

        where_clause = search_clause
        selected_category = selected_category.strip()
        if selected_category:
            where_clause += " AND lower(category) = " + sql_literal(selected_category.casefold())
        total = int(run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", "SELECT COUNT(*) FROM screenshot_assets WHERE " + where_clause + ";"]).stdout.strip() or "0")
        statement = f"""
        SELECT COALESCE(json_agg(json_build_object(
          'id', id, 'original_name', original_name, 'media_type', media_type,
          'byte_size', byte_size, 'imported_at', imported_at,
          'extracted_text', extracted_text, 'text_status', text_status, 'tags', tags,
          'category', category, 'category_source', category_source,
          'category_confidence', category_confidence, 'suggested_category', suggested_category,
          'suggested_tags', suggested_tags
        ) ORDER BY {order_by}), '[]'::json)::text
        FROM (
          SELECT * FROM screenshot_assets
          WHERE {where_clause} ORDER BY {order_by} LIMIT {limit} OFFSET {offset}
        ) AS screenshot_page;
        """
        items = json.loads(run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", statement]).stdout.strip() or "[]")
        json_response(self, {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "available_categories": available_categories,
            "category_options": CATEGORY_OPTIONS,
            "ocr_available": bool(OCR_COMMAND),
        })

    def save_text(self, asset_id: str) -> None:
        try:
            payload = json.loads(self.body(120_000).decode("utf-8"))
            text = payload.get("extracted_text")
            if not isinstance(text, str) or len(text) > 100_000:
                raise ValueError("Text must be under 100,000 characters.")

            current_query = "SELECT json_build_object('category_source', category_source, 'extracted_text', extracted_text, 'text_status', text_status)::text FROM screenshot_assets WHERE id = " + sql_literal(asset_id) + ";"
            current_raw = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", current_query]).stdout.strip()
            if not current_raw:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            current = json.loads(current_raw)

            assignments = ["extracted_text = " + sql_literal(text)]
            text_changed = text != current["extracted_text"]
            status = current["text_status"]
            if text_changed:
                status = "Text edited by user" if text else "No text entered"
                assignments.append("text_status = " + sql_literal(status))
            if "tags" in payload:
                assignments.append("tags = " + sql_text_array(normalize_tags(payload["tags"])))
                assignments.append("suggested_tags = '{}'::text[]")

            if "category" in payload:
                requested_category = payload["category"]
                if not isinstance(requested_category, str):
                    raise ValueError("Choose a category from the list.")
                category = next((option for option in CATEGORY_OPTIONS if option.casefold() == requested_category.casefold()), None)
                if category is None:
                    raise ValueError("Choose a category from the list.")
                assignments.extend([
                    "category = " + sql_literal(category),
                    "category_source = 'manual'",
                    "category_confidence = 1.0",
                    "suggested_category = ''",
                ])

            if text_changed:
                classification = classify_screenshot_text(text)
                assignments.append("suggested_tags = " + sql_text_array(classification["suggested_tags"]))
                if "category" not in payload and current["category_source"] == "auto":
                    assignments.extend([
                        "category = " + sql_literal(str(classification["category"])),
                        "category_confidence = " + str(float(classification["category_confidence"])),
                        "suggested_category = " + sql_literal(str(classification["suggested_category"])),
                    ])

            statement = "UPDATE screenshot_assets SET " + ", ".join(assignments) + " WHERE id = " + sql_literal(asset_id) + " RETURNING id;"
            result = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME], input_text=statement).stdout.strip()
            if not result:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            json_response(self, {"ok": True, "text_status": status})
        except (ValueError, json.JSONDecodeError) as exc:
            json_response(self, {"error": str(exc)}, 400)
        except subprocess.SubprocessError as exc:
            json_response(self, {"error": f"Could not update text: {exc}"}, 500)

    def delete_asset(self, asset_id: str) -> None:
        try:
            query = "SELECT stored_name FROM screenshot_assets WHERE id = " + sql_literal(asset_id) + ";"
            stored_name = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", query]).stdout.strip()
            if not stored_name:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            if Path(stored_name).name != stored_name:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            deletion = "DELETE FROM screenshot_assets WHERE id = " + sql_literal(asset_id) + " RETURNING id;"
            result = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME], input_text=deletion).stdout.strip()
            if not result:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            (IMAGE_DIR / stored_name).unlink(missing_ok=True)
            json_response(self, {"ok": True})
        except (subprocess.SubprocessError, OSError) as exc:
            json_response(self, {"error": f"Could not delete the screenshot: {exc}"}, 500)

    def retry_ocr(self, asset_id: str) -> None:
        if not OCR_COMMAND:
            json_response(self, {"error": "No local OCR engine is available."}, 503)
            return
        try:
            statement = "SELECT json_build_object('stored_name', stored_name, 'extracted_text', extracted_text, 'category_source', category_source)::text FROM screenshot_assets WHERE id = " + sql_literal(asset_id) + ";"
            raw = run([str(PSQL), "-X", "-qAt", "-d", DB_NAME, "-c", statement]).stdout.strip()
            if not raw:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            item = json.loads(raw)
            if item["extracted_text"].strip():
                json_response(self, {"error": "Text is already present; it was left unchanged."}, 409)
                return
            stored_name = item["stored_name"]
            if Path(stored_name).name != stored_name:
                json_response(self, {"error": "Screenshot not found."}, 404)
                return
            text = recognize_image(IMAGE_DIR / stored_name)
            if not text:
                json_response(self, {"error": "OCR did not find readable text in this image."}, 422)
                return
            status = "OCR done — review text"
            assignments = [
                "extracted_text = " + sql_literal(text),
                "text_status = " + sql_literal(status),
            ]
            classification = classify_screenshot_text(text)
            assignments.append("suggested_tags = " + sql_text_array(classification["suggested_tags"]))
            if item["category_source"] == "auto":
                assignments.extend([
                    "category = " + sql_literal(str(classification["category"])),
                    "category_confidence = " + str(float(classification["category_confidence"])),
                    "suggested_category = " + sql_literal(str(classification["suggested_category"])),
                ])
            update = "UPDATE screenshot_assets SET " + ", ".join(assignments) + " WHERE id = " + sql_literal(asset_id) + ";"
            run([str(PSQL), "-X", "-q", "-d", DB_NAME], input_text=update)
            json_response(self, {"ok": True, "text_status": status})
        except (subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
            json_response(self, {"error": f"Could not retry OCR: {exc}"}, 500)

    def serve_image(self, asset_id: str) -> None:
        result = run([str(PSQL), "-X", "-qAt", "-F", "\t", "-d", DB_NAME, "-c", "SELECT stored_name, media_type FROM screenshot_assets WHERE id = " + sql_literal(asset_id) + ";"]).stdout.strip()
        if not result:
            json_response(self, {"error": "Not found"}, 404)
            return
        stored_name, media_type = result.split("\t", 1)
        if Path(stored_name).name != stored_name:
            json_response(self, {"error": "Not found"}, 404)
            return
        self.serve_file(IMAGE_DIR / stored_name, media_type)

    def serve_file(self, path: Path, media_type: str) -> None:
        try:
            body = path.read_bytes()
        except OSError:
            json_response(self, {"error": "Not found"}, 404)
            return
        self.send_response(200)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def image_extension(content: bytes, media_type: str) -> str:
    if media_type not in ALLOWED_TYPES:
        return ""
    if content.startswith(b"\x89PNG\r\n\x1a\n") and media_type == "image/png":
        return ".png"
    if content.startswith(b"\xff\xd8\xff") and media_type == "image/jpeg":
        return ".jpg"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP" and media_type == "image/webp":
        return ".webp"
    if len(content) >= 12 and content[4:8] == b"ftyp" and media_type in {"image/heic", "image/heif"}:
        return ".heic"
    return ""


def main() -> None:
    global OCR_ENGINE, OCR_COMMAND
    try:
        ensure_database()
        OCR_ENGINE, OCR_COMMAND = prepare_ocr()
    except Exception as exc:
        print(f"MindVault could not start: {exc}", file=sys.stderr)
        print("Check that local PostgreSQL tools are installed (pg_config, initdb, pg_ctl, psql).", file=sys.stderr)
        sys.exit(1)
    server = ThreadingHTTPServer(("127.0.0.1", APP_PORT), Handler)
    print(f"MindVault Layer 1 is ready at http://127.0.0.1:{APP_PORT}")
    print(f"Original screenshots and database are stored locally in: {DATA_DIR}")
    if OCR_COMMAND:
        print(f"Local OCR engine: {OCR_ENGINE}")
    else:
        print("Local OCR could not be prepared. You can still enter extracted text manually.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMindVault web app stopped. The local PostgreSQL data remains on disk.")
        server.server_close()


if __name__ == "__main__":
    print("This MindVault prototype is retired. Use the current app in next/ at http://127.0.0.1:5173.", file=sys.stderr)
    sys.exit(1)
