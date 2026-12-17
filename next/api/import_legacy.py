"""Copy the current Layer 1 screenshots into the new PostgreSQL database."""

import uuid

from app.config import PROJECT_ROOT, UPLOAD_DIR
from app.database import connect
from app.category_matching import auto_assign_new, UNSORTED
from app.services import extract_text, save_embedding, sha256

LEGACY_DIR = PROJECT_ROOT / ".mindvault-local" / "originals"
MIME_BY_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def main() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if not LEGACY_DIR.exists():
        print(f"No Layer 1 screenshot folder found at {LEGACY_DIR}")
        return
    imported = 0
    skipped = 0
    for source in sorted(LEGACY_DIR.iterdir()):
        media_type = MIME_BY_SUFFIX.get(source.suffix.lower())
        if not source.is_file() or not media_type:
            skipped += 1
            continue
        content = source.read_bytes()
        digest = sha256(content)
        with connect() as connection:
            if connection.execute("SELECT 1 FROM screenshots WHERE sha256=%s", (digest,)).fetchone():
                skipped += 1
                continue
        asset_id = uuid.uuid4()
        stored_name = f"{asset_id}{source.suffix.lower()}"
        destination = UPLOAD_DIR / stored_name
        destination.write_bytes(content)
        text = extract_text(destination)
        status = "OCR done — review text" if text else "OCR unavailable or no readable text"
        try:
            with connect() as connection:
                connection.execute("""
                    INSERT INTO screenshots
                        (id, original_name, stored_name, media_type, byte_size, sha256, extracted_text, text_status, category)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (asset_id, source.name, stored_name, media_type, len(content), digest, text, status, UNSORTED))
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        save_embedding(str(asset_id), text)
        with connect() as connection:
            auto_assign_new(connection, asset_id)
        imported += 1
        print(f"Imported {source.name} · {status}")
    print(f"Finished: {imported} imported, {skipped} already present or unsupported.")


if __name__ == "__main__":
    main()
