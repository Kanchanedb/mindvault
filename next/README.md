# MindVault local app

The React/Vite + FastAPI application in this folder is the current MindVault app. The old Python prototype in `../app/` is retired; do not start it.

For the reasoning behind search, recommendations and follow-ups, see [design decisions](../docs/design-decisions.md).

See [architecture](../docs/architecture.md) for local processing and storage and [the walkthrough](../docs/product-journey.md) for a worked example.

## What stays local

- By default the Mac stores the originals, text and embeddings, and runs inference locally. Check `OLLAMA_BASE_URL` before importing anything. Overriding it can send text to the configured server.
- Feedback, reminder dates and original-open counts stay in the same local database. Open counting starts enabled. **Analytics → Activity on this Mac** lets you pause it or clear its history.
- [Actions and outcomes](#apply-and-track) live on the Mac. An action created from Ask includes the question and cited answer. Drafts stay in the app until you choose to copy the text.
- PostgreSQL 17 listens only on `127.0.0.1:55432`. The default Ollama model, `nomic-embed-text`, generates 768-dimensional embeddings. PostgreSQL stores them with pgvector (the `vector` extension). The local `pg_pinecone` cosine index covers only `screenshots.embedding`, which represents the screenshot text and optional note. No hosted Pinecone account is needed.
- The owner password hash, signed-session key, and local TLS certificate authority are stored under `.mindvault-next/` with owner-only file permissions.
- Safari access is limited to the Mac's Wi-Fi address and requires HTTPS and owner sign-in. This setup is for the same home Wi-Fi only. Do not configure router port forwarding or public deployment.

## First-time setup

On a Mac, install Docker Desktop, Node.js 22.12+ (22.x), Python 3.11 or later, OpenSSL and Tesseract. For local embeddings and chat, install Ollama and pull the default models with `ollama pull nomic-embed-text` and `ollama pull llama3.2`. The [example configuration](.env.example) lists the defaults.

1. From `next/`, run `docker compose up -d db` to start PostgreSQL.
2. From `next/api/`, run `python3 -m venv .venv` and `.venv/bin/python -m pip install -r requirements.txt`.
3. From `next/web/`, run `npm ci` and then `npm run build`. FastAPI serves the built interface and API from one HTTPS origin.
4. Configure the local owner password. From `next/api/`, run `.venv/bin/python -m app.auth_cli set-password`. Use at least 14 characters. Running the command again changes the password and invalidates existing sessions.
5. From the project root, run `bash next/scripts/prepare-iphone-https.sh`. It creates a local CA and Mac server certificate, derives the Mac's Bonjour name and Wi-Fi address, and writes local host settings to ignored file `next/.env.local-network`.
6. Trust the generated `.mindvault-next/certs/mindvault-local-ca.cer` on the Mac and iPhone. AirDrop the certificate to iPhone, install the downloaded profile, then enable full trust in **Settings → General → About → Certificate Trust Settings**. In macOS Keychain Access, add the same certificate to the login keychain and set it to Always Trust. Never share the CA private key.
7. Run `bash next/scripts/run-local-network.sh` from the project root. On either device, open `https://<Mac Bonjour name>.local:8443` and sign in. If the name does not resolve on iPhone, open the `https://<Mac Wi-Fi IP>:8443` address printed in the terminal. The certificate covers both addresses.

Reserve the Mac's Wi-Fi address in the router if available. If its Wi-Fi address changes, rerun the certificate setup script. The local-network script binds only to the detected Wi-Fi interface address; if macOS asks about network access, allow MindVault on the private home network only.

## Using My library

Use **Category** for the subject of a screenshot and **Goal or project** for what you want to use it for. For example, a screenshot in *Learning & Ideas* can also belong to a *Leadership workshop* project.

1. In **My library**, choose **Add goal** or **Add project** and give it a name. A new goal or project starts with zero linked screenshots.
2. Open **Review screenshot** (or **Edit details** on a reviewed item). Under **Link to a goal or project**, select an existing entry or create one, then choose **Save & mark reviewed**. Each screenshot can have one such link. When adding multiple screenshots or a ZIP, you can choose a link once for the batch.
3. Choose the name in the **Goal or project** filter to see **Linked only**. The number beside the name counts the screenshots you filed there. **Category** and search can narrow the results further. **Clear filter** removes the goal or project restriction.
4. Choose **Search all related** to clear the goal and category filters and search across the library. You can also type a goal or project name in the search box. For example, `FDE`, `Forward Deployed Engineer` and `FDE leadership` find the same topic when FDE leadership is the only goal with those initials. You can search for FDE even if you have no goals.

With a search term, MindVault uses topic discovery or [hybrid search](../docs/architecture.md#from-import-to-retrieval) across the library. It applies any selected category and goal restrictions together, sorts the matches and returns 24 per page. With an empty search box, the database filters the saved records directly.

| Review label | What to do |
|---|---|
| **Check category** | MindVault filed a provisional label. Confirm it or change it in the screenshot editor. |
| **Needs a category** | The screenshot is **Unsorted**. Check suggestions, choose a category yourself or leave it there. |
| **Category confirmed** | You approved the category. The extracted text is still available for review. |
| **Reviewed by you** | You chose **Save & mark reviewed**. This protects your category choice, including **Unsorted**. You can still change it in **Edit details**. |

On **Home** and in an empty **Ask your library** conversation, the orange starburst and blue rings are the MindVault logo. In a conversation, **You** labels your question and **MindVault** labels the reply.

## Manage categories

Open **My library → Manage categories**, beside **List** and **Map**. Use **Active** for current categories, **Ideas** for newly discovered topics and **Archived** to browse or restore a category. The system keeps **Unsorted** available for screenshots without a category.

- **Filed** opens the screenshots with that label, including provisional assignments. **Confirmed** counts choices you protected. **Pending** opens the review list for that category, including possible alternatives. A screenshot can have more than one pending match.
- [**Matching confidence**](#matching-confidence) explains how past choices affect the strength of a match. [**Auto-file**](#auto-file) controls whether a strong match can label a new upload.
- [**Ideas**](#category-ideas) proposes new categories. **Pending** suggests screenshots for a category you already have.

### Rename, merge and archive categories

Start in **My library → Manage categories → Active**. Choose the action on the row for the category you want to change.

| Goal | Steps | What changes |
|---|---|---|
| Change a name | **Rename** → enter a unique name → **Save name** | Assignments and feedback follow the new name. The old name still works in keyword search. Use the new name in the Category filter. |
| Combine two categories | On the category you want to retire, choose **Merge** → select the destination → **Preview merge** → **Confirm merge** | Check the number of screenshots moving, confirmed choices and overlapping decisions. The destination keeps its matching rules and Auto-file setting. The source name becomes a search alias. |
| Pause a category | **Archive** → **Confirm archive** | Filed screenshots remain available through the library filter. New assignments and suggestions stop. |
| Bring it back | **Archived** → **Restore** | The category returns to Active. If Auto-file was on, it resumes for uploads from this point forward. |

For example, to keep *Gardening* and retire *Fruit trees*, start the merge on *Fruit trees*. If you want to keep any of its keywords, add them to *Gardening* separately. When feedback overlaps, a filed assignment takes priority over a dismissal. The destination wins other conflicts.

**Undo merge** is available for the latest merge while its profiles, labels, review states and relevant decisions remain unchanged. Another merge replaces it. Deleting a screenshot clears it. A stale preview from another device needs a fresh preview before confirmation.

### AI-generated category keywords

1. Choose **Create category**, type a name and pause for the draft. For an existing category, choose **Edit → Suggest with local AI**.
2. Open **View examples** when available. Choose **Use description** or **Replace description** if the text fits. Select individual keywords or **Add all keywords**. For *Gardening*, a phrase like *seed starting* may be more useful than *tips*.
3. Edit the form directly to remove broad terms. It accepts up to 30 comma-separated keywords or phrases, each up to 60 characters long. **Suggest again** refreshes the draft. **Cancel** discards the unsaved form.
4. Choose **Add category** or **Save & recheck**. MindVault scans the library using the saved fields. Open **Pending** to review the results. Saving the rules leaves existing labels in place.

The [drafting service](api/app/category_enrichment.py) uses the local Ollama chat model. It receives the category name, description and keywords plus titles, short OCR excerpts, tags and saved visual topics from up to five recent confirmed examples. Original images, personal notes and provisional labels stay out of this request. The [vision model](#local-vision) is optional. If chat is unavailable, **Recurring terms** can offer words shared by at least two confirmed examples. You can always enter rules manually.

## Category ideas

1. Open **My library → Manage categories → Ideas**. The badge on **Manage categories** counts visible ideas. Automatic discovery checks the whole library when you open these views, return to the tab or update the library. Your current filters do not limit the scan. **Check again** requests a fresh scan.
2. Look at the shared words and the number of screenshots containing each one. Expand **See screenshots** and select a thumbnail to inspect the original. Groups need at least three distinct examples, with at least two still open for review. A confirmed item can help explain a topic while keeping its current label.
3. Choose **Review & create**. Adjust the proposed name and choose any useful shared terms or AI keywords. A short local AI name can appear when you open Ideas. The original label remains available when the model is offline or its proposal lacks enough support.
4. Choose **Add category** to save the new category. Select **Review matches** to see how the new rules apply across your library. These results can differ from the discovery group. Approve any changes to older screenshots separately. New strong matches follow the category’s [Auto-file](#auto-file) setting.

To set an idea aside, use **Hide idea**. Find it under **Hidden ideas → Restore idea** while the group is still relevant. MindVault remembers your choice on the Mac even when a few screenshots change. Hiding a group leaves search, the Map and existing labels untouched.

## Matching confidence

In **Manage categories → Active**, expand **Matching confidence** under a category. MindVault checks what the rules would have done with past choices, leaving each screenshot out of its own examples. **Matched** counts correct strong matches, **missed** counts confirmed items that would have required review or gone elsewhere and **incorrect** counts strong matches contradicted by your choices. This is a check on historical decisions. New uploads can behave differently.

| What you see | How to interpret it |
|---|---|
| **Standard · Gathering examples** | More confirmed choices and contrasting examples are needed before MindVault can compare rules. |
| **Standard** | There is enough evidence to compare rules. The standard rule performed best or tied. |
| **Careful** or **Strict** | Past choices favored requiring a higher score and a clearer lead over the next category. More uncertain matches stay in review. |
| **More flexible** | A matching word and a similar confirmed example can qualify more easily when the history supports it. |

Confirming, correcting, dismissing or undoing a decision updates the next calculation. Your [Auto-file switch](#auto-file) controls whether a strong match can label a new upload.

## Auto-file

Open **My library → Manage categories → Active**. Each category has its own **Auto-file** switch. Changes take effect immediately on the Mac and apply to uploads from both the Mac and iPhone. Each screenshot is checked individually, including images imported together or from a ZIP.

| When a new screenshot arrives | What happens |
|---|---|
| The best match is strong and Auto-file is **On** for that category | MindVault files the screenshot there and marks it **Check category**. You can confirm or correct the label. |
| The best match has Auto-file **Off** | The screenshot stays **Unsorted**. You can review the suggestion. MindVault never substitutes a lower-ranked category. |
| The match is weak, two categories are too close or there is no match | The screenshot stays **Unsorted**. Any available suggestions appear under **Pending**. |

For example, if a poster strongly matches *Movies & Shows*, Auto-file can label it as soon as it is imported. A poster that also looks like a travel guide may need your judgment.

**Existing screenshots.** Changing the switch leaves saved labels and confirmed choices intact. Select the **Pending** count to review older matches. Use **Assign strong matches** to approve a batch in the selected scope. A provisional label becomes a teaching example only after you confirm it.

**Defaults and saved preferences.** Starter categories begin with Auto-file off. New custom categories start with it on. Change it in **Edit** using **Automatically assign strong matches on future uploads**. Your choices persist across restarts.

## Category suggestions

1. Open **My library → List → Add category**. Enter a name and, optionally, a short description or comma-separated keywords. For example, try *Gardening* with *pruning, cuttings, seed starting*. Creating or editing a category checks the entire library on your Mac, even if the list is filtered.
2. Open **Category suggestions**. **All categories** shows the best match per eligible screenshot. Choose a specific category under **Review matches for** to see alternatives too. Open a thumbnail to check the original and read the matching reasons.
3. Choose **Assign** or **Confirm** to protect an assignment. **Dismiss** rules out that pairing. If the suggestion is already the provisional label, **Move to Unsorted** removes it. **Assign strong matches** asks for confirmation and covers the selected scope, including matches below the current page. Use **Undo** in the result message to reverse that review action.
4. Select a category and choose **Edit matching rules** to refine it. **Save & recheck** scans again. **Reanalyze library** retries missing local category embeddings and refreshes all suggestions. Neither action changes existing assignments.

Use **Save & find matches** in the editor to check an unconfirmed screenshot after correcting text or adding notes or tags. This option appears when you keep the existing category. Use **Save & mark reviewed** to confirm your choice. Later scans and OCR retries preserve confirmed choices.

## Local vision

For posters, charts and other images with little readable text, install [Qwen3-VL 4B](https://ollama.com/library/qwen3-vl:4b) on the Mac with `ollama pull qwen3-vl:4b`. Run Ollama locally. The default `nomic-embed-text` model enables visual similarity by embedding a generated description and topics.

- **New uploads.** Choose **Add screenshots → Use local vision for these images**. Leave the tab open while each new image is processed. This option resets for each batch. Duplicates are skipped. A vision failure leaves the uploaded original and OCR available.
- **Existing screenshots.** In **My library**, open **Review screenshot** or **Edit details**, then **Analyze image**. This refreshes category suggestions without moving the screenshot. **Analyze again** replaces the previous result on success. **Remove visual context** clears the description, topics, possible titles and their separate vector.
- **Search by appearance.** Try “architecture diagram with three interconnected services” in **My library**, or ask “Show me the architecture diagram with three interconnected services.” A **Visual match** shows the generated clues that helped find the original. Stored descriptions, topics and possible titles are searchable even if Ollama is offline.
- **Check the original.** A generated title, color or count can be wrong. Ask can use the match to find a source. Factual citations still need saved text, a note or a linked goal or project. When there is no citation, **Possible images · Uncited** can offer up to three originals to inspect. [Trace the retrieval path](../docs/architecture.md#where-vision-enters-the-pipeline).

Existing analyses work immediately. To get a fresh description that asks about objects, colors and layout, choose **Analyze again** on that image. Removing the analysis stops visual matches on subsequent searches. Saved categories and text remain searchable.

**Reanalyze library** uses any saved visual context. It never sends every image through the vision model. No model download is needed for regular OCR or text-based category matching.

## Today’s briefing

On **Home**, **Add screenshots** opens the capture dialog. **Today** shows one scheduled check-in or saved idea at a time. When there are more, select the count and arrow to see the next one. Only a pick you actually see counts as shown. Find your newest saves in **My library**, the category count in **Analytics** and **Sign out** at the bottom of Home.

The Mac selects up to three ideas each day. **Worth revisiting** can bring back something idle for a week. **For a goal** looks for a match to a goal, focus or linked example. **Possible connection** shows two related originals to compare. A library without goals can still get reminders and connections. A new library can have an empty briefing.

Tap the excerpt or thumbnail to inspect the original. Open **•••** for the full excerpt, feedback and snooze history. **Useful** helps future picks. **Off topic** and **Applied** retire that screenshot from the briefing until undone. **Snooze 7 days** pauses it. These actions apply to the main screenshot of a pair. Use **Undo** or **Briefing feedback and snoozes** to reverse a choice.

The Mac picks the cards when you visit Home. Returning that day reuses the picks, including from Safari on the same Wi-Fi. An open page checks again at midnight or when you return to the tab. Delivery is in the app only.

## Finding suggestions for a goal

On **Home**, expand **For your goal** and choose a goal or project. The section starts closed each visit. Your browser remembers the selection. Open a screenshot to check the original. A linked source under a result opens the screenshot that explains the match.

**All related** checks the full library and lists every qualifying match, including repeated captures, screenshots filed elsewhere and items without notes or links. **How these matches were found** shows the counts and local similarity rules. Browsing starts no reminder timers and makes no changes to your links.

- **Direct** includes manual links and occurrences in screenshot text, title, note, tags, filename or category. A direct match works even when an embedding is missing.
- **Related** checks local text similarity and shared terms. For example, a similarity of at least 0.57 to a direct example plus two distinct terms in a single passage can qualify. Very strong semantic matches can use different words. OCR mentions provide examples even when nobody has organized the screenshots.
- **Connected** follows a limited number of additional links in the library map. A map link starts at 0.62. Group expansion requires two distinct originals with independent evidence for a shared source term. Each additional group member needs a strong link (0.68) or support from both examples, including at least one map link. Duplicate captures count once as evidence. Similarity compares saved text and is not a probability of relevance.

**Suggestions** separately ranks up to three distinct items. **Add a focus** lets you describe the result you want in one sentence, such as “Find better discovery questions for my next customer call.” Use **Edit focus** to change it or save an empty field to clear it. The focus, ratings and timing apply to this shortlist. Saved vectors and words can still support matches while the local embedding service is unavailable.

You can give feedback on **every All related result**, on **Suggestions** and in **My library** when a topic search identifies a single goal or project. Check the **For …** label before rating. For example, choose FDE leadership and mark a result **Off topic**. It stays in All related and can still be useful to another goal.

- **Link to goal** or **Link to project** files an unassigned screenshot under your selection. My library shows exactly the links you made. Suggestions skip screenshots already assigned elsewhere. You can rate those results without moving them.
- **Useful** gives similar relevant material a small ranking boost. **Off topic** hides the item from suggestions and lowers the rank of close matches for that goal. You can undo a choice immediately or through **Your feedback and snoozes**.
- **Snooze 7 days** pauses the suggestion for a week. Timing and ratings are independent. Both live on your Mac and apply on either device when you select the same goal and refresh Home.
- **Mark applied** records that you used this idea for the goal. It stops reminders for that goal until undone and helps similar ideas. Select the marked action again to remove it.
- **Your feedback and snoozes** lists current choices and repeated opens for this goal. Open the original, reverse a choice or clear its goal-specific open count here. The app can explain which earlier example changed a suggestion’s rank.

A suggestion counts as shown when it stays visible briefly. You can return to it during the first 24 hours. After that, it rests until seven days after its first appearance in that cycle. One slot can bring back an earlier suggestion or a screenshot linked at least a week ago. MindVault uses the import date for older links with unknown link dates. Reappearing items are labeled **Worth revisiting**.

## Apply and Track

For a quick record that you used a screenshot, choose **Mark applied** on a goal result or **Applied** on a briefing card. For a plan you can revisit, create an **Action**. Each attempt gets its own record, even when you reuse the same screenshot.

**Choose a starting point.**

| Where you start | What the action keeps |
|---|---|
| **Actions → New action** | Pick one to twenty screenshots. |
| **Use this idea** in My library, the map, a goal result, the live guide or a briefing | Start with that screenshot. A briefing pair includes both. |
| **Use this topic** | Start with up to five distinct examples. |
| **Use this answer** under a cited reply in Ask or the live guide | Keep the original question, answer and numbered links to cited screenshots. These sources stay fixed. |

**Create the action.**

1. Check the sources. For actions started without a cited answer, you can add or remove screenshots before saving.
2. Choose **Task**, **Decision**, **Draft** or **Experiment**. Write a title and optional details, or ask local AI for a suggestion. Inspect it and choose **Use suggestion** to fill in the fields. If the model is offline, MindVault offers an editable template.
3. Optionally choose a goal or project. This leaves the screenshots’ own filing unchanged. The review date starts one week ahead. Change it to today to try the workflow immediately, or clear it to skip the reminder.
4. Choose **Create action**. You can copy a draft. MindVault never sends it for you.

**Review and record the outcome.**

1. On **Home**, **Check-in due** shows the oldest scheduled review first. The count and arrow let you browse up to three due actions before the saved ideas. **Actions → Due** shows all of them. Choose **••• → Remind in 7 days** to postpone a check-in. Reviews use the Mac’s calendar and appear in the app when the Mac is reachable.
2. Choose **••• → Mark done** when you have tried the idea and are waiting for the result. It moves to **Awaiting review**. If you already know the result, go straight to **Record outcome**.
3. Choose **Worked**, **Partially worked** or **Didn’t work**, optionally describe what happened, then choose **Save outcome**. This completes the action. **Edit outcome** corrects the existing result. Check **Analytics → Knowledge impact** to see the updated counts.

**Change a plan.** In **Actions**, search by title, details, source, answer or outcome. Filter by goal, project or status. Use **Edit** to revise the plan or date. **Cancel action** stops an open plan. **Reopen** gives it another week. Reopening a completed action clears its previous result after confirmation. To keep both attempts, create another action instead.

For example, turn two customer interview screenshots into an experiment called *Ask about the last failed handoff on my next call*. Link the FDE Leadership goal if you like. Later, record whether the question uncovered a real problem. A note such as *The customer identified two missing approvals* explains the result far better than an open count.

**Optional learning.** When you choose Worked or Didn’t work, a checkbox lets the result affect similar suggestions for that goal or project. With no goal, it applies to future briefings. It starts off. Partial outcomes remain neutral. Edit the outcome and uncheck the box to withdraw that signal.

**Source history.** Open any linked original from an action. Deleting a source removes its link and clears any saved question and answer that cited it. Your saved title, details and outcome remain, including any text you chose to keep there. Deleting an action removes that record and its influence while preserving the original screenshots. Clearing the feedback log leaves actions intact.

## Library analytics and history

Open **Analytics** from the sidebar or the bottom navigation. The report covers the entire library. Select a category or goal to browse its filed screenshots. Use **Search all related** from a goal filter to include other relevant material.

- **Library coverage** shows readable text, semantic indexing, reviewed screenshots and optional links and notes. A screenshot may lack both a note and a goal.
- **Category coverage** counts filed and unsorted screenshots, protected choices and feedback. The acceptance rate uses the latest recorded decision for each screenshot and category pair. It measures your reviewed suggestions only. Use **View unsorted screenshots** to follow up.
- **Opened** counts distinct screenshots whose full-size original you opened. **Activity on this Mac** counts all such opens, including repeats. A thumbnail never adds an open.
- **Marked applied** counts each screenshot once across all goals and briefings. It records what you marked as used. MindVault does not infer whether the result was successful.
- **Knowledge impact** counts actions, work done, outcomes and distinct screenshots used in done actions. Done includes actions awaiting review. The outcome comparison uses only reviewed actions. Group by goal, source category, starting point or recent review month. One action can span categories. Saving or completing an action leaves quick Applied marks unchanged.
- **Recommendation feedback** separates goal suggestions and the daily briefing. Totals include ratings from All related. The percentage is Useful divided by Useful plus Off topic among shown, rated items only. With no such ratings the app shows a message instead of a percentage.
- **Pause open history** stops counting new opens across both devices. Existing counts still influence rankings until you choose **Clear opens**. Ratings, links, snoozes and visibility timers remain active. **Recent feedback** shows the latest 20 actions. **Clear feedback log** erases the event history while keeping current choices. To remove a rating, undo it in Home.

## Exploring topics and the library map

**Home → Other topics** starts closed. Expand it to see the top five groups of related screenshots. Choose **Show all … topics** to see the remaining groups with distinct examples. Expand an individual topic to see all its distinct examples. **Versions** opens other captures of the same material. Repeated captures count toward the screenshot total but occupy one highlight. **Save topic** records your choice on the Mac. **Dismiss** removes that suggestion from Home. Both remain available in the map.

**My library → Map** includes screenshots across the entire library. Select a topic to focus its group or choose a screenshot to see its excerpt and up to five closest matches. Select **Open original screenshot** to inspect the evidence. Use **List** for search, category and goal filters, editing, and sorting.

The map uses locally stored text embeddings. Raise **Minimum similarity** above 0.62 to narrow the selected screenshot’s neighbor list to stronger matches. Positions are approximate and stay stable as you change the cutoff. A line marks an actual match meeting the cutoff. Screenshots without an embedding still have a dot and can be opened.

## Asking your library

To browse, try **Show me all screenshots related to FDE**. Ask returns the match count and a button to view the full search in My library. Inferred connections are kept separate from citations. See [how Ask checks an answer](../docs/architecture.md#how-ask-checks-an-answer).

For a factual question, Ask searches for up to five relevant screenshots using both words and meaning. It selects passages from across their OCR, and local Ollama picks short answers that MindVault can trace to the saved wording. Each source card shows the supporting passage and opens the original. Personal notes and goal links keep their own labels. A question about why you saved a clearly identified screenshot can be answered directly from your note.

A question about a specific fact, such as the cooking time for one dish, gets an additional check against the source. If the saved material does not answer the question, Ask can say so. If local chat is unavailable, a clearly labeled matching passage may still be shown. Broad lists describe the retrieved material and can miss items elsewhere in the library.

For **What themes appear across my library?**, Ask compares the whole indexed library through the topic map. It describes up to three recurring groups, ranked by distinct screenshots, and cites two original screenshots for each. Repeat captures count once. Local Ollama can explain how the examples relate; Ask checks that interpretation against both excerpts and can use the map description when the check fails or the model is offline. The answer reports indexing coverage and explains when there is too little evidence for a recurring theme.

## Product evolution

Choose **Product evolution** in the footer. The overview and seven chapters follow a fictional rice recipe from capture to the result of an experiment. Use the arrow buttons or keys to move between chapters. On the overview, tap the illustration or choose **Enlarge** to view it at full size. **Save image** downloads the overview PNG.

**Try it live** uses your signed-in library. Counts refresh every 15 seconds while the page is visible. In **Search**, enter a phrase or choose **Show recent**. Select a result to compare the original with the extracted text and explore nearby screenshots on the topic map. A category limits the search results. The map and **Ask** use the whole library. To check a factual reply, open a cited passage.

Select **Use this idea** on a live search result or **Use this answer** under a cited reply to open the same editor used in [Actions](#apply-and-track). Closing the editor leaves your plans unchanged. Choosing **Create action** saves a real plan to your Mac. The Apply chapter links to **Actions** and Track links to **Analytics**.

Each chapter links to its part of **Decision history**. Search for *OCR*, *recipe* or *category*, filter by area and expand **Why this changed**. **Download Markdown** saves the [seven-chapter guide](../docs/product-journey.md) with links to the supporting tests. Personal search results and answers stay out of the download.

## Local development

After editing the web UI or icons, run `npm run build` from `next/web/` and reload Safari on the Mac or iPhone. The HTTPS app serves the files from `next/web/dist/`.

For UI iteration, run Vite from `next/web/` with `npm run dev`. After the local HTTPS setup has created `next/.env.local-network`, Vite reads the Mac's LAN address and proxies API calls to the same FastAPI process on port `8443` that serves Safari and iPhone. Start it with `bash next/scripts/run-local-network.sh` from the project root. This keeps both interfaces on one API process; restarting that script updates both.

If the local HTTPS setup has not been completed, Vite falls back to `http://127.0.0.1:8000`; in that mode, start FastAPI from `next/api/` with `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`. Do not run both API modes as separate development backends. After changing API code, restart the API process that Vite is currently proxying to. For the configured HTTPS mode, this is the process on port `8443`.

## Tests and build

After installing the API and web dependencies, run these commands from the repository root.

```sh
(cd next/api && .venv/bin/python -m unittest discover -s tests -v)
(cd next/web && npm run build)
```

The [unit tests](api/tests/) exercise imports, search, cited answers, category changes and action reviews. Run `node --test tests/*.test.mjs` from `next/web/` for the Home screen checks. The [evaluation summary](../docs/evaluation-results.md) describes separate controlled checks and their limits.

## Data and recovery boundaries

This is a single-user learning prototype. Local files and the PostgreSQL volume are not encrypted by this app. There is no backup/recovery workflow, sync, remote access, native iPhone capture, or production security review. Back up the Mac and database volume using a method you trust before treating this as the only copy of important material.

The earlier Layer 1 import script remains available at `api/import_legacy.py`. Run it only after backing up the local database and originals.
