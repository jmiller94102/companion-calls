"""The sim run views (milestone C5): every mission, and how closely the judge agrees with people.

The agreement figure is worked out here, in plain code."""
import decimal
import fractions

from fastapi import Request

from dashboard import queries
from db import contract

# column in human_labels and judge_reviews, heading
SCORES = (("empathy", "Empathy"), ("listening", "Listening"),
          ("question_quality", "Question quality"), ("move_fit", "Move fit"),
          ("mission_progress", "Mission progress"))


def kappa(pairs):
    """Weighted Cohen's kappa with quadratic weights, as text to 2 places; halves go away
    from zero, as SQL's round() does. None when both sides only ever gave one same score."""
    n = len(pairs)
    observed = sum((human - judged) ** 2 for human, judged in pairs)
    chance = sum((human - judged) ** 2 for human, _ in pairs for _, judged in pairs)
    if not chance:
        return None
    value = 1 - fractions.Fraction(n * observed, chance)
    exact = decimal.Decimal(value.numerator) / decimal.Decimal(value.denominator)
    return str(+exact.quantize(decimal.Decimal("0.01"), decimal.ROUND_HALF_UP))  # + drops "-0.00"


def figure(key, label, pairs):
    return {"key": key, "label": label, "n": len(pairs), "kappa": kappa(pairs),
            "same": len([1 for human, judged in pairs if human == judged])}


def compared(rows):
    """One figure for all quality scores together, then one for each. A score that either side
    left empty is left out."""
    pairs = {column: [(r[column], r[f"judged_{column}"]) for r in rows
                      if r[column] is not None and r[f"judged_{column}"] is not None]
             for column, _ in SCORES}
    used = [r for r in rows if any(r[c] is not None and r[f"judged_{c}"] is not None
                                   for c, _ in SCORES)]
    everything = [pair for column, _ in SCORES for pair in pairs[column]]
    return {"calls": len({r["call_id"] for r in used}),
            "labelers": len({r["labeler"] for r in used}),
            "figures": [figure("all", "All quality scores", everything)]
            + [figure(column, label, pairs[column]) for column, label in SCORES]
            if used else []}


def agreement(conn, sources):
    """Each source is compared on its own, so a sim label never joins a live figure. `split`
    says the mode reads more than one, and each block must then name its source."""
    rows = queries.rating_pairs(conn, sources)
    groups = [dict(compared([r for r in rows if r["data_source"] == source]), data_source=source)
              for source in sources]
    return {"groups": [g for g in groups if g["figures"]], "split": len(sources) > 1}


def mission_list(conn, sources):
    goals = {}
    for goal in queries.mission_goals(conn, sources):
        goals.setdefault(goal["mission_id"], []).append(goal)
    return [dict(m, goals=goals.get(m["id"], [])) for m in queries.missions(conn, sources)]


def add_routes(app, page, url, sources):
    @app.get("/missions")
    def missions(request: Request):
        with contract.connect(url) as conn:
            found = mission_list(conn, sources())
        return page(request, "Missions", "missions.html", shell="app", missions=found)

    @app.get("/agreement")
    def ratings_agreement(request: Request):
        with contract.connect(url) as conn:
            found = agreement(conn, sources())
        return page(request, "Ratings agreement", "agreement.html", shell="app", **found)
