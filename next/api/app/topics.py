"""Build an evidence-backed topic map from the embeddings already on this Mac."""

import math
import re
from collections import Counter, defaultdict

from .database import connect
from .services import MIN_CONNECTION_SIMILARITY

# An embedding alone can't distinguish a repeat capture from a new slide on the same subject.
REPEAT_SIMILARITY = 0.84
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
STOP = set("""
a an and are as at be been by can could do does for from get had has have how i if in into is it
its may more most my of on one or our out so some than that the their them then there these they
this to up us use used using was we were what when where which who will with would you your
also all each just like make new other should such very want why here things screenshot follow
but own don says say page month past access open comment views likes comments search click share
today yesterday suggested next last first second now get let well down had under end same some
see around related step week weeks days ago yes every about following ask musictrack only add bought don
""".split())


def words(text):
    return WORD.findall(text.casefold())


def excerpt(text, limit):
    return " ".join(text.split())[:limit].rstrip()


def quoted(text):
    clean = text.strip(' “”.;,:"')
    return f'“{clean}”'


def caption(row):
    if row["title"].strip():
        return excerpt(row["title"], 90)
    snippets = passages(row["extracted_text"])
    return excerpt(snippets[0], 85) if snippets else row["original_name"]


def passages(text, min_words=3):
    """Join wrapped OCR lines within a paragraph, leaving separate slide elements apart."""
    result = []
    for paragraph in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text):
        phrase = " ".join(paragraph.split()).strip(" |,;:-")
        tokens = words(phrase)
        if len(tokens) < min_words or phrase.endswith(("...", "…")):
            continue
        if sum(c.isalpha() for c in phrase) / max(1, len(phrase)) < .69:
            continue
        if len([t for t in tokens if len(t) >= 3 and t not in STOP]) < 2:
            continue
        # Crop at a word boundary if OCR has returned a whole paragraph as one line.
        if len(phrase) > 100:
            phrase = phrase[:99].rsplit(" ", 1)[0] + "…"
        result.append(phrase)
    return result


def similar_ocr(left, right):
    """Word bigrams preserve phrases but allow OCR to read slide sections in a different order."""
    if len(left) < 8 or len(right) < 8:
        return False
    return 2 * len(left & right) / (len(left) + len(right)) >= .68


def group_repeats(rows, adjacency):
    phrases = {}
    for key, row in rows.items():
        tokens = words(row["extracted_text"])
        phrases[key] = set(zip(tokens, tokens[1:]))

    # Prefer a named/annotated capture when choosing which representative to show.
    order = sorted(rows, key=lambda k: (
        not bool(rows[k]["title"].strip()), not bool(rows[k]["why_saved"].strip()), -len(phrases[k]), k
    ))
    representatives = {}
    for key in order:
        if key in representatives:
            continue
        representatives[key] = key
        for neighbor, similarity in adjacency[key].items():
            if neighbor not in representatives and similarity >= REPEAT_SIMILARITY and similar_ocr(phrases[key], phrases[neighbor]):
                representatives[neighbor] = key
    return representatives


def group_topics(representatives, neighbors):
    # Merge small, coherent neighborhoods first. A lone bridge between two populated
    # neighborhoods isn't sufficient: at least half their cross-pairs must match.
    owner = {key: key for key in representatives}
    groups = {key: {key} for key in representatives}
    pairs = sorted(((-score, a, b) for a in neighbors for b, score in neighbors[a].items() if a < b))
    for _, a, b in pairs:
        left, right = owner[a], owner[b]
        if left == right:
            continue
        first, second = groups[left], groups[right]
        links = sum(y in neighbors[x] for x in first for y in second)
        if links * 2 < len(first) * len(second):
            continue
        # Keep a direct link to a common screenshot (a two-hop neighborhood at most).
        combined = first | second
        if not any(len(combined.intersection(neighbors[key])) == len(combined) - 1 for key in combined):
            continue
        first.update(second)
        for key in second:
            owner[key] = left
        del groups[right]
    return groups.values()


def topic_terms(text):
    tokens = words(text)
    useful = [len(t) > 2 and t not in STOP for t in tokens]
    terms = {t for t, good in zip(tokens, useful) if good}
    terms.update(f"{tokens[i]} {tokens[i+1]}" for i in range(len(tokens) - 1) if useful[i] and useful[i+1])
    return terms


