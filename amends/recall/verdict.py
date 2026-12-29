"""From repeated answers in two worlds to a verdict about one step. Pure functions, no I/O."""

from collections import Counter
from dataclasses import dataclass
from typing import Literal

Verdict = Literal["unaffected", "changed", "unstable"]


@dataclass(frozen=True)
class Look:
    """How many answers to collect before looking, and how much of the error budget to spend."""

    corrected: int
    control: int  # includes the recorded answer, which is one honest draw from the original world
    q: float


@dataclass(frozen=True)
class Rules:
    first: int = 2  # corrected answers before the first look
    looks: tuple[Look, ...] = (Look(5, 5, 0.02), Look(8, 8, 0.02), Look(12, 12, 0.01))
    steady: float = 0.75  # share of answers that must agree before an answer counts as settled

    @property
    def fdr(self) -> float:
        return sum(look.q for look in self.looks)


DEFAULT = Rules()


@dataclass
class Hands:
    """The answers seen so far for one step."""

    recorded: str
    corrected: list[str]
    control: list[str]  # control[0] is the recorded answer

    def share(self, world: list[str]) -> float:
        return world.count(self.recorded) / len(world)

    @property
    def mode(self) -> str:
        counts = Counter(self.corrected)
        return min(counts, key=lambda k: (-counts[k], k))

    @property
    def clear(self) -> bool:
        """Is there one obvious corrected answer?"""
        return self.corrected.count(self.mode) / len(self.corrected) >= DEFAULT.steady


def first_look(hands: Hands) -> Verdict | None:
    """The corrected world keeps giving the answer the person already has: stop."""
    return "unaffected" if all(k == hands.recorded for k in hands.corrected) else None


def later_look(hands: Hands, *, real: bool, last: bool, rules: Rules = DEFAULT) -> Verdict | None:
    """`real` says that the gap between the two worlds passed the test at this look."""
    corrected, control = hands.share(hands.corrected), hands.share(hands.control)
    if real and hands.mode != hands.recorded:
        return "changed"
    if corrected >= rules.steady and (control >= rules.steady or real):
        return "unaffected"
    return "unstable" if last else None
