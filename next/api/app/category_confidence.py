"""Pick a bounded category rule by replaying the owner's decisions, without self-matches."""

from collections import defaultdict

MIN_EXAMPLES = 5
MIN_FOR_RELAXING = 8
# Minimum score and lead over the second category. Scores are ranking weights,
# not probabilities. Strong evidence is required in every mode.
LEVELS = {
    "standard": (0.0, .10),
    "careful": (.65, .16),
    "strict": (.85, .20),
    "supported": (0.0, .10),
}


def qualifies(match, lead, level):
    floor, margin = LEVELS[level]
    evidence = match["strong"] or (level == "supported" and match["supported"])
    return bool(evidence and match["score"] >= floor and lead >= margin)


def evaluate(samples, level):
    correct = wrong = missed = 0
    for expected, winner, lead in samples:
        would_file = winner is not None and qualifies(winner, lead, level)
        if expected:
            if would_file:
                correct += 1
            else:
                missed += 1
        elif would_file:
            wrong += 1
    return {"matched": correct, "missed": missed, "incorrect": wrong}


def select_policy(samples):
    positive = sum(expected for expected, _, _ in samples)
    negative = len(samples) - positive
    base = evaluate(samples, "standard")
    level, chosen = "standard", base
    ready = min(positive, negative) >= MIN_EXAMPLES
    if ready:
        # Prefer review over a false assignment. On ties keep the simpler rule.
        def cost(metrics):
            return metrics["missed"] + 3 * metrics["incorrect"]

        for candidate in ("careful", "strict"):
            result = evaluate(samples, candidate)
            if cost(result) < cost(chosen):
                level, chosen = candidate, result
        if min(positive, negative) >= MIN_FOR_RELAXING and not base["incorrect"]:
            result = evaluate(samples, "supported")
            if not result["incorrect"] and result["matched"] >= base["matched"] + 2:
                level, chosen = "supported", result
    floor, margin = LEVELS[level]
    return {"level": level, "ready": ready, "positive": positive, "negative": negative,
            "minimum": MIN_EXAMPLES, "floor": floor, "margin": margin,
            "example_similarity": .70 if level == "supported" else .74,
            "baseline": base, "replay": chosen}


def calibrate(names, cases):
    """Each screenshot contributes at most once per category, including after corrections."""
    samples = defaultdict(list)
    for confirmed, rejected, candidates in cases:
        winner = candidates[0] if candidates else None
        lead = winner["score"] - candidates[1]["score"] if len(candidates) > 1 else float("inf")
        for name in names:
            if confirmed is None and name not in rejected:
                continue
            choice = winner if winner and winner["category"] == name else None
            samples[name].append((confirmed == name, choice, lead))
    return {name: select_policy(samples[name]) for name in names}
