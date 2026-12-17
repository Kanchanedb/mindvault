# Try the Library Map

[Open the interactive map](https://kanchan-mohitey.kanchan-mohitey.chatgpt.site/build-in-public/mindvault/map/) · [See the decision and evidence](../docs/case-study.md#08)

Two people captured the same slide. A third capture adds a sampling example. If the map highlights both copies of the slide, the example can get lost. MindVault keeps both versions available and gives the example its own place in the highlights.

![Recording of the React map showing the two versions, then two matches at 0.62 and one at 0.80.](../assets/library-map.gif)

## What to check

1. Expand **2 versions of this screenshot**. The topic has three dots and two highlights, **Survey methods** and **Sampling error**.
2. Choose **Survey methods**. At a cutoff of **0.62** it connects to the second capture (0.895) and the example (0.724).
3. Raise the minimum similarity to **0.80**. Only the second capture still qualifies. The slider filters visible connections, so the topic still has three dots.
4. Choose **Entire library** in the Topic menu. The fourth sample has no embedding and appears separately.

## Run offline

Use Node.js 22.12 or later and npm. From the project root, install the web dependencies once and build the demo.

```sh
npm ci --prefix next/web
node demo/build.mjs
```

Open `demo/library-map.html` in a browser. The file embeds the [app's React map](../next/web/src/LibraryMap.jsx) and the [saved graph](graph.json). It runs without a login, database, model server or personal screenshots. **Open original screenshot** displays a reconstruction from the fictional text.

## Check the result

With the [API dependencies](../next/api/requirements.txt) installed in your Python environment, run these commands from the project root.

```sh
python demo/fixture.py --check
(cd next/api && python -m unittest discover -s tests -p test_topics.py)
```

The [fixture](fixture.py) supplies invented text and three fixed similarity scores to the [production grouping code](../next/api/app/topics.py). The first command compares the complete output with the saved graph. The [topic tests](../next/api/tests/test_topics.py) check that the duplicate is grouped, the distinct example remains and all three pair scores survive. This example starts after OCR and embedding. It measures neither recognition quality nor performance on large libraries.

If the grouping changes, review the new behavior before regenerating the graph with `python demo/fixture.py` and rebuilding the HTML.
