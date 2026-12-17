# How MindVault handles a screenshot

A Mac hosts one library. Safari on an iPhone can reach that same library over home Wi-Fi. The phone displays the images you open while the Mac stores the originals, indexes them and runs inference.

![Safari connects to the React interface and FastAPI over local HTTPS. The Mac hosts image storage, OCR, PostgreSQL and optional local models.](../assets/architecture.png)

## From import to retrieval

1. The [import handler](../next/api/app/main.py) checks an upload, looks for duplicates and saves the original. [Tesseract](../next/api/app/services.py) extracts text. The owner can correct a misread number or add a note without changing the image.
2. [PostgreSQL](../next/api/app/database.py) stores metadata, extracted text and links to categories and goals. Full-text indexes support word searches. The optional local embedding model adds vectors for semantic matches. A missing vector leaves the text searchable.
3. [Hybrid search](../next/api/app/services.py) combines keyword and vector rankings. A [topic search](../next/api/app/topic_search.py) can also surface items related to a goal. A goal filter shows explicit links. Clear the filter to find a relevant item you never filed.

## Where vision enters the pipeline

The first pass reads text. The optional second pass examines the pixels. The two paths meet in category matching and stay separate when MindVault chooses evidence for a factual answer.

| Step | Screenshot text | Image analysis |
|---|---|---|
| Capture | [Tesseract](../next/api/app/services.py#L30-L41) reads the words on import. | On request, [Qwen3-VL 4B](../next/api/app/vision.py) describes the scene, suggests topics and lists possible visible titles. The owner can inspect or remove the result. |
| Index | [Text embeddings](../next/api/app/services.py#L60-L66) use the extracted text and the owner’s reason for saving it. | When available, a [separate vector](../next/api/app/vision.py#L64-L83) embeds the generated description and topics. It represents the model’s words about the image. |
| Organize | Words, notes, tags and prior choices help identify a category. | [Category matching](../next/api/app/category_matching.py#L163-L176) can use descriptions, topics and similarity to profiles or other examples. Visual topics also inform [category discovery](../next/api/app/category_discovery.py#L37-L47) and [rule drafts](../next/api/app/category_enrichment.py#L54-L66). |
| Retrieve | [Keyword search](../next/api/app/services.py#L85-L100) includes the saved category. [Semantic search](../next/api/app/services.py#L108-L121) uses the text vector. | A category chosen with visual help can bring a screenshot into the results. Hybrid search and the [Library Map](../next/api/app/topics.py#L304-L311) do not query the visual vector. |
| Answer and act | [Ask](../next/api/app/ask.py#L55-L92) selects passages from screenshot text, notes and linked goal or project names. Saved actions can retain the answer and its citations. | Pixels and generated descriptions, topics and titles are excluded from the factual evidence. A visual guess cannot become a citation just because a screenshot was retrieved. |

[Enable vision](../next/README.md#local-vision) for a batch or choose **Analyze image** on an existing screenshot. During import, a strong match can qualify for automatic filing if the category allows it. Analyzing an existing item refreshes suggestions without moving it.

## How Ask checks an answer

For a factual question, retrieval-augmented generation (RAG) starts with [hybrid retrieval](../next/api/app/main.py#L857-L873). Search returns candidate screenshots. Ask needs a passage that supports the claim. For “How long should the rice simmer?”, finding another recipe that mentions rice is insufficient.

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
