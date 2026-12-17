# What the checks show

MindVault needs to find the right screenshot, cite the right passage and keep an accurate record of what the user did. These checks used fictional examples and temporary data. They cannot predict how often a suggestion will be useful in someone’s own library.

## Did feedback improve the shortlist?

In six controlled scenarios, **17 of 18** suggested items matched their assigned relevance labels before feedback. **18 of 18** matched after feedback. The number of relevant items increased by one. In a shortlist about AI agents, a tool-testing example displaced a branding example.

![A replay of six shortlists had 17 relevant suggestions out of 18 before feedback and 18 out of 18 after feedback.](../assets/evaluation-summary.png)

This comparison used recorded similarities and authored labels. The same scenarios ran before and after feedback. The small sample supports a regression check only. The [recommendation tests](../next/api/tests/test_recommendations.py) show how a rating can change the order of eligible items and how undoing it restores the prior order.

## What happens when the evidence is incomplete?

A separate recorded run on December 15, 2026 passed **13 of 13** scripted questions using invented screenshot text. Eight had supporting evidence. Five required the app to withhold an unsupported answer. This check began with text and did not measure OCR accuracy.

The [Ask tests](../next/api/tests/test_ask.py) exercise source selection and missing evidence. The [fact checks](../next/api/tests/test_fact_verifier.py) include a number with the wrong unit. The [grounding tests](../next/api/tests/test_grounding.py) check that unsupported wording cannot create a citation.

## Does a completed task count as a useful result?

In a temporary library, four reviewed actions used two distinct screenshots. Analytics counted **four reviews**, **two sources** and **zero quick Applied marks**. This checks that reusing a source does not inflate the number of distinct screenshots used. It also keeps a quick reaction separate from a recorded outcome.

When a source was deleted, the saved answer was cleared and the recorded outcome survived. The [action tests](../next/api/tests/test_actions.py) cover original citation numbers, conflicting edits and the distinction between completion and outcome.

## Checks you can run

Follow the [test instructions](../next/README.md#tests-and-build) to run the public unit tests and web build. The unit tests use small examples and simulated service responses. The figures above summarize separate controlled runs. Running the unit suite alone will not reproduce those figures.
