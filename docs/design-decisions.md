# Design decisions

Imagine saving a rice recipe on your phone, searching for it a week later, and trying it on Sunday. Six choices shape what MindVault does along the way.

## Keep one library on the Mac

The phone opens the same library as the desktop over local HTTPS. The Mac stores the original image on disk and its extracted text, notes and embeddings in PostgreSQL. By default, the app calls Ollama on the Mac for model inference.

This avoids syncing two copies of the library. The trade-off is availability. The phone needs a connection to the Mac, and a complete backup needs both the image files and the database.

See the [network launcher](../next/scripts/run-local-network.sh), [import handler](../next/api/app/main.py) and [service defaults](../next/api/app/config.py).

## Give image analysis a different job from OCR

OCR can read “Simmer for 15 min” while missing what the photo shows. I added optional local image analysis to help organize screenshots with little readable text. A picture of a bowl of rice can suggest Recipes and help the cook find it again. It cannot establish the simmer time.

Appending generated descriptions to the OCR field would allow a visual guess to appear as quoted text. I kept the [two representations separate](architecture.md#where-vision-enters-the-pipeline). This limits what Ask can answer from a picture alone. It also lets the owner remove the visual analysis without losing the original text or notes.

[See the conflicting-time test](../next/api/tests/test_vision_evidence.py) and [the filing rules](case-study.md#16).

## Search by words and meaning

You might remember the word “simmer” or just the idea of a quick dinner. [Hybrid search](../next/api/app/services.py) ranks keyword and semantic matches separately, then combines their positions. That lets a title or tag contribute even when the screenshot uses different words.

I kept [both search paths in PostgreSQL](architecture.md#how-embeddings-work) so the Mac can search the library without a hosted vector database. Ollama runs `nomic-embed-text` to turn the recipe and note into one embedding. PostgreSQL stores it in a pgvector column with a local `pg_pinecone` cosine index. If Ollama is offline, a new query can still match “simmer” by keyword.

For [vision-assisted retrieval](case-study.md#27), I added one more ranking for analyzed images. It uses words in generated descriptions, topics and titles, plus similarity to a separate description embedding. A match for every indexed query term takes priority even when there is no visual candidate. [The ranking replay](case-study.md#29) shows why this matters.

The [paired checks](evaluation-results.md#vision-assisted-retrieval) show what this costs. A paraphrase can miss a relevant image. A plausible but incorrect generated title can bring an unrelated screenshot into second place.

## Make each answer traceable

“How long should the rice simmer?” calls for a passage with a time. “Why did I save this?” calls for your own note. [Ask](../next/api/app/ask.py) keeps those sources distinct. It checks proposed quotations against [the text supplied to the model](../next/api/app/grounding.py) and links each accepted answer to its source.

The app can decline to answer if the evidence is missing. Even a matching quotation can contain an OCR error, so you can open the original image to check the number.

## Separate reminders from commitments

You snooze a recipe suggestion but already scheduled a Sunday review. The [daily briefing](../next/api/app/briefing.py) fetches due reviews separately from ranked suggestions. Snoozing the suggestion leaves the review date intact.

That means the same screenshot can still appear in a scheduled review. To move the review, change the date in [Actions](../next/web/src/Actions.jsx).

## Record completion and outcome separately

You can mark the cooking experiment done before you taste the rice. The [action workflow](../next/api/app/actions.py) keeps the review date and moves the experiment to **Awaiting review**. Once you know the result, you can record it and choose whether a clear success or failure should influence suggestions.

That extra step lets the app distinguish trying an idea from finding it useful. If you skip the review, the outcome stays unknown.

## Beyond the recipe

- [Collapse repeated captures](case-study.md#08). Semantic similarity can find pictures of the same slide and examples on the same subject. A second check on wording helps distinguish the two. Every original remains accessible.
- [Keep thresholds stable](case-study.md#20). A single correction can be noisy. Replaying prior decisions makes the cost of tightening the rule visible.
- [Require independent support](case-study.md#21). A viewer may save four copies of a single slide. Counting them as four examples could invent a category.
- [Show one item on Home](case-study.md#25). A due review appears before ranked ideas. Readers see fewer suggestions at once, and the counter shows how many remain.
- [Treat a timeout as an error](case-study.md#26). A missing citation alone cannot tell us why the system withheld an answer.
