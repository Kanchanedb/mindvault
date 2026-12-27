# What the checks show

[Human search pilot](#independently-written-searches) · [Ranking replay](#ranking-replay) · [80-screenshot comparison](#full-library-retrieval-check) · [Four public images](#vision-assisted-retrieval) · [Three live Ask replies](#where-the-answer-came-from) · [Repeat the evaluations](#checks-you-can-run)

## Independently written searches

**Collection is ready. Human scores are pending.** [Decision 30](case-study.md#30) separates writing, labeling and scoring. The owner saves 12 searches from memory before seeing a gallery and chooses all acceptable originals before seeing any rankings. The [protocol](human-evaluation.md) defines first-place hits as the primary outcome and tracks regressions, unidentified targets and different top-five misses across Library and Ask.

The [workflow check](../next/api/eval/human_workflow.py) passed on invented inputs in a disposable database. It exercises the evaluation machinery. The 159 searches below remain development evidence.

## Ranking replay

**The two search paths had the same score and missed different pictures.** After the [full-library rescan](#full-library-retrieval-check), Ask and Library each placed 157 of 159 targets in their first five results. Comparing the searches individually revealed one shared text miss and a different appearance miss on each path.

[Decision 29](case-study.md#29) · [Paired counts and scores](../next/api/eval/ranking-replay-2026-12-17.json) · [Synthetic regression tests](../next/api/tests/test_ranking_replay.py) · [Report checks](../scripts/test_ranking_replay.py)

### What moved

| Target on 80 unchanged screenshots | Before | After |
|---|---:|---:|
| Appearance queries, first | 71/80 | 75/80 |
| Text queries, first | 70/79 | 76/79 |
| All queries, first | 141/159 (88.7%) | 151/159 (95.0%) |
| All queries, top five | 157/159 (98.7%) | 159/159 (100%) |

The table applies to both paths. Each query counts once. In Ask, 12 targets moved up and 147 kept the same rank. In Library, 11 moved up and 148 kept the same rank. No target fell within the measured top-five bands. Mean reciprocal rank at five rose from 0.9271 to 0.9706 for Ask and from 0.9263 to 0.9714 for Library. **Eight targets still ranked below first.** This check measures retrieval before generating an answer.

### Why the failures occurred

| Failure pattern | What the trace showed | Result after the change |
|---|---|---|
| Previously reported regression | Both text rankings put the target first. It matched visual words too. Two other pictures gained a larger bonus from visual similarity. | Third to first in both paths |
| Shared text miss | The only match for all the query terms had a semantic score below the cutoff. With no visual candidates, the old code skipped its all-term priority. | Sixth to first in both paths |
| Appearance miss in Ask | The target matched every visual term and had high visual similarity. Its text vector ranked eleventh, just outside the ten candidates Ask drew from that list. | Seventh to fourth in Ask. It stayed fifth in Library. |
| Appearance miss in Library | A partial keyword hit also matched six of ten visual stems. Library’s wider candidate lists let several weaker partial matches accumulate both text contributions. | Sixth to first in Library and third to first in Ask |

I tried widening Ask’s candidate lists in a local comparison. That changed which picture was missed. I kept the existing limits and [changed the ranking order](architecture.md#how-visual-clues-affect-ranking). The semantic thresholds stayed fixed. Generated descriptions still stay out of the answer prompt and citations.

### How to interpret the replay

The previous run retained aggregate figures and removed its private query files. I regenerated the 80 appearance queries with the [recorded local prompt, preview size and seed](../next/api/eval/library_probes.py) and rebuilt 79 queries from the middle of saved OCR. The [prior code](https://github.com/Kanchanedb/mindvault/tree/8d675bad60a97f1533616577c691e31a4ff0d92b/next/api/app) reproduced every published post-rescan metric by group and search path. One reconstructed case also matched the reported first-to-third ranking pattern. Aggregate agreement cannot prove every original phrase was identical.

For this comparison I held the regenerated queries, target originals, query embeddings and stored library fixed. I examined several ranking choices on these examples, so these are development results. The same model family generated the appearance probes and the indexed descriptions. The [scorer](../next/api/eval/library_retrieval.py) treats ranks beyond fifth as tied misses. The public report contains only numeric summaries.

**Separate text check.** Before selecting the final ranking, I took the first five eligible words from each screenshot’s OCR, skipping short or duplicate queries. Of 77 additional searches, first-place hits rose from 72 to 76. All 77 stayed in the top five. This tests different phrases on the same images. Independently written visual searches on a new collection are still needed.

**Other checks.** Replaying the saved [four public diagrams](#vision-assisted-retrieval) left all twelve vision-assisted target ranks unchanged, including two misses. The [three live citation checks](../next/api/eval/vision_answers.py) and [thirteen factual questions](../next/api/eval/ask_quality.py) passed. Those checks cover a small set of known examples.

To run the public failure examples and verify the aggregate arithmetic from the repository root, use the [installed API environment](../next/README.md#first-time-setup).

```sh
(cd next/api && .venv/bin/python -m unittest discover -s tests -p 'test_ranking_replay.py' -v)
python3 -m unittest discover -s scripts -p 'test_ranking_replay.py' -v
```

## Full-library retrieval check

Could more complete visual coverage help find an original without pushing good text matches down the list? I ran [the same search implementation](https://github.com/Kanchanedb/mindvault/blob/2b8671dde36568924a48b10ac336614e4b2e07d7/next/api/app/services.py#L166-L177) before and after a local rescan of 80 screenshots. The baseline already had five visual descriptions and five visual embeddings. The new pass replaced those five and added the missing 75. The change measures the combined effect of wider coverage and refreshed descriptions.

**The intended original ranked first on 141 of 159 searches, up from 120.** Library and Ask produced the same counts at first place and in the top five. The table counts each search once.

| Search type | First before | First after | Top five before | Top five after |
|---|---:|---:|---:|---:|
| Appearance | 59/80 (73.8%) | 71/80 (88.8%) | 71/80 (88.8%) | 79/80 (98.8%) |
| Saved words | 61/79 (77.2%) | 70/79 (88.6%) | 77/79 (97.5%) | 78/79 (98.7%) |
| All searches | 120/159 (75.5%) | 141/159 (88.7%) | 148/159 (93.1%) | 157/159 (98.7%) |

Across the 159 searches, 29 targets rose, 129 stayed in the same rank band and one fell. Positions below fifth count as a single band. **Nine searches gained a top-five hit and none lost one.** Two searches still missed their targets in the top five. These are retrieval results. Answer quality was outside this experiment.

[Aggregate results](../next/api/eval/library-retrieval-2026-12-17.json) · [Decision 28](case-study.md#28) · [Query and rank measurement](../next/api/eval/library_probes.py) · [Scoring tests](../next/api/tests/test_library_retrieval.py)

### Which searches changed?

- **Appearance.** Thirteen new first-place hits and one loss gave a net gain of twelve. In the one regression the target fell from first to third. It led both text rankings, but the new winner matched visual terms and visual similarity. The target qualified only on visual terms. The [ranker at that revision](https://github.com/Kanchanedb/mindvault/blob/8d675bad60a97f1533616577c691e31a4ff0d92b/next/api/app/visual_retrieval.py) gave agreement a larger weight.
- **Saved words.** Nine searches gained first place. In the Ask replay, six of those winners matched the visual analysis directly. The other three had no visual match. At that revision, the ranker promoted all-term text matches only when a visual candidate qualified. That rule can reorder screenshots even if the winner only matched text.
- **Text overlap.** After recording the baseline, I checked the distinct English word stems shared by each normalized appearance query and its target’s OCR. Some overlap occurred in 73 of 80 queries. With less than half the stems shared, first-place hits rose from 29 to 40 out of 48. With half or more shared, they rose from 30 to 31 out of 32. This exploratory breakdown helps explain where the gains occurred.

### How the comparison worked

1. **Choose the target first.** I used each original as the target for one appearance query. Before rescanning, I gave local Qwen3-VL 4B a 768-pixel preview and a separate [search prompt](../next/api/eval/library_probes.py). It had no access to the indexed descriptions or previous search results. I kept all 80 generated phrases, including ones longer than requested. For 79 originals with text, I also took four words from the middle of the saved OCR after removing short words and common question framing. One image had no usable text.
2. **Record the baseline.** I froze the 159 queries, targets and local `nomic-embed-text` query vectors. I ran hybrid search with the five-result limit used for factual Ask and the 80-result limit used for an unfiltered Library search. This tests retrieval before answer generation. It skips the separate named-topic route.
3. **Refresh only the visual fields.** I ran the [production prompt](../next/api/app/vision.py) locally on all 80 images and embedded each description and its topics. I staged the results first, checked for concurrent edits and committed both fields together. I compared original file hashes and all other screenshot fields before and after. OCR, text embeddings, notes, categories, goal links and review choices stayed intact.
4. **Repeat both searches.** I reused the same vectors and settings. A hit requires the exact original. A visually similar screenshot counts as a miss, even if a person would also accept it. A search returning nothing is tracked separately from one showing a different original first.

### What the numbers can tell us

This is one paired check on one library. The same model family wrote the appearance queries and the descriptions, which may favor similar wording. The text controls also reuse indexed words. Neither set captures how people naturally search. The next evaluation should use independently written queries, include requests with no matching screenshot and allow multiple acceptable originals.

The [aggregate report](../next/api/eval/library-retrieval-2026-12-17.json) includes mean reciprocal rank at five, which gives the target 1 point for first, ½ for second, down to ⅕ for fifth and zero beyond that. The [scorer](../next/api/eval/library_retrieval.py) publishes only numeric summaries for fixed groups. The [privacy and scoring tests](../next/api/tests/test_library_retrieval.py) use invented data. The [report check](../scripts/test_library_report.py) verifies the schema and the arithmetic.

The images, queries, descriptions, OCR, embeddings, identifiers and individual rankings remain private. Readers can inspect the method and check the published arithmetic. The private inputs are required to recreate these exact rankings. For an image comparison anyone can rerun, see [the four public diagrams](#vision-assisted-retrieval).

## Earlier checks on text, feedback and actions

On **December 17, 2026**, I replayed three checks against the [application code at 3978462](https://github.com/Kanchanedb/mindvault/tree/397846240146f31bc06d00d067c3d0168e190bc6/next/api/app). All inputs are fictional. The [dated results](../next/api/eval/results-2026-12-17.json) include the expected and measured counts, every shortlist, each question, the returned answer and its supporting excerpt.

| Question | Measured result | Inspect the inputs and scoring |
|---|---|---|
| Does feedback change a shortlist? | 17 of 18 relevant placements before feedback, 18 of 18 after | [Six replays](../next/api/eval/recommendation_quality.py) |
| Can Ask withhold a claim? | 8 supported answers and 5 correct abstentions in 13 cases | [Questions and source checks](../next/api/eval/ask_quality.py) |
| Does reusing a screenshot inflate the source count? | 4 reviews, 2 distinct sources, 0 quick Applied marks | [Action scenario](../next/api/eval/action_workflow.py) |

[Run the checks](#checks-you-can-run) · [Design decisions](design-decisions.md) · [Product journey](product-journey.md)

## Vision-assisted retrieval

**Can a visual clue recover a screenshot that text search misses?** On December 17, 2026, I imported four public illustrations under neutral filenames into a temporary library. I used Tesseract, local Qwen3-VL 4B and `nomic-embed-text`. For each query I checked whether the intended original ranked first. The text baseline includes the existing keyword and semantic search. Both modes saw the same saved text and metadata.

| Kind of query | Text alone | Original visual descriptions | Revised visual descriptions |
|---|---:|---:|---:|
| Printed words, such as “meal prep” | 3/4 | 4/4 | 4/4 |
| Diagram concept, such as “system architecture diagram” | 0/4 | 2/4 | 2/4 |
| Appearance, such as “arrows branching from a dark blue box” | 0/4 | 0/4 | 4/4 |
| **Correct first result** | **3/12** | **6/12** | **10/12** |

[Inspect the input images](../assets/) · [Run the comparison](../next/api/eval/vision_smoke.py) · [Original prompt and results](../next/api/eval/vision-smoke-2026-12-17-original.json) · [Revised prompt and results](../next/api/eval/vision-smoke-2026-12-17.json)

The first descriptions often omitted appearance. After seeing those misses I asked for distinctive objects, colors and spatial relationships. I kept the same 12 queries, then repeated the original prompt with the same checked embedding per query and reproduced the original rankings. **This is a development set.** The revised prompt has seen feedback from it. Each image appears in three searches. All ten successful targets matched visual words, so this run alone cannot establish a benefit from the visual vector.

Two concept searches returned nothing — “comparison chart of performance improvement” and “seven stage illustrated cooking example.” For “two rows of blue blocks,” the intended chart came first and an unrelated recipe illustration came second. Results on a larger, unseen collection and search latency remain open questions.

### Where the answer came from

I [replayed the saved OCR and descriptions](../next/api/eval/vision_answers.py) with live local embeddings and `llama3.2:3b`. The [three replies and their sources](../next/api/eval/vision-answers-2026-12-17.json) let you trace the retrieval and answer separately.

| Question | Retrieved original | What Ask returned |
|---|---|---|
| Which database appears in the system architecture diagram? | [Architecture](../assets/architecture.png), missed by text alone | “PostgreSQL 17 [1]” from OCR |
| What is the monthly cost in the system architecture diagram? | The same diagram | No supported cost. Original offered without a citation. |
| How many white squares are in the two rows of blue blocks? | [Feedback chart](../assets/evaluation-summary.png) | No count cited. The generated description claimed a white square in each row. Only the first row has one. |

A match gives Ask a candidate. Only saved text, notes or linked goals and projects can provide factual evidence. The [answer checks](../next/api/tests/test_visual_retrieval.py) also cover a conflicting time, uncited previews and the information passed to chat. The existing [13-question Ask suite](../next/api/eval/ask_quality.py) still returned eight supported answers and five abstentions on invented text.

### What the separate visual embedding added

The [paired benchmark](../next/api/eval/vision_retrieval.py) uses eight invented records with known descriptions. It isolates retrieval from image recognition. There are nine positive queries and three queries with no relevant screenshot. The [per-query report](../next/api/eval/vision-retrieval-2026-12-17.json) includes both rankings, target cosine values, removal checks and simulated chat tests.

| Mode | Text alone, first | With visual retrieval, first | Meaning of the result |
|---|---:|---:|---|
| Query embeddings unavailable | 3/9 | 6/9 | Stored words recover three literal descriptions |
| Live local embeddings | 3/9 | 7/9 | “monthly precipitation histogram” retrieves the rainfall chart by similarity |
| Fixed vectors in CI | 3/9 | 9/9 | Synonyms deliberately share vectors to test the ranking logic |

In the live run, all three text controls kept first place. No absent query returned a result. An invented wrong title appeared second behind the correct OCR hit. The 0.70 cutoff missed “microservices talking to each other” (0.5261) and “coastal beacon above rocks” (0.6683). Lowering it enough to recover the former would also accept an unrelated aircraft diagram query (0.5703). These data do not establish an optimal cutoff.

Review [the decision](case-study.md#27), [ranking rules](architecture.md#how-visual-clues-affect-ranking) or [repeat the checks](#checks-you-can-run).

## Did feedback improve the shortlist?

A branding example appeared among the first three suggestions for an engineering goal about AI agents. I wanted to know whether two ratings could promote a useful example without giving the rated items credit for their own feedback.

I held the candidate pool fixed and ran [the ranker](../next/api/app/recommendations.py) twice for each of three goals, once with examples linked to goals and once without. For each pair of shortlists, I compared the same three positions before and after a positive and a negative rating. Only the scoring step reads the relevance labels. The replay uses recorded cosine similarities from `nomic-embed-text`, so it runs offline.

![Six shortlists had 17 relevant placements out of 18 before feedback and 18 afterward.](../assets/evaluation-summary.png)

In the unlinked AI agents case, a tool-testing example displaced the branding example. **One additional relevant placement** is a useful regression check. The six shortlists share examples, and the labels reflect a fictional user's preferences. They cannot tell us how often real users would agree. The [ranking tests](../next/api/tests/test_recommendations.py) also check that undo restores the earlier order.

## What happens when the evidence is incomplete?

**What if the evidence itself is wrong?** In a [side-by-side test of OCR and vision](ocr-vision-verification.md), a blurred 35 became 95. Ask cited the erroneous number exactly. The experiment includes both synthetic images, a separate visual reading and results from offline answer verification.

One cookbook mentions both soup and dal. It gives a simmer time of 12 minutes for the soup alone. [Ask](../next/api/app/ask.py) returned the time with a citation for soup and declined to give a time for dal, including when the question was lowercase. The [fact verifier](../next/api/app/fact_verifier.py) checks which dish a fact belongs to. The [wrong-dish test](../next/api/tests/test_fact_verifier.py) isolates that decision.

The original scorer could count a timeout as a correct refusal because the error message contained “couldn't.” I changed the rule. Only the exact no-evidence reply with an empty source list counts as an abstention. A [timeout regression test](../next/api/tests/test_eval_ask.py) simulates a failed chat request and verifies that it fails the scoring rule. Service and verification failures have separate labels. A missing query embedding fails the run so keyword search alone cannot mask an outage.

**13 of 13 passed on the stricter rerun**, with zero service or verification failures. Eight answers matched the expected file, citation and terms in both the reply and its excerpt. Five questions required abstention. This check starts with invented text for five screenshots. It skips image recognition, reuses some questions in different wording and cannot estimate accuracy on a new library. Matching terms alone cannot establish that every part of an answer is true.

## Does a completed task count as a useful result?

In a temporary library, I marked a basil-growing experiment done. [The scheduled review](../next/api/app/briefing.py) remained due, and the review count stayed at zero. I then recorded a successful outcome and reused one source for a decision, draft and task, each with a partial outcome.

[Analytics](../next/api/app/analytics.py) counted four reviews, two distinct screenshots and zero quick Applied marks. Deleting one source cleared the saved question and answer while preserving the outcome. These scripted outcomes test counting and [state changes](../next/api/tests/test_actions.py). They say nothing about whether the suggestions improved someone's real project.

## Checks you can run

From the repository root, use Python 3.11 or newer. The first two commands after installation exercise the scoring rules and the offline ranking replay. They need no server or model.

```sh
cd next/api
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -p 'test_eval*.py' -v
.venv/bin/python -m eval.recommendation_quality
```

For the action, Ask and vision checks, start a **disposable** Docker container on a free loopback port. Stay in `next/api`. The [fixture helper](../next/api/eval/common.py) creates a new database per run and drops it on exit. It requires a dedicated test server with permission to create databases. The application library and its credentials are unnecessary.

```sh
docker run --rm -d --name mindvault-eval -p 127.0.0.1:55438:5432 \
  -e POSTGRES_PASSWORD=fixture-only pineconeteam/pg_pinecone:pg17
docker exec mindvault-eval pg_isready -h 127.0.0.1 -U postgres
```

Wait for `pg_isready` to report “accepting connections” before continuing. Repeat that command if PostgreSQL is still starting.

```sh
export MINDVAULT_EVAL_DATABASE_URL=postgresql://postgres:fixture-only@127.0.0.1:55438/postgres
.venv/bin/python -m eval.action_workflow
.venv/bin/python -m eval.vision_retrieval
.venv/bin/python -m eval.human_workflow
```

Ask additionally requires a local Ollama server at `127.0.0.1:11434`. With Ollama running, install the two models and run the questions.

```sh
ollama pull llama3.2:3b
ollama pull nomic-embed-text
.venv/bin/python -m eval.ask_quality
```

To repeat the embedding comparison and replay the three Ask questions against the recorded OCR and descriptions, keep the test database running.

```sh
.venv/bin/python -m eval.vision_retrieval --live
.venv/bin/python -m eval.vision_answers
```

To start from the four public PNGs, install Tesseract and [local vision](../next/README.md#local-vision). The smoke test uses temporary storage. Each run prints the prompt, extracted text, descriptions, model identifiers and rankings. Model outputs may vary. This comparison reports observations without enforcing a target score.

```sh
.venv/bin/python -m eval.vision_smoke --original-prompt
.venv/bin/python -m eval.vision_smoke
```

Stop the test container when finished, including after a failed check.

```sh
docker stop mindvault-eval
unset MINDVAULT_EVAL_DATABASE_URL
```

Each of the original three evaluations prints one JSON object with `expected`, `actual` and `passed`. A mismatch or setup failure returns a nonzero exit status. Compare the objects with the [three saved runs](../next/api/eval/results-2026-12-17.json). The run time will differ. For the broader test suite and web build, follow the [test instructions](../next/README.md#tests-and-build).

### Recorded environment

The December 17 run used Python 3.13.5, PostgreSQL 17.12, pg_pinecone 0.14.0, vector 1.0.0 and Ollama server 0.40.21. Model digest prefixes were `a80c4f17acd5` for `llama3.2:3b` and `0a109f422b47` for `nomic-embed-text`. Chat requests used temperature 0, seed 42 and an 8,192-token context. Tags can change over time. Compare model IDs with `ollama list` when investigating different results. Generated wording can vary across machines.

## How much work does the map do?

The [similarity query](../next/api/app/topics.py#L304-L323) considers each pair of indexed screenshots once. With ten times as many items, it considers about a hundred times as many pairs. I measured the SQL query and row fetch on December 17, 2026, using synthetic 768-dimensional vectors in groups of ten and a 0.62 cutoff.

| Indexed items | Pairs considered | Edges returned | Median of five warm runs |
|---:|---:|---:|---:|
| 100 | 4,950 | 450 | 24.28 ms |
| 1,000 | 499,500 | 4,500 | 1,072.30 ms |

[Raw timings](../next/api/eval/map-query-2026-12-17.json) include the initial run separately. The local Docker environment had 10 logical CPUs and 7.75 GiB of memory. Timings exclude data creation, embedding generation, graph construction and browser rendering. Different hardware and score distributions will change them.

Run `.venv/bin/python -m eval.map_query` from `next/api` with the [disposable test database](#checks-you-can-run) still running. The [benchmark](../next/api/eval/map_query.py) checks the edge count, with no time threshold. Before changing the query, compare a candidate optimization against the same edges to see if it drops a useful connection.

## What do OCR and vision each see?

On December 17, 2026 I ran both readers on the [same public diagram](../assets/capabilities.png). Tesseract extracted the labels “Save”, “Find”, “Check” and “Review” and their captions. Qwen3-VL 4B described a four-panel workflow and suggested topics including text extraction and source verification. The local embedding model produced a separate 768-dimensional vector for the description and topics.

I then passed just that generated context and its vector to Ask, leaving the screenshot text empty. Ask returned its missing-evidence message with no citations. This was a check of one diagram and the evidence selection code. It does not estimate vision accuracy, test the entire import workflow or extend the 13-question text evaluation.

The [two automated checks](../next/api/tests/test_vision_evidence.py) use invented inputs and run without a model. A visual hint alone produces a possible Recipes match. When the description says 45 minutes and the screenshot text says 15, only the 15-minute passage reaches the answer prompt.

To repeat the model check, install [local vision](../next/README.md#local-vision), Tesseract, the default embedding model and the [API dependencies](../next/README.md#first-time-setup). From `next/api`, run the following. It reads the public PNG directly and leaves your library untouched. Model wording may vary.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
from app import ask, services, vision

vision.UPLOAD_DIR = Path("../../assets").resolve()
image = "capabilities.png"
text, status = services.extract_text_with_status(vision.UPLOAD_DIR / image)
print(status, text)
context = vision.read_visual_context(image)
vector = vision.visual_vector(context)
print(context, len(vector or []))
sample = dict(original_name=image, extracted_text="", visual_context=context, visual_embedding=vector)
reply = ask.answer_from_library("What is pictured here?", [sample])
print(reply)
assert text and context["description"] and len(vector or []) == 768
assert reply == {"answer": ask.NO_EVIDENCE, "sources": []}
PY
```
