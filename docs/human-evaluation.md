# Would I find it using my own words?

**Status — Ready for collection.** One library owner, 12 planned searches. Human results are pending.

The [ranking replay](evaluation-results.md#ranking-replay) put all 159 targets in the top five after tuning. Its appearance prompts came from the same model family used to describe the screenshots. Its text probes drew on saved content. The owner may remember different words or accept several originals. This pilot tests that narrower question on a familiar library.

[Decision 30](case-study.md#30) · [Collection interface](../next/web/src/HumanEvaluation.jsx) · [Saved state](../next/api/app/human_evaluation.py) · [Paired scorer](../next/api/app/evaluation_ranking.py)

## Collect without showing results

1. Open **Search evaluation** in the signed-in app footer, or add `#evaluation` to the app's home URL. Start from memory. Write 12 distinct searches for things you believe you saved. Use the wording you would actually type. Avoid browsing the library, trying searches, copying old probes or asking a model to suggest wording. There are no example queries or required categories.
2. Save each phrase once. You can pause after any save. Only after all 12 are sealed does the pilot show the originals. Keep the library unchanged until scoring finishes.
3. For each phrase, mark **every** screenshot that would satisfy the original intent. The gallery uses the same ID order for every phrase. It shows the images without search scores, filenames, extracted text panels or generated descriptions. Use **I can’t identify it** if you cannot reliably identify an original. Saved selections are final. A change to the set of originals requires confirming a fresh labeling pass with the same locked wording.
4. Choose **Compare rankings** after all 12 decisions. The app checks the local embedding model and compares the two orders on a single read-only database snapshot. If scoring fails, retry with the same locked inputs. The completed pilot displays totals and prevents another scoring attempt.

The interface separates collection from evaluation. It cannot enforce how someone wrote a phrase outside the app. The writer also judges the matches. This is a single-owner pilot, with no claim about other people or libraries.

## Decide what counts before collecting

For each query, the best rank of **any** accepted original counts once. Compare the order [before decision 29](https://github.com/Kanchanedb/mindvault/commit/8d675bad60a97f1533616577c691e31a4ff0d92b) with the [revised order](https://github.com/Kanchanedb/mindvault/commit/b73596e252afdf093d3a019b7f75e112cbe11b6e). For a judged query, both orders share the normalized wording, a local vector and the same keyword, text-vector and visual candidates within each path. Library draws up to twice the library size per pool with a minimum of ten. Ask draws ten per pool. Score the first five positions on each path separately.

| Measure | Interpretation |
|---|---|
| First result, primary | How often would the first screenshot work? Report each count out of 12. |
| Top five | How often would any of the first five work? |
| Mean reciprocal rank at five | Give 1 for first, ½ for second through ⅕ for fifth and zero otherwise. Average across all 12. |
| Improved, tied, regressed | Compare positions 1–5 with all other outcomes tied below fifth. Report losses alongside gains. |
| Top-five overlap | Count hits in both paths, Library only, Ask only and neither, for each ranking. Equal totals can hide different failures. |

Keep unidentified searches in the denominator with zero credit for both orders and state their count separately. They are unjudged cases. They cannot establish a retrieval failure. A single search changes a hit rate by 8.3 percentage points, so report counts and avoid broad accuracy claims.

This compares hybrid retrieval at two candidate limits. It excludes special topic and question routing, user filters, answer generation and citation quality. Keep this pilot separate from the 159 development probes. If its misses guide another ranking change, collect a fresh set before making another claim about generalization.

## What stays private

The signed-in app stores the pilot in the ignored local file `.mindvault-next/evaluation/pilot.json` with owner-only permissions. It contains the phrases, selected IDs, progress and final aggregates. It persists across restarts. The app sends judged search text to local Ollama for embeddings during scoring. The comparison neither requests a chat answer nor reanalyzes any image. No automatic publishing occurs. Only aggregate counts, scores, protocol and limitations belong in the public record.

## Verify the setup

Run the [disposable database checks](evaluation-results.md#checks-you-can-run), including `python -m eval.human_workflow`. The [synthetic workflow](../next/api/eval/human_workflow.py) uses a temporary pilot file, eight invented records, deterministic vectors and 12 invented searches. It checks the full sequence, multiple acceptable originals, three unidentified cases, aggregate scoring and resume. The [collection tests](../next/api/tests/test_human_evaluation.py) exercise stale tabs, early scoring, a changed library and retry. The [ranker tests](../next/api/tests/test_evaluation_ranking.py) exercise wins, regressions, different misses and local model restrictions. The [interface tests](../next/web/tests/human-evaluation.test.mjs) check what the owner sees at each step.

Passing these tests establishes that the workflow runs. Only a completed human pilot can answer the question at the top of this page.
