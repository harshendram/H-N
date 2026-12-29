"""One remedy per person. All amounts are worked out here, by code."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from amends.canonical import digest
from amends.ledger import Step
from amends.recall.engine import Settled
from amends.world import World


@dataclass
class Remedy:
    subject_id: str
    amount: int = 0  # cents, or the number of cases to reopen
    group: str = ""  # direct, knock_on, both, no_payment, needs_person
    state: str = "draft"
    lines: list[dict[str, Any]] = field(default_factory=list)


def plan(world: World, steps: dict[str, Step], settled: Iterable[Settled]) -> list[Remedy]:
    """Turn verdicts into remedies. People whose decisions did not change do not appear at all."""
    people: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in settled:
        step = steps[s.step_id]
        if step.outcome is None or s.verdict not in ("changed", "unstable", "cannot_replay"):
            continue
        received = world.amount(step.outcome)
        sure = s.verdict == "changed" and s.evidence.get("clear", False)
        due = world.amount(s.outcome) if s.outcome is not None else received
        people[step.subject_id].append(
            {
                "step": s.step_id, "case": step.case_id, "verdict": s.verdict, "via": s.via, "sure": sure,
                "received": received, "due": due, "from": step.outcome, "to": s.outcome,
            }
        )  # fmt: skip
    return [_net(world, who, lines) for who, lines in sorted(people.items())]


def _net(world: World, who: str, lines: list[dict[str, Any]]) -> Remedy:
    lines.sort(key=lambda x: x["case"])
    gaps = [x["due"] - x["received"] for x in lines if x["sure"]]
    owed = sum(gaps) if world.money else sum(g > 0 for g in gaps)
    if not all(x["sure"] for x in lines):
        return Remedy(who, max(owed, 0), "needs_person", "needs_person", lines)
    if owed <= 0:  # the person was given too much; nothing is ever taken back
        return Remedy(who, 0, "no_payment", "no_payment", lines)
    vias = {x["via"] for x in lines if (x["due"] != x["received"] if world.money else x["due"] > x["received"])}
    return Remedy(who, owed, "both" if len(vias) == 2 else vias.pop(), "draft", lines)


def seal(rows: Iterable[tuple[str, int]]) -> str:
    """The exact list a person approves. If one name or amount changes, the approval no longer fits."""
    return digest(sorted([list(r) for r in rows]))
