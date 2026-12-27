# MindVault

**Find a screenshot by what you remember. Check the answer against the original. Keep track of what worked.**

MindVault turns screenshots into a searchable library on your Mac. You can open the same library in iPhone Safari on your home Wi-Fi. It reads the words in each new screenshot with OCR. Turn on [local vision](next/README.md#local-vision) and it also analyzes the image itself, including diagrams, posters and photos. By default, processing runs locally.

[Get started](next/README.md#first-time-setup) · [Product journey](docs/product-journey.md) · [Architecture](docs/architecture.md) · [Design decisions](docs/design-decisions.md) · [Evaluation results](docs/evaluation-results.md)

## Explore the engineering case study

[Try the interactive map](https://kanchan-mohitey.kanchan-mohitey.chatgpt.site/build-in-public/mindvault/map/) · [Follow the build journal](docs/build-journal.md) · [Browse all decisions and tests](docs/case-study.md) · [Check the latest run](https://github.com/Kanchanedb/mindvault/actions/workflows/evidence.yml)

| Start with a claim | Follow the decision, code and test | Check the outcome |
|---|---|---|
| Can a citation repeat a misread number? | [Compare the clear and blurred recipe](docs/ocr-vision-verification.md) | [35 minutes became 95 in OCR and Ask](next/api/eval/ocr-vision-soup.json) |
| Would the ranking fix help with searches written from memory? | [Collect the wording before showing any images](docs/case-study.md#30) | [Workflow verified, human results pending](docs/human-evaluation.md) |
| Can two searches get the same score and miss different pictures? | [Investigate a ranking regression](docs/case-study.md#29) | [141 → 151 first-place hits on a 159-query replay](docs/evaluation-results.md#ranking-replay) |
| Does analyzing the whole library improve search? | [One rescan, 159 fixed searches](docs/case-study.md#28) | [120 → 141 correct first results, including one regression](docs/evaluation-results.md#full-library-retrieval-check) |
| Remember the diagram but none of its words? | [Vision-assisted retrieval and the citation boundary](docs/case-study.md#27) | [3 → 6 → 10 correct first results on 12 searches](docs/evaluation-results.md#vision-assisted-retrieval) |
| A picture can suggest a category even if its text is missing | [How OCR and vision work together](docs/case-study.md#16) | [Check what reaches Ask](next/api/tests/test_vision_evidence.py) |
| Two copies can hide a useful idea | [Grouping repeated slides](docs/case-study.md#08) | [Three captures, two highlights](demo/README.md) |
| A correct number can answer the wrong question | [Checking soup versus dal](docs/case-study.md#10) | [Eight supported answers and five abstentions](docs/evaluation-results.md#what-happens-when-the-evidence-is-incomplete) |
| Completing a task says little about its impact | [Preserving a separate review](docs/case-study.md#24) | [Four reviews across two sources](docs/evaluation-results.md#does-a-completed-task-count-as-a-useful-result) |

The [map demo](demo/README.md) uses fictional captures. The [reproduction guide](docs/evaluation-results.md#checks-you-can-run) provides runnable public examples and explains the limits of the private-library comparison.

![From a screenshot to an outcome. Save the original, search your library, check a cited passage and review your action.](assets/capabilities.png)

## Try it with a recipe

Suppose you saved a recipe last week. Now you remember the dish, but you have forgotten how long to simmer the rice.

1. **Save the screenshot.** Review the extracted text beside the original and link the recipe to your meal prep goal.
2. **Ask “How long should the rice simmer?”** Open the cited passage to check that the time belongs to the right recipe. If the evidence is missing, MindVault can decline to answer.
3. **Choose Use this answer.** Save an experiment with a Sunday review date. After cooking, record the result separately from completing the task.

Follow the [seven illustrated steps](docs/product-journey.md) or bring a non-sensitive sample image to try the flow in the app. The [library guide](next/README.md#using-my-library) covers categories, goal suggestions and the daily briefing.

## How it works

Tesseract reads the screenshot. You can correct the text and add a note while the original stays on disk. PostgreSQL 17 supports keyword search even when the local AI models are offline.

For [search by meaning](docs/architecture.md#how-embeddings-work), Ollama runs `nomic-embed-text` on the Mac. It turns the text and note into one embedding, a list of 768 numbers. PostgreSQL stores these embeddings with **pgvector** and maintains a local **pg_pinecone** index for similarity search. The library uses no hosted Pinecone service.

Optional Qwen3-VL analyzes the pixels and suggests a description, topics and possible titles. Library and Ask search those clues separately. Try “arrows branching from a dark blue box” on the analyzed [architecture diagram](assets/architecture.png).

For factual questions, MindVault uses retrieval-augmented generation (RAG). It retrieves relevant screenshots, then checks answers against passages from screenshot text, your notes or linked goals and projects. In a [live example](next/api/eval/vision-answers-2026-12-17.json), vision found the diagram and OCR supplied “PostgreSQL 17.” Ask declined to give a monthly cost because the diagram never stated one. [Trace both paths](docs/architecture.md#where-vision-enters-the-pipeline).

- [Trace a question through the architecture](docs/architecture.md) from a browser request to a cited answer.
- [Explore six design choices](docs/design-decisions.md), including how search works without an embedding service and why a reminder differs from a commitment.
- [Review the evaluation results](docs/evaluation-results.md) for source selection, feedback and outcome tracking. The public examples use controlled data. The full-library comparison shares only aggregate results.

## Run locally

Start with the [macOS setup guide](next/README.md#first-time-setup). It covers the database, web build, owner login and phone access. The active application lives in [`next/`](next/). The [original prototype](app/README.md) is retired.

This is a single-user prototype for a trusted local network. The app does not encrypt its files or database at rest or provide backups. Use non-sensitive examples and keep the server off the public internet.

[Run the tests and build](next/README.md#tests-and-build)
