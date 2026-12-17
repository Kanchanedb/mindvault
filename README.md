# MindVault

**Find a screenshot by what you remember. Check the answer against the original. Keep track of what worked.**

MindVault turns screenshots into a searchable library on your Mac. You can open the same library in iPhone Safari on your home Wi-Fi. Text recognition, search and optional AI inference run locally.

[Get started](next/README.md#first-time-setup) · [Product journey](docs/product-journey.md) · [Architecture](docs/architecture.md) · [Design decisions](docs/design-decisions.md) · [Evaluation results](docs/evaluation-results.md)

![From a screenshot to an outcome. Save the original, search your library, check a cited passage and review your action.](assets/capabilities.png)

## Try it with a recipe

Suppose you saved a recipe last week. Now you remember the dish, but you have forgotten how long to simmer the rice.

1. **Save the screenshot.** Review the extracted text beside the original and link the recipe to your meal prep goal.
2. **Ask “How long should the rice simmer?”** Open the cited passage to check that the time belongs to the right recipe. If the evidence is missing, MindVault can decline to answer.
3. **Choose Use this answer.** Save an experiment with a Sunday review date. After cooking, record the result separately from completing the task.

Follow the [seven illustrated steps](docs/product-journey.md) or try them with a sample image in the app. The [library guide](next/README.md#using-my-library) covers categories, goal suggestions and the daily briefing.

## How it works

The React interface talks to a FastAPI server on the Mac. Tesseract reads the image. PostgreSQL combines full-text search with vector retrieval. Local Ollama models can supply embeddings, check evidence and draft actions. You decide what to save.

- [Trace a question through the architecture](docs/architecture.md) from a browser request to a cited answer.
- [Explore five design choices](docs/design-decisions.md), including how search works without an embedding service and why a reminder differs from a commitment.
- [Review the evaluation results](docs/evaluation-results.md) for source selection, feedback and outcome tracking. The examples use controlled data.

## Run locally

Start with the [macOS setup guide](next/README.md#first-time-setup). It covers the database, web build, owner login and phone access. The active application lives in [`next/`](next/). The [original prototype](app/README.md) is retired.

This is a single-user prototype for a trusted local network. The app does not encrypt its files or database at rest or provide backups. Use non-sensitive examples and keep the server off the public internet.

[Run the tests and build](next/README.md#tests-and-build)
