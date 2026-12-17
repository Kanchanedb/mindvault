# From a saved recipe to a result

“How long did that recipe say to simmer the rice? And did it work last time?” The first question needs the original screenshot. The second needs a record of what happened in the kitchen.

![The cook saves a recipe, checks the cited simmer time, tries it and records the result.](../assets/product-journey.png)

This fictional example follows one screenshot through MindVault. In the app, open **Product evolution** in the footer to explore the chapters or try a search in your own library.

## Seven decisions

### 01 · Capture · Keep the original in view

The cook saves a screenshot that says “Simmer for 15 min” and adds a note to try it on Sunday.

**Decision** Read the picture with local optical character recognition (OCR). Keep the original, extracted text and personal note separate so the cook can check the wording.

**Trade-off** OCR can misread a number. The original remains available for review.

**Evidence** The [import tests](../next/api/tests/test_imports.py) check that a saved image survives the extraction step.

### 02 · Index · Find a recipe without its exact wording

On Sunday, the cook remembers “rice cooking time” but the recipe says “simmer.”

**Decision** Combine PostgreSQL keyword search with local embeddings so the cook can search by words or meaning.

**Trade-off** A similar recipe may rank highly. Opening the screenshot helps confirm which one the cook saved.

**Evidence** The [search tests](../next/api/tests/test_services.py) check that relevant semantic matches survive alongside exact matches.

### 03 · Connect · Separate the subject from the goal

The recipe belongs under Recipes. The cook also wants to use it for meal prep.

**Decision** Let the cook file the screenshot by category and link it to a goal. Offer related screenshots separately.

**Trade-off** A narrow goal filter can miss an unfiled recipe. A broader search can include less relevant results.

**Evidence** The [topic tests](../next/api/tests/test_topic_search.py) check that the goal filter respects explicit links.

### 04 · Ask · Show where the answer came from

Two recipes mention rice. Only one gives the simmer time the cook needs.

**Decision** Select passages for the question and cite the supporting screenshot. The cook can open the source and check “15 min.”

**Trade-off** If the text is unreadable, MindVault may have too little evidence to answer.

**Evidence** The [answer tests](../next/api/tests/test_ask.py) check that a recipe answer cites only its supporting source.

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
