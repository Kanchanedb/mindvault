# MindVault engineering case study

A second photo of a useful slide shouldn't push a different idea out of view. A real cooking time can still answer the wrong question. And finishing an experiment says little about its outcome. These are three ways a screenshot library can look successful while giving the wrong impression.

[Test searches written from memory](#30) · [Investigate three search failures](#29) · [Check a full-library rescan](#28) · [Find a diagram by appearance](#27) · [Group a duplicate](#08) · [Check a citation](#10) · [Review an outcome](#24) · [Catch a scoring error](#26)

**December 17, 2026** · [Build journal](build-journal.md) · [Repeat the evaluations](evaluation-results.md#checks-you-can-run) · [Run the tests](../next/README.md#tests-and-build)

Each entry connects a design choice to the implementation and an assertion a reader can inspect. The examples include controlled tests and one aggregate comparison on a private library. Their numbering stays stable as the project changes.

**Capture and retrieval**

[01 Browse](#01) · [02 OCR](#02) · [03 Ranking](#03) · [04 Phone](#04) · [05 Import](#05) · [06 Goals](#06) · [07 Review](#07)

**Relationships and answers**

[08 Map](#08) · [09 Evidence](#09) · [10 Citations](#10) · [11 Search](#11) · [12 Ratings](#12) · [13 Preview](#13)

**Filing and review**

[14 Refiling](#14) · [15 Rules](#15) · [16 Vision](#16) · [17 Merges](#17) · [18 Drafts](#18) · [19 Defaults](#19) · [20 Thresholds](#20) · [21 Discovery](#21)

**Actions and verification**

[22 Guide](#22) · [23 Actions](#23) · [24 Outcomes](#24) · [25 Home](#25) · [26 Scoring](#26) · [27 Vision-assisted retrieval](#27) · [28 Full-library evaluation](#28) · [29 Ranking fixes](#29) · [30 Human searches](#30)

## 01

**Why keep a library instead of a photo roll?**

A saved image is only useful if I can find it again. Page through a searchable collection and show its full size, even when a phone displays only part of it.

[Implementation](../next/api/app/main.py#L505-L552) · [Test](../next/api/tests/test_library.py#L8-L26)

**Result** With 55 simulated saves, page two returns 24 entries and reports three pages.

## 02

**What if OCR misreads the image?**

Keep the original alongside extracted text. It costs disk space, but a reader can check a number against its source. Later, [image analysis](#16) described what OCR missed and [visual retrieval](#27) made those descriptions searchable.

[Implementation](../next/api/app/main.py#L608-L649) · [Test](../next/api/tests/test_imports.py#L28-L39)

**Result** The test saves a PNG and requests its embedding. It simulates OCR, so it says nothing about recognition accuracy.

## 03

**What if I forget the wording?**

Combine keyword and semantic rankings in one local library. [Ollama runs nomic-embed-text](../next/api/app/services.py#L45-L67) to embed the screenshot text and note together. PostgreSQL stores each embedding in a pgvector column. A [local pg_pinecone index](../next/api/app/database.py#L374-L383) supports cosine similarity search on that column.

In the early ranking, a semantic hit could outrank a match for every word. [Decision 29](#29) revisits this rule.

[Implementation](../next/api/app/services.py) · [Test](../next/api/tests/test_services.py#L13-L50)

**Result** A semantic candidate survives alongside both keyword matches in the controlled ranking.

## 04

**Why use one library across two devices?**

The Mac hosts the library and issues a signed session over HTTPS. This avoids syncing copies but requires a reachable Mac. See the [phone setup](../next/README.md#first-time-setup).

[Implementation](../next/api/app/main.py#L214-L237) · [Test](../next/api/tests/test_auth.py#L40-L62)

**Result** The tests reject an altered session and check Secure, HttpOnly and SameSite=Strict on the login cookie. Physical iPhone access is a separate check.

## 05

**What did an import actually save?**

Validate uploads and count skipped files. A single success banner could conceal an incomplete archive.

[Implementation](../next/api/app/main.py#L651-L701) · [Test](../next/api/tests/test_imports.py#L41-L57)

**Result** One image is accepted. A text file and an unsafe path are skipped. A false PNG signature is rejected separately.

## 06

**What does a goal filter promise?**

Keep a category, an explicit goal link and a related search separate. Apply filters before pagination so a count describes the results a reader can see.

[Implementation](../next/api/app/main.py#L505-L565) · [Test](../next/api/tests/test_topic_search.py#L162-L178)

**Result** The fixture returns 26 items in the category, two on its second page and one explicitly linked item.

## 07

**Is a category choice a complete review?**

Track category decisions separately from full reviews. This asks for another user action but avoids claiming the user checked the entire record.

[Implementation](../next/api/app/analytics.py) · [Test](../next/api/tests/test_analytics.py#L59-L67)

**Result** The fixture reports two assigned items and only one reviewed item.

## 08

**Why did two slides crowd out a useful example?**

Use both wording and similarity to group repeat captures. Keep each version accessible. Drawing every edge at once would obscure the relationships, so [the map](../next/web/src/LibraryMap.jsx#L156-L169) reveals connections on selection.

[Implementation](../next/api/app/topics.py#L63-L115) · [Test](../next/api/tests/test_topics.py#L16-L36)

**Result** Three related captures yield two distinct highlights. A fourth unindexed item stays separate. [Try the map](https://kanchan-mohitey.kanchan-mohitey.chatgpt.site/build-in-public/mindvault/map/) with preset scores. At 0.80 only the repeat remains connected to Survey methods.

## 09

**How can someone audit a change later?**

Give each decision a permanent number, link its code and test, and check those links on every push. Historical releases can still be inspected if the implementation moves.

[Implementation](../scripts/check_evidence.py) · [Test](../scripts/test_evidence.py)

**Result** A missing file, a dangling section, a line past the end of a file and a missing result each fail the checker.

## 10

**What stops a true number answering the wrong question?**

Check that the passage belongs to the requested dish and preserve its source number. Withholding a plausible answer can be more useful than supplying the wrong time.

[Implementation](../next/api/app/fact_verifier.py) · [Test](../next/api/tests/test_fact_verifier.py#L12-L24)

**Result** The 12-minute instruction passes for soup and fails for dal. In a [second test](../next/api/tests/test_ask.py#L20-L35), only the cookbook is cited, even though a writing worksheet ranked first.

## 11

**Should a dismissed suggestion disappear from search?**

Keep the discovery list separate from recommendations. Respect snoozes in the feed while leaving related saved items searchable.

[Implementation](../next/api/app/topic_search.py) · [Test](../next/api/tests/test_topic_search.py#L145-L160)

**Result** The suggestion list is empty while three matching items are still available in the library.

## 12

**Does feedback change the shortlist?**

Allow a rating to reorder eligible neighbors without admitting unrelated screenshots. Keep an undo path because preferences change.

[Implementation](../next/api/app/recommendations.py) · [Test](../next/api/tests/test_recommendations.py#L119-L140)

**Result** A useful rating reverses the first two items and undo restores their order. The [controlled replay](evaluation-results.md) gains one relevant placement out of 18.

## 13

**What counts as looking at the original?**

Open a full preview on demand and let the owner pause tracking. Recording an open provides a weak signal about interest, never proof of usefulness.

[Implementation](../next/web/src/App.jsx#L95-L129) · [Test](../next/api/tests/test_activity.py#L52-L64)

**Result** The activity test records two opens across three attempts with the middle one paused. It does not test phone readability.

## 14

**Can a new category safely refile old captures?**

Preview prior matches and recheck them when committing a bulk change. Another tab may have already changed the screenshot.

[Implementation](../next/api/app/category_matching.py) · [Test](../next/api/tests/test_categories.py#L149-L158)

**Result** Missing, weakened or changed matches return a conflict and leave the screenshots unchanged.

## 15

**Who decides what a category means?**

Use the saved profile, even when it has the same name as a built-in category. Clearing a keyword can reduce recall, but preserves the owner's intent.

[Implementation](../next/api/app/category_matching.py) · [Test](../next/api/tests/test_categories.py#L100-L105)

**Result** A Food & Recipes profile with only “salad” matches that term. Removing it clears the match.

## 16

**How does MindVault understand a screenshot beyond its words?**

I added optional Qwen3-VL image analysis after OCR. It reads the pixels and suggests a description, topics and possible titles. Descriptions and topics help with filing. I later made [visual clues directly searchable](#27). In both versions, [Ask keeps generated visual claims out of its sources](architecture.md#where-vision-enters-the-pipeline).

[Implementation](../next/api/app/vision.py) · [Test](../next/api/tests/test_vision.py#L62-L67)

**Result** A response trying to overwrite text is rejected. In the [rice example](../next/api/tests/test_vision_evidence.py), the visual hint suggests Recipes but cannot answer a question about cooking time. [See the local model check](evaluation-results.md#what-do-ocr-and-vision-each-see).

## 17

**How do I catch a stale merge?**

Preview how a merge affects assignments and conflicts. Fingerprint that state so a later edit invalidates the old preview.

[Implementation](../next/api/app/category_management.py) · [Test](../next/api/tests/test_category_management.py#L16-L28)

**Result** Two assignments would move, with one conflict. Changing a review state changes the fingerprint.

## 18

**Should an AI suggestion change the rules immediately?**

Offer keywords as an editable draft. When the model is offline, use recurring words or allow manual entry. This adds a confirmation step.

[Implementation](../next/api/app/category_enrichment.py) · [Test](../next/api/tests/test_category_management.py#L45-L67)

**Result** The saved request keeps “soil”. The draft contains “seeds” and “potting mix”. Offline, “basil” survives while a one-off term is dropped.

## 19

**Can I turn automatic filing off?**

Use one switch per category. [Starter categories](../next/README.md#auto-file) start off and new custom categories start on. Preserve explicit preferences on later edits.

[Implementation](../next/api/app/main.py#L315-L371) · [Test](../next/api/tests/test_categories.py#L120-L146)

**Result** Creating a custom category defaults to on, an explicit off is respected and a later edit preserves it.

## 20

**When should a threshold stay put?**

Replay reviewed examples before adjusting a threshold. Keep the default when there is too little evidence or a tie. A stricter rule can miss useful matches.

[Implementation](../next/api/app/category_confidence.py) · [Test](../next/api/tests/test_category_intelligence.py#L19-L38)

**Result** Small samples retain the standard rule. With a constructed error, stricter settings reduce incorrect assignments from one to zero. Removing that example restores the default.

## 21

**Do repeated slides justify a new category?**

Require support across distinct examples before proposing a topic. This delays suggestions for small collections but limits noise from copies.

[Implementation](../next/api/app/category_discovery.py) · [Test](../next/api/tests/test_category_intelligence.py#L89-L132)

**Result** Four distinct examples produce one proposal even when reordered. Repeats alone do not qualify.

## 22

**How much history belongs inside the app?**

Use a seven-step illustrated [walkthrough](product-journey.md) for the basic task and this longer record for engineering questions. Keep personal search results out of the download.

[Implementation](../next/api/app/evolution.py) · [Test](../next/api/tests/test_evolution.py#L8-L41)

**Result** The guide tests check chapter order, required fields, the download target and illustration links.

## 23

**What happens to citations when an answer becomes an action?**

Carry original citation numbers into the saved action. Renumbering would break the reader’s path back to the answer.

[Implementation](../next/api/app/actions.py) · [Test](../next/api/tests/test_actions.py#L35-L43)

**Result** An answer citing sources 2 and 5 keeps both numbers. Renumbered, missing or duplicated citations fail validation.

## 24

**Did finishing the task mean it helped?**

Save completion separately from the outcome and keep the review date. [Scheduled reviews](../next/api/app/briefing.py#L231-L234) are independent of recommendation ranking.

[Implementation](../next/api/app/actions.py) · [Test](../next/api/tests/test_actions.py#L77-L94)

**Result** Completion preserves the date. The [workflow check](evaluation-results.md) counts four reviews from two sources and zero quick Applied marks. A reviewed action can still have a negative outcome.

## 25

**Why show one item on Home?**

Place a due review ahead of suggestions and show a single card with a count. This trades glanceable breadth for a clearer first action.

[Implementation](../next/web/src/DailyBriefing.jsx#L44-L123) · [Test](../next/web/tests/home.test.mjs)

**Result** With one due review and two ideas, the rendered view says 1 of 3 and shows only the review. An empty library offers an import. Engagement remains unmeasured.

## 26

**Can a timeout look like a correct refusal?**

A loose text check gave credit for a service error. Require the exact no-evidence answer and no sources. Distinguish missing evidence, verification failures and outages in the score.

[Implementation](../next/api/eval/ask_quality.py#L89-L118) · [Test](../next/api/tests/test_eval_ask.py#L11-L28)

**Result** The simulated timeout now fails the scoring rule. The [live rerun](evaluation-results.md#what-happens-when-the-evidence-is-incomplete) on invented text produced eight supported answers, five genuine abstentions and no failures.

## 27

**Can I find a diagram by appearance and still trust the citation?**

I remembered the arrows and blue box in the [architecture diagram](../assets/architecture.png). OCR had captured labels, but it had no words for those shapes. I made the stored visual description searchable alongside the text. Library labels visual matches. Ask can retrieve an original that way, then needs a passage to support a factual reply.

[Implementation](../next/api/app/visual_retrieval.py) · [Test](../next/api/tests/test_visual_retrieval.py) · [Ask boundary](../next/api/app/main.py#L872-L885) · [UI test](../next/web/tests/visual-retrieval.test.mjs)

**Result** On [12 searches over four public images](evaluation-results.md#vision-assisted-retrieval), the correct image ranked first 3 times with text alone, 6 with the original descriptions and 10 after asking for objects, colors and layout. I revised the prompt after seeing the first results, so this is a development check. Two concept searches still failed.

The strongest reason to keep the two sources separate came from a mistake. The model described a white square in each row of the [feedback chart](../assets/evaluation-summary.png). Only the first row has one. In a [live Ask replay](../next/api/eval/vision-answers-2026-12-17.json), Ask offered the chart without citing a count. For the architecture question it found the image and cited “PostgreSQL 17” from OCR.

## 28

**Does visual retrieval still help when every screenshot has a description?**

The [first trial](#27) used four public illustrations. In a library of 80 originals, a new description can help locate the right screenshot or make a competitor look more relevant. I froze 80 appearance queries and 79 text queries before refreshing the library. I compared the same targets with the same search code and query vectors as visual coverage went from 5 to 80.

[Implementation](../next/api/eval/library_probes.py) · [Test](../next/api/tests/test_library_retrieval.py) · [Scoring](../next/api/eval/library_retrieval.py) · [Aggregate results](../next/api/eval/library-retrieval-2026-12-17.json)

**Result** The intended screenshot ranked first in 141 of 159 searches, up from 120. It appeared in the top five in 157, up from 148. One target fell from first to third when a competing image gained both word and similarity matches. [The breakdown](evaluation-results.md#full-library-retrieval-check) also shows why three new first-place hits had no direct visual match.

The appearance queries came from the same local model that later described the images, using a separate prompt. A follow-up should collect queries independently and check whether people would accept more than one result. Only aggregate counts and scores are public.

## 29

**How could two search paths score 157 out of 159 and miss different screenshots?**

I reconstructed the searches from [the library rescan](#28) and compared the target for each query. Ask and Library shared one text miss. Their other misses involved different images because Ask builds a smaller candidate list. A separate target had slipped from first to third despite leading both text rankings.

I gave all-term text matches consistent priority and protected agreement between both text rankings and the visual words. A multiword visual match can also move ahead of partial matches when a keyword hit or visual similarity supports it. A generated guess can still be wrong, so these signals only affect retrieval.

[Implementation](../next/api/app/visual_retrieval.py) · [Text ranking](../next/api/app/services.py#L124-L165) · [Test](../next/api/tests/test_ranking_replay.py) · [Aggregate results](../next/api/eval/ranking-replay-2026-12-17.json)

**Result** On the [159-query replay](evaluation-results.md#ranking-replay), both paths put 151 targets first, up from 141. All 159 reached the top five. The regression returned to first place. Eight targets still ranked below first. The reconstructed baseline matched the published metrics, but the original private query files had been deleted. These are development results on one library.

## 30

**Would the ranking fix help if I searched from memory?**

The previous replay tested the same searches that helped me fix the ranking. I wanted to separate what I remember from what the model wrote about a screenshot. The pilot locks 12 searches before showing the first image. I can then mark several acceptable originals per search in an unranked gallery. Both rankings use the same candidates within each path.

[Implementation](../next/api/app/human_evaluation.py) · [Scorer](../next/api/app/evaluation_ranking.py) · [Test](../next/api/tests/test_human_evaluation.py) · [Ranking checks](../next/api/tests/test_evaluation_ranking.py) · [Protocol and limits](human-evaluation.md)

**Result** The [synthetic workflow](../next/api/eval/human_workflow.py) passed with 12 invented searches over eight records. It kept three unidentified searches visible in the totals. [Human results are pending](evaluation-results.md#independently-written-searches). A single owner can test the wording they actually use. A broader claim would require other people and libraries.
