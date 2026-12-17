"""Create missing screenshot embeddings with the configured local Ollama model."""

from app.database import connect
from app.services import embed


def main() -> None:
    with connect() as connection:
        rows = connection.execute("""
            SELECT id, extracted_text
            FROM screenshots
            WHERE embedding IS NULL AND btrim(extracted_text) <> ''
            ORDER BY imported_at
        """).fetchall()

    embedded = 0
    skipped = 0
    with connect() as connection:
        for row in rows:
            vector = embed(row["extracted_text"])
            if vector is None:
                skipped += 1
                continue
            connection.execute(
                "UPDATE screenshots SET embedding=%s WHERE id=%s",
                (vector, row["id"]),
            )
            embedded += 1
            print(f"Embedded {embedded}/{len(rows)} screenshots")

    print(f"Done: {embedded} embedded, {skipped} skipped.")


if __name__ == "__main__":
    main()
