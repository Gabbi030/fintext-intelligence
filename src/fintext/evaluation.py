"""Stance evaluation only from explicit human records, never from task placeholders."""
from .quality import LABELS

METRICS = ("Accuracy", "Precision", "Recall", "F1", "Cohen's Kappa")
CLASSES = sorted(LABELS["stance_llm"] - {"unclear"})


def evaluate(predictions, human_labels=(), adjudications=()):
    """Macro P/R/F1 over represented classes. Kappa needs independent paired raters."""
    result = dict.fromkeys(METRICS, "TBD")
    raters, truth = {}, {}
    for r in human_labels:
        if (r.get("source") != "human" or r.get("independent") is not True
                or not r.get("rater") or r.get("stance") not in CLASSES):
            continue
        pair = raters.setdefault(r["doc_id"], {})
        if r["rater"] in pair:
            raise ValueError("Duplicate rater")
        pair[r["rater"]] = r["stance"]
    for r in adjudications:
        if (r.get("source") == "human_adjudication" and r.get("verified") is True
                and r.get("adjudicator") and r.get("stance") in CLASSES):
            if r["doc_id"] in truth:
                raise ValueError("Ambiguous reference")
            truth[r["doc_id"]] = r["stance"]

    guesses = {}
    for row in predictions:
        key = row["doc_id"]
        if key in truth and row["stance_llm"] in CLASSES:
            if key in guesses:
                raise ValueError("Expected unique predictions")
            guesses[key] = row["stance_llm"]
    if guesses:
        matches = sum(truth[k] == v for k, v in guesses.items())
        result["Accuracy"] = matches / len(guesses)
        scores = []
        for label in CLASSES:
            tp = sum(v == truth[k] == label for k, v in guesses.items())
            actual = sum(truth[k] == label for k in guesses)
            predicted = sum(v == label for v in guesses.values())
            if actual + predicted:
                scores.append((tp / max(1, predicted), tp / max(1, actual), 2*tp / (actual + predicted)))
        for name, values in zip(METRICS[1:4], zip(*scores)):
            result[name] = sum(values) / len(values)

    people = sorted({person for pair in raters.values() for person in pair})
    if len(people) == 2:
        pairs = [(pair[people[0]], pair[people[1]]) for pair in raters.values() if len(pair) == 2]
        if pairs:
            n = len(pairs)
            observed = sum(a == b for a, b in pairs) / n
            left, right = zip(*pairs)
            chance = sum(left.count(c)*right.count(c) for c in CLASSES) / n**2
            if chance < 1:
                result["Cohen's Kappa"] = (observed - chance) / (1 - chance)
    return result
