# How MindVault handles a screenshot

A Mac hosts one library. Safari on an iPhone can reach that same library over home Wi-Fi. The phone displays the images you open while the Mac stores the originals, indexes them and runs inference.

![Safari connects to the React interface and FastAPI over local HTTPS. The Mac hosts image storage, OCR, PostgreSQL and optional local models.](../assets/architecture.png)

## From import to retrieval

1. The [import handler](../next/api/app/main.py) checks an upload, looks for duplicates and saves the original. [Tesseract](../next/api/app/services.py) extracts text. The owner can correct a misread number or add a note without changing the image.
2. [PostgreSQL](../next/api/app/database.py) stores metadata, extracted text and links to categories and goals. Full-text indexes support word searches. The optional local embedding model adds vectors for semantic matches. A missing vector leaves the text searchable.
3. [Hybrid search](../next/api/app/services.py) combines keyword and vector rankings. A [topic search](../next/api/app/topic_search.py) can also surface items related to a goal. A goal filter shows explicit links. Clear the filter to find a relevant item you never filed.

## How Ask checks an answer

Search returns screenshots. Ask needs a passage that supports a particular claim. For “How long should the rice simmer?”, finding another recipe that mentions rice is insufficient.

[Passage selection](../next/api/app/passages.py) narrows the text to possible evidence. [Ask](../next/api/app/ask.py) checks the proposed reply against that evidence and keeps references to the source screenshots. A [fact check](../next/api/app/fact_verifier.py) can reject a time associated with a different dish or unit. If local chat is unavailable, the app can show a matching excerpt. You can open the original to check the OCR.

## What changes when you act

A suggestion is a candidate. You can rate it, snooze it or leave it alone. Choosing **Use this answer** opens an editable draft with the cited sources. Saving creates an [action](../next/api/app/actions.py) and a review date can bring it back in the [briefing](../next/api/app/briefing.py). Finishing the action and recording its outcome are separate choices.

The signed-in [Product evolution view](../next/web/src/ProductEvolution.jsx) uses the same search and Ask services for live examples. Its [Markdown download](product-journey.md) contains only the published guide. The API reads the file from the repository, so keep the `docs/` directory alongside `next/`.

## What runs where

| Component | Responsibility |
| --- | --- |
| [React and Vite](../next/web/) | Render search, source cards, review controls and actions. FastAPI serves the built app in local HTTPS mode. |
| [FastAPI](../next/api/app/main.py) | Check the owner session, validate writes and coordinate the library. |
| [PostgreSQL 17](../next/compose.yaml) | Store searchable text, vectors and feedback. The default configuration binds the database to the Mac’s loopback interface. |
| [Local model services](../next/api/app/config.py) | Ollama provides optional embeddings and chat. [Vision](../next/api/app/vision.py) can describe selected images. |
| Local files | Store original screenshots separately from database records. A complete backup needs both. |

For setup and access limits, see the [local app guide](../next/README.md). For reasoning and trade-offs, see [design decisions](design-decisions.md).
