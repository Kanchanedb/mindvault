# From a saved recipe to a result

“How long did that recipe say to simmer the rice? And did it work last time?” The first question needs the original screenshot. The second needs a record of what happened in the kitchen.

**What changed after OCR?** The first version could read the words on a recipe. Later I added [optional local vision](../next/README.md#local-vision) so MindVault can also describe the picture. Now “bowl of rice” can also find the screenshot by appearance. To answer “How long should it simmer?”, it still needs a source for the time.

![The cook saves a recipe, checks the cited simmer time, tries it and records the result.](../assets/product-journey.png)

This fictional example follows one screenshot through MindVault. In the app, open **Product evolution** in the footer to explore the chapters or try a search in your own library.

## Seven decisions

### 01 · Capture · Read the words and understand the image

The cook saves a screenshot that says “Simmer for 15 min” and adds a note to try it on Sunday.

**Decision** Tesseract uses optical character recognition (OCR) to read “Simmer for 15 min.” When the cook enables local vision, Qwen3-VL also examines the image and suggests a description, topics and possible titles.

**Trade-off** A model can mistake a dish or misread a title. The original, editable text, personal note and generated description stay separate so the cook can check each one.

**Evidence** The [import test](../next/api/tests/test_imports.py) checks that the original survives extraction. The [vision tests](../next/api/tests/test_vision.py) check that image analysis cannot overwrite the text.

### 02 · Index · Find a recipe without its exact wording

On Sunday, the cook remembers a blue bowl, but the word “bowl” never appears in the recipe.

**Decision** For [search by meaning](architecture.md#how-embeddings-work), Ollama runs nomic-embed-text to create an embedding of the recipe and note. With vision enabled, the description and topics get a separate embedding. PostgreSQL stores both with pgvector. The local pg_pinecone index covers only the recipe and note. MindVault labels visual matches such as “blue bowl.”

**Trade-off** A similar recipe may rank highly. Opening the screenshot helps confirm which one the cook saved.

**Evidence** In [12 searches on four public diagrams](evaluation-results.md#vision-assisted-retrieval), the intended screenshot ranked first three times using text alone and ten times with revised visual descriptions.

### 03 · Connect · Separate the subject from the goal

The recipe belongs under Recipes. The cook also wants to use it for meal prep.

**Decision** Use visual clues alongside text to suggest a category. A saved category can help a keyword search find the screenshot. The cook can also link it to a goal.

**Trade-off** A narrow goal filter can miss an unfiled recipe. A broader search can include less relevant results.

**Evidence** The [topic tests](../next/api/tests/test_topic_search.py) check that the goal filter respects explicit links.

### 04 · Ask · Show where the answer came from

Two recipes mention rice. Only one gives the simmer time the cook needs.

**Decision** Use retrieval-augmented generation (RAG) to find relevant screenshots, select passages and cite the source of “15 min.” The cook can open the original to check the number.

**Trade-off** The blue bowl can help Ask find the recipe. If only the visual description gives a cooking time, Ask has too little evidence to cite it.

**Evidence** In a [controlled test](../next/api/tests/test_vision_evidence.py), the text says 15 minutes and the generated description says 45. Only the 15-minute passage reaches Ask.

### 05 · Learn · Let corrections guide suggestions

The cook confirms Recipes after MindVault suggests a category.

**Decision** Use confirmed examples and rejected suggestions to improve future matches. Keep the cook’s choice when the screenshot is processed again.

**Trade-off** Reviewing suggestions takes effort. A single choice may say little about other screenshots.

**Evidence** The [category tests](../next/api/tests/test_categories.py) check that retrying OCR preserves a confirmed category.

### 06 · Apply · Turn an answer into an experiment

The cook wants to try the 15-minute simmer and remember which recipe suggested it.

**Decision** Choose **Use this answer** to draft an experiment with the cited source. Set a review date and save the plan in **Actions**.

**Trade-off** Saving takes an extra step. Exploring a question alone never adds a task.

**Evidence** The [action tests](../next/api/tests/test_actions.py) check that an answer keeps its original citation numbers.

### 07 · Track · Record what worked

The cook marks the experiment done, then tastes the rice. It came out fluffy.

**Decision** Record **Worked** and a short note separately from task completion. The cook chooses whether this outcome should influence later suggestions.

**Trade-off** Results depend on follow-up. An experiment with no recorded outcome leaves its usefulness unknown.

**Evidence** The [outcome tests](../next/api/tests/test_actions.py) check that finishing an action and reviewing its result are separate steps.

## Further reading

[Architecture](architecture.md) · [Design decisions](design-decisions.md) · [Evaluation results](evaluation-results.md)
