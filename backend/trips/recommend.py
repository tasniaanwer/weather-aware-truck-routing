"""Rank routes by the brief's preference order."""
from .risk import Level


def _no_travel_miles(route):
    return route["miles_by_level"][Level.NO_TRAVEL.name]


def rank_key(route):
    """No Travel miles come first: a closed road is worse than any Severe mileage.

    Miles are compared whole and average risk to the two decimals the driver
    sees, so a route never wins on a difference that is not on screen.
    """
    miles = route["miles_by_level"]
    return (
        round(_no_travel_miles(route)),
        round(miles[Level.SEVERE.name]),
        round(miles[Level.HIGH.name]),
        round(route["average_risk"], 2),
        route["duration_s"],
    )


LEVEL_NAMES = ("No Travel", "Severe", "High-risk")


def _reason(best, runner_up):
    for i, (a, b) in enumerate(zip(rank_key(best), rank_key(runner_up))):
        if a == b:
            continue
        if i < 3:
            return f"Fewest {LEVEL_NAMES[i]} miles: {a:,} against {b:,} on the next best route."
        if i == 3:
            return (
                "Equal on Severe and High miles, with lower average risk: "
                f"{a:.2f} against {b:.2f}."
            )
        minutes = max(1, round((b - a) / 60))
        saving = f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
        return f"Weather risk matches the next best route, and this one is {saving} faster."
    return "Equal to the next best route on risk and time."


def recommend(routes):
    """Return (ranked route ids, recommendation)."""
    # Any No Travel checkpoint blocks a route, even one covering under half a mile.
    ranked = sorted(routes, key=lambda r: (_no_travel_miles(r) > 0, rank_key(r)))
    best, others = ranked[0], ranked[1:]
    chosen = best["id"]
    if _no_travel_miles(best):
        chosen = None
        reason = (
            "Every route meets No Travel conditions at this departure time. "
            "Change the departure time or reduce the load."
        )
    elif not others:
        reason = "The only route found for this trip."
    elif _no_travel_miles(others[0]):
        reason = "The only route without a No Travel stretch."
    else:
        reason = _reason(best, others[0])
    recommendation = {"route_id": chosen, "reason": reason, "distances": None}
    if chosen and others and not _no_travel_miles(others[0]):
        recommendation["distances"] = _distances(best, others[0])
    return [r["id"] for r in ranked], recommendation


def _distances(best, runner_up):
    """The figures behind a reason that compares distances, so the page can show them in
    the driver's units."""
    for i, (a, b) in enumerate(zip(rank_key(best), rank_key(runner_up))):
        if a != b:
            return {"level": LEVEL_NAMES[i], "best_mi": a, "next_mi": b} if i < 3 else None
    return None