def label_topic(reps, rows, terms, frequencies, titles):
    counts = Counter(term for k in reps for term in terms[k])
    shared = [t for t, count in counts.items() if count > 1]

    def weight(term):
        return (counts[term] / len(reps)) * math.log1p(len(terms) / frequencies[term]) * (1.45 if " " in term else 1)

    # Prefer a short, human-entered phrase supported by vocabulary in another capture.
    for key in reps:
        for label in [rows[key]["why_saved"].strip(), rows[key]["title"].strip()]:
            keywords = {t for t in words(label) if len(t) > 2 and t not in STOP}
            overlap = keywords.intersection(shared)
            needed = 1 if label == rows[key]["why_saved"].strip() else 2
            if (2 <= len(words(label)) <= 7 and len(label) <= 64 and len(overlap) >= needed
                    and len(overlap) / len(keywords) >= .5
                    and max(counts[t] for t in overlap) >= len(reps) / 2):
                label = label.strip(" |.,;:")
                return label[0].upper() + label[1:]
    ranked = sorted(shared, key=lambda term: (-weight(term), term))
    chosen = []
    seen = set()
    for term in ranked:
        tokens = set(term.split())
        if not tokens.intersection(seen):
            chosen.append(term)
            seen.update(tokens)
            # A repeated multiword phrase already names a specific subject.
            if " " in term or len(chosen) == 3:
                break
    if chosen:
        return " & ".join(t[0].upper() + t[1:] for t in chosen)
    return titles[reps[0]]


def topic_evidence(key, text, phrase):
    """Keep the selected passage and the surrounding text that gives it meaning."""
    clean = " ".join(text.split())
    anchor = clean.index(phrase.removesuffix("…"))
    start = max(0, anchor - 200)
    if start and not clean[start - 1].isspace():
        start = clean.find(" ", start, anchor) + 1 or anchor
    end = start + 360
    snippet = clean[start:end]
    if end < len(clean) and not clean[end].isspace():
        snippet = snippet.rpartition(" ")[0] or snippet
    return {"id": key, "excerpt": snippet.rstrip()}


def connection_summary(title, highlights, rows, titles, terms):
    # Ground the sentence in distinctive passages from two different representatives.
    subject = {word for word in words(title) if word not in STOP}
    shared = Counter(t for k in highlights for t in terms[k] if " " not in t)
    choices = []
    for key in highlights:
        best = []
        for position, phrase in enumerate(passages(rows[key]["extracted_text"])):
            tokens = words(phrase)
            content = {w for w in tokens if w not in STOP}
            if not content or phrase.strip(".,;:").casefold() == title.strip(".,;:").casefold():
                continue
            # Headings can work, but intact statements usually explain a connection better.
            readable = 2 if 5 <= len(tokens) <= 16 else 0
            if phrase[0].isalnum() and len(tokens[-1]) > 1 and not phrase.endswith("…"):
                readable += 1
            if tokens[-1] in {"the", "from", "and", "or", "with", "as", "of"} or len(tokens[-1]) == 1:
                readable -= 3
            if re.search(r"[|@{}]|\.\w+/|[!?]{2,}", phrase):
                readable -= 2
            evidence = sum(1 for w in content if shared[w] > 1)
            score = readable + min(3, evidence) + .8 * len(subject & content) - min(12, position) * .08
            best.append((score, phrase, content))
        choices.append(sorted(best, key=lambda item: (-item[0], item[1]))[:6])

    best_score, result = float("-inf"), None
    for i, first_options in enumerate(choices):
        for j, second_options in enumerate(choices[i + 1:], start=i + 1):
            for first_score, first, left in first_options:
                for second_score, second, right in second_options:
                    overlap = left & right
                    if not overlap or len(overlap) / len(left | right) >= .65:
                        continue
                    # Favor specific shared terms over ubiquitous UI vocabulary.
                    focus = max(sorted(overlap), key=lambda w: (w in subject, len(w)))
                    score = first_score + second_score + min(len(overlap), 3) + (2 if i == 0 else 0)
                    if score > best_score:
                        best_score = score
                        result = focus, [(highlights[i], first), (highlights[j], second)]
    if result:
        focus, pair = result
        summary = f"The captures share a focus on {focus}, from {quoted(pair[0][1])} to {quoted(pair[1][1])}."
    else:
        pair = []
        for key in highlights:
            text = rows[key]["extracted_text"]
            readable = passages(text)
            if not readable:
                # A short diagram heading may be the only readable text in the capture.
                readable = [phrase for line in text.splitlines() for phrase in passages(line, min_words=2)]
            if readable:
                pair.append((key, readable[0]))
            if len(pair) == 2:
                break
        first, second = [key for key, _ in pair] if len(pair) == 2 else highlights[:2]
        summary = f"{quoted(titles[first])} and {quoted(titles[second])} cover related material in {title}."
    return summary, [topic_evidence(key, rows[key]["extracted_text"], phrase) for key, phrase in pair]


