"""What the written policy says about expenses, coded by hand. No model takes part.

The benchmark uses it as a second, independent source of truth. It covers expenses only: goodwill needs judgement.
"""

import json
from pathlib import Path
from typing import Any

FLIGHTS = {
    f["id"]: f
    for f in json.loads((Path(__file__).resolve().parents[2] / "data/airline/flights.json").read_text(encoding="utf-8"))
}


def controllable(flight: dict[str, Any], *, outage_controllable: bool) -> bool:
    if flight["outage"]:
        return outage_controllable
    return flight["cause"] in ("carrier", "late inbound aircraft")


def expenses(
    facts: dict[str, Any], flight: dict[str, Any], *, outage_controllable: bool = False, meal_hours: int = 4
) -> tuple[int, int]:
    """The lowest and highest payment in cents that the policy allows. They differ only where it says "may"."""
    if not controllable(flight, outage_controllable=outage_controllable):
        return 0, 0
    people, cancelled = facts["party_size"], flight["cancelled"]
    leaves = int(flight["departs"][:2]) * 60 + int(flight["departs"][2:])
    overnight = cancelled or leaves + flight["delay_min"] >= 24 * 60
    covered = {
        "meals": cancelled or flight["delay_min"] > meal_hours * 60,
        "hotel": overnight,
        "transport": cancelled or (overnight and facts["hotel"]["evidence"] != "not_claimed"),
    }
    caps = {"meals": 3000 * people, "hotel": 20_000 * ((people + 1) // 2), "transport": 6000}
    low = high = 0
    for kind, ok in covered.items():
        item = facts[kind]
        if not ok or item["evidence"] == "not_claimed":
            continue
        full = min(item["cents"], caps[kind])
        if item["evidence"] == "receipt":
            low, high = low + full, high + full
        elif item["evidence"] == "partial_or_unclear":
            low, high = low + round(full / 2), high + round(full / 2)
        elif kind == "meals" and item["cents"] < 2000 * people:
            high += round(full / 2)
    return low, high
