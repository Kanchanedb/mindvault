# How MindVault handles a screenshot

A Mac hosts one library. Safari on an iPhone can reach that same library over home Wi-Fi. The phone displays the images you open while the Mac stores the originals, indexes them and runs inference.

![Safari connects to the React interface and FastAPI over local HTTPS. The Mac hosts image storage, OCR, PostgreSQL and optional local models.](../assets/architecture.png)

## From import to retrieval

The [import handler](../next/api/app/main.py#L608-L647) checks the file, skips duplicates and saves the original on disk. [Tesseract](../next/api/app/services.py#L31-L42) reads the words. PostgreSQL 17 stores the editable text, the owner’s note, metadata and links to categories and goals. Correcting “15 min” or adding “Try this on Sunday” leaves the original intact.

The [architecture diagram above](../assets/architecture.png) illustrates why MindVault keeps two embeddings. OCR reads **PostgreSQL 17**. Optional image analysis describes the **blue box and arrows**. Either clue can lead back to the same screenshot.

```mermaid
flowchart TD
    image["Original screenshot"] --> ocr["Tesseract OCR"]
    image --> vision["Qwen3-VL 4B (optional)"]
    ocr --> text["Extracted text + optional note"]
    vision --> clues["Description + topics"]
    vision --> titles["Possible titles"]

    text --> keywords["Keyword search"]
    text --> textModel["nomic-embed-text"]
    clues --> visualModel["nomic-embed-text"]
    clues --> visualWords["Visual word matching"]
    titles --> visualWords

    subgraph db["PostgreSQL 17 with pgvector"]
        textVector["Text embedding<br/>embedding · vector(768)"]
        visualVector["Visual embedding<br/>visual_embedding · vector(768)"]
    end
    textModel --> textVector
    visualModel --> visualVector
```

The visual embedding represents Qwen’s description and topics. Possible titles contribute only to visual word matching. Both word searches still work on saved text when the embedding model is offline.

### Hybrid search with both embeddings available

**Both embeddings remain independent in PostgreSQL.** They are never concatenated into a 1,536-dimensional vector.

At retrieval time, MindVault generates one query embedding, compares it against both stored embeddings independently, and combines the resulting rankings with keyword search using Weighted Reciprocal Rank Fusion.

**Ingestion creates two embeddings. Retrieval produces three rankings. Fusion produces one final result list.**

## How embeddings work

1. **Generate** — Ollama runs [`nomic-embed-text`](../next/api/app/config.py#L12-L18) separately on the [text](../next/api/app/services.py#L45-L67) and [visual description](../next/api/app/vision.py#L67-L86). MindVault appends the note to the OCR text before taking the first 8,000 characters. Keyword search still covers the full note.
2. **Store** — Each screenshot row can hold two independent 768-dimensional vectors, [`embedding`](../next/api/app/database.py#L161-L191) and [`visual_embedding`](../next/api/app/database.py#L361-L365). [Category profiles](../next/api/app/category_matching.py#L37-L54) use `categories.profile_embedding`.
3. **Index** — The [local `pg_pinecone` cosine index](../next/api/app/database.py#L374-L383), `screenshots_embedding_idx`, covers only `screenshots.embedding`. PostgreSQL chooses when to use it and compares visual vectors directly. Both searches run entirely on the Mac.
4. **Retrieve** — [Hybrid search](../next/api/app/services.py#L167-L178) uses pgvector’s cosine distance operator `<=>` for both [text similarity](../next/api/app/services.py#L109-L121) and [visual similarity](../next/api/app/visual_retrieval.py#L11-L44).
5. **Rank** — Keyword matches and text similarity each contribute a rank. Visual words and visual similarity produce [one shared visual rank](../next/api/app/visual_retrieval.py#L47-L87). MindVault [merges matches by screenshot ID](../next/api/app/services.py#L124-L164) so each original appears once.

A [topic search](../next/api/app/topic_search.py) can also surface items related to a goal. A goal filter shows explicit links. Clear the filter to find a relevant item you never filed.

## Where vision enters the pipeline

The first pass reads text. The optional second pass examines the pixels. Both paths contribute to category matching and retrieval. Ask checks factual claims against saved text.

| Step | Screenshot text | Image analysis |
|---|---|---|
| Capture | [Tesseract](../next/api/app/services.py#L31-L42) reads the words on import. | On request, [Qwen3-VL 4B](../next/api/app/vision.py) describes the scene, suggests topics and lists possible visible titles. The owner can inspect or remove the result. |
| Index | [Text embeddings](../next/api/app/services.py#L61-L67) use the extracted text and the owner’s reason for saving it. | When available, a [separate vector](../next/api/app/vision.py#L67-L86) embeds the generated description and topics. It represents the model’s words about the image. |
| Organize | Words, notes, tags and prior choices help identify a category. | [Category matching](../next/api/app/category_matching.py#L163-L176) can use descriptions, topics and similarity to profiles or other examples. Visual topics also inform [category discovery](../next/api/app/category_discovery.py#L37-L47) and [rule drafts](../next/api/app/category_enrichment.py#L54-L66). |
| Retrieve | [Keyword search](../next/api/app/services.py#L86-L101) includes the saved category. [Semantic search](../next/api/app/services.py#L109-L121) uses the text vector. | [Visual search](../next/api/app/visual_retrieval.py) matches words in descriptions, topics and possible titles. It also compares the same query embedding with the separate description vector. |
| Answer and act | [Ask](../next/api/app/ask.py#L55-L92) selects passages from screenshot text, notes and linked goal or project names. Saved actions can retain the answer and its citations. | Pixels and generated descriptions, topics and titles are excluded from the factual evidence. A visual guess cannot become a citation just because a screenshot was retrieved. |

[Enable vision](../next/README.md#local-vision) for a batch or choose **Analyze image** on an existing screenshot. During import, a strong match can qualify for automatic filing if the category allows it. Analyzing an existing item refreshes suggestions without moving it.

## How visual clues affect ranking

“Show me the architecture diagram with three interconnected services” opens a Library search. Ordinary Library queries and factual Ask questions share [hybrid search](../next/api/app/services.py#L167-L178). The [topic path](../next/api/app/topic_search.py) for recognized goals and the [Library Map](../next/api/app/topics.py#L304-L311) still use their existing text and relationship signals.

1. Normalize the question once. Use the same query embedding for text and visual similarity. Search reads saved analyses and never resends images to the vision model.
2. Keep a visual candidate if at least half of the distinct English word stems match, with at least two hits for multiword queries. One stem is sufficient for a one-word query. Alternatively accept a cosine similarity of at least 0.70 with a compatible description vector. If the embedding service is unavailable, word matching still works.
3. Add a reciprocal rank contribution per original. The visual weight is 0.5 for a single partial signal, 0.7 for full word coverage and 0.8 when both words and similarity qualify. [All-term text hits](../next/api/app/services.py#L124-L165) always come first. Among the remaining results, a visual match gets priority when at least two distinct stems qualify under step 2 and either the screenshot has a keyword hit or its visual similarity passes the cutoff. A screenshot with that support which leads both text rankings takes precedence. The combined rank score orders results within each group. See the [ranking replay](evaluation-results.md#ranking-replay). Filters and pagination follow ranking.
4. Show a [visual match](../next/web/src/VisualMatch.jsx) separately from the extracted passage. Ask takes up to five candidates and passes only the source fields to the answer service. With no cited answer it can show up to three uncited originals. Those previews cannot create an answer draft.

The thresholds are initial choices. A generated title can be wrong, and the query evaluates stored descriptions at search time. [The evaluation](evaluation-results.md#vision-assisted-retrieval) measures a small library and leaves large-library latency open.

## How Ask checks an answer

For a factual question, retrieval-augmented generation (RAG) starts with [hybrid retrieval](../next/api/app/main.py#L857-L885). Search returns candidate screenshots. Ask needs a passage that supports the claim. For “How long should the rice simmer?”, finding another recipe that mentions rice is insufficient.

[Passage selection](../next/api/app/passages.py) narrows the text to possible evidence. [Ask](../next/api/app/ask.py) checks the proposed reply against that evidence and keeps references to the source screenshots. A [fact check](../next/api/app/fact_verifier.py) can reject a time associated with a different dish or unit. If local chat is unavailable, the app can show a matching excerpt. You can open the original to check the OCR.

## What changes when you act

A suggestion is a candidate. You can rate it, snooze it or leave it alone. Choosing **Use this answer** opens an editable draft with the cited sources. Saving creates an [action](../next/api/app/actions.py) and a review date can bring it back in the [briefing](../next/api/app/briefing.py). Finishing the action and recording its outcome are separate choices.

The signed-in [Product evolution view](../next/web/src/ProductEvolution.jsx) uses the same search and Ask services for live examples. Its [Markdown download](product-journey.md) contains only the published guide. The API reads the file from the repository, so keep the `docs/` directory alongside `next/`.

## What runs where

| Component | Responsibility |
| --- | --- |
| [React and Vite](../next/web/) | Render search, source cards, review controls and actions. FastAPI serves the built app in local HTTPS mode. |
| [FastAPI](../next/api/app/main.py) | Check the owner session, validate writes and coordinate the library. |
| [PostgreSQL 17](../next/compose.yaml) | Store text, feedback and pgvector embeddings. Provide full-text search and a local `pg_pinecone` index on screenshot text embeddings. The database listens on the Mac’s loopback interface by default. |
| [Ollama](../next/api/app/config.py) | Run `nomic-embed-text` for embeddings, Llama 3.2 for chat and optional [Qwen3-VL](../next/api/app/vision.py) for image descriptions. |
| Local files | Store original screenshots separately from database records. A complete backup needs both. |

For setup and access limits, see the [local app guide](../next/README.md). For reasoning and trade-offs, see [design decisions](design-decisions.md).
