# Can a citation repeat a misread number?

**Yes.** A recipe said **35 minutes**. When I blurred just the digits, MindVault answered **95 minutes** with a matching citation. The answer and citation shared the same OCR error.

## Try reading the number

I asked “How many minutes should the soup simmer?” I gave Ask one source at a time to isolate the answer check from search. Separately, I gave Qwen3-VL the image and question without the OCR text or proposed answer.

| Source image | Tesseract OCR | Ask reply | Separate Qwen3-VL reading |
|---|---|---|---|
| ![Clear recipe instruction with a simmer time of 35 minutes](../assets/soup-clear.png) | 35 minutes | `35 minutes [1]` | 35 minutes |
| ![The same recipe instruction with only the two digits blurred](../assets/soup-blurred.png) | 95 minutes | `95 minutes [1]` | 35 minutes |

The second citation quoted “Simmer the soup for 95 minutes.” The surrounding words confirm which dish the time belongs to. They give no clue that the first digit changed.

I selected this synthetic pair after trying several numbers, font sizes and blur levels with Tesseract. It shows how the error can happen. It cannot tell us how often OCR fails or vision catches the error.

[Outputs, image prompt and versions](../next/api/eval/ocr-vision-soup.json) · [Runnable experiment](../next/api/eval/ocr_vision.py) · [Checks on the saved results](../scripts/test_vision_evidence.py)

## What shipped in Week 2

- **Inspect the source.** Each [citation card](../next/web/src/App.jsx#L82-L147) shows a thumbnail beside the quote. Open the card to inspect the full screenshot. You can [correct the extracted text](../next/web/src/App.jsx#L293-L304) for future searches.
- **Check the context.** Ask [checks quotations](../next/api/app/grounding.py) against saved evidence. The [fact verifier](../next/api/app/fact_verifier.py) can reject a time for the wrong dish, a mismatched unit or an opening time offered as a closing time.
- **Find images by appearance.** Local [Qwen3-VL](../next/api/app/vision.py) can describe screenshots for search. In [a test with conflicting times](../next/api/tests/test_vision_evidence.py#L35-L42), the generated description says 45 minutes and the saved text says 15. Only 15 reaches the answer prompt.

The separate image reading in the table is an **offline experiment**. Live Ask does not automatically reread the digits or warn when the two readings disagree.

## What happened across more screenshots

### Does seeing the image change the decision?

For ten selected screenshots, I tested one correct and one deliberately wrong answer per screenshot. Qwen3-VL 4B judged each answer using the image, then again using stored OCR text with the same instructions.

| Evidence given to the model | Correct answers accepted | Wrong answers rejected | Wrong answers accepted |
|---|---:|---:|---:|
| Stored OCR text | 7/10 | 4/10 | 6/10 |
| Original image | 10/10 | 7/10 | 3/10 |

**Reading the image caught three of the six wrong answers that passed with OCR. Both readings accepted the other three.** The model marked none uncertain. These were mixed questions, so the counts cannot isolate the effect of blur. I excluded 20 formatting repeats and eight extra challenges.

### Can a second check approve an answer automatically?

**Text rules plus vision.** I checked quantities, units, conditions and nearby wording alongside the visual judgment. On ten new screenshots this method accepted eight of ten correct answers and marked two uncertain. Of ten wrong answers it accepted six, rejected two and left two uncertain.

**Read the source first.** I had Qwen3-VL record evidence before seeing any proposed answer. Exact comparison rules or a separate local GPT-OSS model then checked each answer against that evidence. These counts include extra challenges and exclude formatting repeats.

| Sample | Correct answers accepted | Wrong answers accepted |
|---|---:|---:|
| 40 previously used screenshots | 54/56 | 2/56 |
| First 10 new screenshots | 14/14 | 0/14 |
| Another 10 new screenshots | 14/14 | 0/14 |

The same method rejected two of five correct answers in a separate sample of nine saved replies. Two AI reviewers disagreed on one reference label in that sample. I would keep a person involved before changing a number.

These offline trials evaluate **answer graders** on selected examples with AI-prepared reference labels. They cannot establish live Ask accuracy. Only aggregate counts appear here for those trials. The underlying screenshots, questions, replies and review records stay private.

## What I would change next

Show the relevant line of the original beside the answer, including its label and unit. Flag conflicting readings or unclear digits for review and let the user mark the number unreadable.

On fresh images with known values, vary blur and contrast. Count wrong numbers shown without warning, correct numbers flagged unnecessarily and cases left unresolved.

## Repeat the public example

From the repository root, inspect the two PNGs above or run Tesseract directly. The recorded run used Tesseract 5.5.2. Recognition can vary by version and language data.

```sh
tesseract assets/soup-clear.png stdout
tesseract assets/soup-blurred.png stdout
python3 -m unittest discover -s scripts -p 'test_vision_evidence.py'
```

The last command checks the archived results and image hashes offline. To rerun inference, use the [API environment](../next/README.md#first-time-setup) with Tesseract and local Ollama serving `llama3.2:3b` and `qwen3-vl:4b` on port 11434.

```sh
cd next/api
.venv/bin/python -m eval.ocr_vision
```

The script runs [Ask](../next/api/app/ask.py) without a database. Neither model receives a separate answer key. The script prints a new result and leaves the saved run untouched.
