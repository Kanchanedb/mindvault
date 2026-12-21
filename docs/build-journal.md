# MindVault build journal

[Engineering decisions and tests](case-study.md) · [Run the evaluations](evaluation-results.md) · [Recent checks](https://github.com/Kanchanedb/mindvault/actions/workflows/evidence.yml)

The public repository started with a [curated snapshot](https://github.com/Kanchanedb/mindvault/commit/397846240146f31bc06d00d067c3d0168e190bc6). Earlier entries below are retrospective notes. Dates describe the work. Commit links identify when the public examples became available.

## December 17, 2026

### Write the searches before seeing the pictures

The replay was useful for finding bugs. I used those same searches to adjust the ranking, so a perfect top-five score leaves a question open. Would I retrieve the right screenshot using the words I remember?

The [new pilot](case-study.md#30) saves 12 searches before showing any originals. I can mark more than one acceptable image without seeing the rankings. The [synthetic run](human-evaluation.md#verify-the-setup) passed. The first human comparison is still pending.

### Two identical scores hid different misses

I traced the [regression after the rescan](case-study.md#28). Ask and Library each missed two targets in their top five, but only one miss was shared. I tried giving Ask more candidates. That swapped one miss for another. The [ranking change](case-study.md#29) keeps the existing candidate limits and gives more weight to agreement across search methods.

On the [reconstructed replay](evaluation-results.md#ranking-replay), all 159 targets reached the top five. Eight still ranked below first. The next check needs independently written queries and visually similar distractors.

### What changed after scanning the whole library?

I [replayed 159 searches](case-study.md#28) while taking visual coverage from five screenshots to all 80. The intended original moved up on 29 searches and down on one. That single regression was instructive. The original led both text rankings, yet another image gained enough visual support to pass it.

The [paired results](evaluation-results.md#full-library-retrieval-check) separate appearance from text queries and count losses alongside gains. The inputs stayed on the Mac. The next ranking experiment should check when a visual match ought to outweigh agreement between the two text rankings.

### Searching by what I remember seeing

I could ask MindVault to describe a screenshot, but I could only find it through its text or a saved label. I added [visual retrieval](case-study.md#27) and tested the same 12 queries on four public images. The first version missed every visual-detail query. Asking the model for objects, colors and layout recovered all four on this set, including “arrows branching from a dark blue box.”

One description got a chart count wrong. [The live answer replay](evaluation-results.md#vision-assisted-retrieval) shows how a useful search clue can stay out of a citation. The next check needs unseen diagrams, similar distractors and questions written by someone else.

### What can an image tell us?

I revisited [the decision to add vision after OCR](case-study.md#16). On the same [public diagram](../assets/capabilities.png), OCR recovered the words while the image model recognized a four-panel workflow. A [new test](../next/api/tests/test_vision_evidence.py) checks that an invented time in a visual description stays out of the answer even when the description helps categorize the screenshot. [See the result and limits](evaluation-results.md#what-do-ocr-and-vision-each-see).

### A failed request can look like a safe answer

The old scorer accepted a refusal if the answer had no sources and contained words such as “enough”. A timeout could satisfy both conditions. The [new scorer and its regression tests](case-study.md#26) require an explicit missing-evidence response. In the [recorded rerun](https://github.com/Kanchanedb/mindvault/blob/184616cdccb8f800bbfd37e62e1ea6e531c3d40f/next/api/eval/results-2026-12-17.json), eight questions got supported answers and five had genuine abstentions. None failed because a service was unavailable.

The [evaluation change](https://github.com/Kanchanedb/mindvault/commit/184616cdccb8f800bbfd37e62e1ea6e531c3d40f) also publishes a ranking replay and a temporary-database action scenario. How often does the answer survive if the test begins with an image instead of clean text?

### One thing to review

A list of suggestions made it easy to miss a scheduled review. Home now shows one item at a time and a count. A due review takes the first slot. The [three rendering checks](https://github.com/Kanchanedb/mindvault/commit/8c95e1ab58fc0f40c8400d8ffa53deee4ff67007) cover this order, two ordinary suggestions and an empty library. [Inspect the decision](case-study.md#25). Whether people complete more reviews is still open.

### A map you can try without a library

The [standalone map](https://github.com/Kanchanedb/mindvault/commit/f2cf78695ea3d0830f66290adda6457e834a5195) uses the same React component as the app. Its graph comes from the Python grouping function with four synthetic inputs. [Try the demo](../demo/README.md). Selecting Survey methods and raising the cutoff changes two connections to one, while both highlights stay available.

**Where the map slows down.** For [ordinary search](architecture.md#how-embeddings-work), PostgreSQL can use a local `pg_pinecone` index to find text embeddings close to one query. The [map query](../next/api/app/topics.py#L304-L311) compares pairs of stored pgvector embeddings. With 1,000 fictional items it considers 499,500 pairs. [The benchmark](evaluation-results.md#how-much-work-does-the-map-do) separates query time from the work of drawing the map. The next comparison should check both speed and missed edges.

## December 15, 2026

**From finding to doing.** A useful answer needed to survive a handoff to an action. [Original citation numbers](case-study.md#23) now survive the handoff. [Completion and outcome](case-study.md#24) are separate. The database check demonstrates why this matters. Four reviews reuse two sources and create zero quick Applied marks.

**When to leave a rule alone.** An automatic change based on a handful of labels can create more work than it saves. [Threshold replay](case-study.md#20) keeps the default for small samples and ties. [Category discovery](case-study.md#21) also checks that copies alone cannot create a new idea.

## December 13, 2026

**A duplicate can hide an example.** Two people captured one slide. Both versions belonged in the library, but showing them as separate highlights displaced a useful example. [Grouping by text and similarity](case-study.md#08) keeps the originals and gives the distinct example its own place. [Exact goal filtering](case-study.md#06) also separates explicit links from more speculative matches.

## How to add an entry

Append a stable number to the [case study](case-study.md) and put a dated entry at the top here. Include the problem, an alternative, the chosen trade-off, code, a focused test, a measured result and an open question. Use fictional examples. For numerical claims, publish inputs and a new dated result alongside the previous one. Keep links to historical claims pinned to the measured revision.

Run `python scripts/check_evidence.py` from the project root and inspect the [automated checks](../.github/workflows/evidence.yml). They test the API, recommendation replay, action scenario, grouping fixture, Home rendering, builds and documentation. Rerun live Ask separately on the documented models. Before sharing a post, open its evidence link signed out and check that it supports the exact wording.