def build_topic_graph(screenshots, similarities, feedback):
    rows = {str(row["id"]): row for row in screenshots}
    titles = {k: caption(row) for k, row in rows.items()}
    adjacency = defaultdict(dict)
    edges = []
    for pair in similarities:
        a, b, score = str(pair["source"]), str(pair["target"]), float(pair["similarity"])
        if a not in rows or b not in rows or not math.isfinite(score) or score < MIN_CONNECTION_SIMILARITY:
            continue
        adjacency[a][b] = adjacency[b][a] = score
        edges.append({"source": a, "target": b, "similarity": score})

    representative = group_repeats(rows, adjacency)
    variants = defaultdict(list)
    for key, rep in representative.items():
        variants[rep].append(key)
    neighbors = defaultdict(dict)
    for edge in edges:
        a, b = representative[edge["source"]], representative[edge["target"]]
        if a != b:
            score = max(edge["similarity"], neighbors[a].get(b, 0))
            neighbors[a][b] = neighbors[b][a] = score
    terms = {k: topic_terms(" ".join((rows[k]["title"], rows[k]["why_saved"], rows[k]["extracted_text"]))) for k in variants}
    frequencies = Counter(t for ts in terms.values() for t in ts)
    topics = []
    home_scores = {}
    membership = {}
    for group in group_topics(variants, neighbors):
        if len(group) == 1 and len(variants[next(iter(group))]) == 1:
            continue
        centrality = {key: sum(neighbors[key].get(n, 0) for n in sorted(group) if n != key)
                      / max(len(group) - 1, 1) for key in group}
        order = sorted(group, key=lambda k: (-centrality[k], not bool(rows[k]["title"]), k))
        # A central capture with the owner's note makes a useful entry point to the topic.
        anchor = min(order, key=lambda k: (-(centrality[k] + .055 * bool(rows[k]["why_saved"].strip())), k))
        order.remove(anchor)
        order.insert(0, anchor)
        # Select related yet distinct material. Give relevance more weight, and penalize
        # similarity to already featured screenshots (maximal marginal relevance).
        highlights = [anchor]
        remaining = set(order[1:])
        while remaining and len(highlights) < 5:
            def utility(k):
                relevance = .9 * neighbors[anchor].get(k, 0) + .1 * centrality[k]
                redundancy = max((neighbors[k].get(n, 0) for n in highlights[1:]), default=0)
                return relevance - .25 * max(0, redundancy - MIN_CONNECTION_SIMILARITY)
            best = min(remaining, key=lambda k: (-utility(k), k))
            highlights.append(best)
            remaining.remove(best)

        title = label_topic(order, rows, terms, frequencies, titles)
        if len(highlights) >= 2:
            summary, evidence = connection_summary(title, highlights, rows, titles, terms)
        else:
            summary = f'{len(variants[anchor])} captures share closely matching screenshot text.'
            evidence = []
        members = [member for k in order for member in sorted(variants[k], key=lambda x: (x != k, x))]
        membership.update(dict.fromkeys(members, anchor))
        topics.append({"id": anchor, "title": title, "summary": summary, "evidence": evidence, "members": members,
                       "highlights": highlights, "feedback_state": feedback.get(anchor)})
        # Modest breadth bonus. Duplicate captures never add weight.
        home_scores[anchor] = sum(centrality.values()) / len(order) + .05 * math.log2(min(8, len(order)))

    topics.sort(key=lambda t: (-home_scores[t["id"]], t["id"]))
    home_ids = [t["id"] for t in topics if len(t["highlights"]) > 1 and t["feedback_state"] != "dismissed"][:5]
    nodes = [{"id": k, "title": titles[k], "filename": row["original_name"], "excerpt": excerpt(row["extracted_text"], 360),
              "category": row["category"], "goal_id": str(row["goal_id"]) if row["goal_id"] else None,
              "topic_id": membership.get(k), "representative_id": representative[k], "indexed": row["indexed"]}
             for k, row in rows.items()]
    return {"nodes": nodes, "edges": edges, "topics": topics,
            "home_topic_ids": home_ids, "min_similarity": MIN_CONNECTION_SIMILARITY}


def library_similarities(connection, minimum=MIN_CONNECTION_SIMILARITY):
    return connection.execute("""
        SELECT a.id AS source, b.id AS target, 1 - (a.embedding <=> b.embedding) AS similarity
        FROM screenshots a JOIN screenshots b ON a.id < b.id
        WHERE a.embedding IS NOT NULL AND b.embedding IS NOT NULL
          AND 1 - (a.embedding <=> b.embedding) >= %s
        ORDER BY a.id, b.id
    """, (minimum,)).fetchall()


def library_topics():
    with connect() as connection:
        screenshots = connection.execute("""
            SELECT id, title, original_name, category, goal_id, left(extracted_text, 8000) AS extracted_text,
                   why_saved, embedding IS NOT NULL AS indexed
            FROM screenshots ORDER BY id
        """).fetchall()
        similarities = library_similarities(connection)
        feedback = {str(row["topic_id"]): row["state"] for row in connection.execute("SELECT topic_id, state FROM topic_feedback")}
    return build_topic_graph(screenshots, similarities, feedback)
