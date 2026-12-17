# What the checks show

On **December 17, 2026**, I replayed three checks against the [application code at 3978462](https://github.com/Kanchanedb/mindvault/tree/397846240146f31bc06d00d067c3d0168e190bc6/next/api/app). All inputs are fictional. The [dated results](../next/api/eval/results-2026-12-17.json) include the expected and measured counts, every shortlist, each question, the returned answer and its supporting excerpt.

| Question | Measured result | Inspect the inputs and scoring |
|---|---|---|
| Does feedback change a shortlist? | 17 of 18 relevant placements before feedback, 18 of 18 after | [Six replays](../next/api/eval/recommendation_quality.py) |
| Can Ask withhold a claim? | 8 supported answers and 5 correct abstentions in 13 cases | [Questions and source checks](../next/api/eval/ask_quality.py) |
| Does reusing a screenshot inflate the source count? | 4 reviews, 2 distinct sources, 0 quick Applied marks | [Action scenario](../next/api/eval/action_workflow.py) |

[Run the checks](#checks-you-can-run) · [Design decisions](design-decisions.md) · [Product journey](product-journey.md)

## Did feedback improve the shortlist?

A branding example appeared among the first three suggestions for an engineering goal about AI agents. I wanted to know whether two ratings could promote a useful example without giving the rated items credit for their own feedback.

I held the candidate pool fixed and ran [the ranker](../next/api/app/recommendations.py) twice for each of three goals, once with examples linked to goals and once without. For each pair of shortlists, I compared the same three positions before and after a positive and a negative rating. Only the scoring step reads the relevance labels. The replay uses recorded cosine similarities from `nomic-embed-text`, so it runs offline.

![Six shortlists had 17 relevant placements out of 18 before feedback and 18 afterward.](../assets/evaluation-summary.png)

In the unlinked AI agents case, a tool-testing example displaced the branding example. **One additional relevant placement** is a useful regression check. The six shortlists share examples, and the labels reflect a fictional user's preferences. They cannot tell us how often real users would agree. The [ranking tests](../next/api/tests/test_recommendations.py) also check that undo restores the earlier order.

## What happens when the evidence is incomplete?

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

For the action and Ask checks, start a **disposable** Docker container on a free loopback port. Stay in `next/api`. The [fixture helper](../next/api/eval/common.py) creates a new database per run and drops it on exit. It requires a dedicated test server with permission to create databases. The application library and its credentials are unnecessary.

```sh
docker run --rm -d --name mindvault-eval -p 127.0.0.1:55438:5432 \
  -e POSTGRES_PASSWORD=fixture-only pineconeteam/pg_pinecone:pg17
docker exec mindvault-eval pg_isready -h 127.0.0.1 -U postgres
```

Wait for `pg_isready` to report “accepting connections” before continuing. Repeat that command if PostgreSQL is still starting.

```sh
export MINDVAULT_EVAL_DATABASE_URL=postgresql://postgres:fixture-only@127.0.0.1:55438/postgres
.venv/bin/python -m eval.action_workflow
```

Ask additionally requires a local Ollama server at `127.0.0.1:11434`. With Ollama running, install the two models and run the questions.

```sh
ollama pull llama3.2:3b
ollama pull nomic-embed-text
.venv/bin/python -m eval.ask_quality
```

Stop the test container when finished, including after a failed check.

```sh
docker stop mindvault-eval
unset MINDVAULT_EVAL_DATABASE_URL
```

Each evaluation prints one JSON object with `expected`, `actual` and `passed`. A mismatch or setup failure returns a nonzero exit status. Compare the objects with the [three saved runs](../next/api/eval/results-2026-12-17.json). The run time will differ. For the broader test suite and web build, follow the [test instructions](../next/README.md#tests-and-build).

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
