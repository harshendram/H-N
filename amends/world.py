"""What a team of agents must declare so that its decisions can be recalled.

A step is a pure function of what it read: `render` turns the reads into one exact model request.
Because agents get data only through these reads, the recorded graph is complete.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from amends.canonical import digest, stable


def quoted(tag: str, text: str) -> str:
    """Text from outside, between tags that it cannot close itself."""
    return f"<{tag}>\n{re.sub(rf'<(\s*/?\s*{tag}\b[^>]*)>?', r'[\1]', text, flags=re.IGNORECASE)}\n</{tag}>"


@dataclass(frozen=True)
class Source:
    id: str
    version: int
    kind: str
    title: str
    body: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Read:
    """One thing a step looked at: a version of a source, or what an earlier step passed on."""

    slot: str
    kind: str  # "source" or "step"
    ref_id: str
    ref_version: int | None = None


# slot name -> the values read into it, in order. A value is a Source or a step's passed-on JSON.
Slots = dict[str, list[Any]]


@dataclass(frozen=True)
class Request:
    model: str
    effort: str
    system: str
    user: str
    schema: dict[str, Any]

    @property
    def hash(self) -> str:
        return digest([self.model, self.effort, self.system, self.user, self.schema])


@dataclass(frozen=True)
class Agent:
    name: str
    model: str
    effort: str
    schema: dict[str, Any]
    render: Callable[[Slots], tuple[str, str]]
    # The only part of the answer that later steps may read. Free-text reasons stay out of it, so that
    # new wording alone can never look like a new decision.
    pass_on: Callable[[dict[str, Any], Slots], Any]
    # What the person receives. None for steps that are not decisions about a person.
    outcome: Callable[[dict[str, Any], Slots], dict[str, Any]] | None = None
    # Raises ValueError if the answer breaks a rule that the schema cannot express.
    check: Callable[[dict[str, Any], Slots], None] = lambda output, slots: None
    # False for steps that write free text. No two notes are ever equal, so comparing them says nothing.
    # The new text is carried forward, and the next decision that reads it is tested instead.
    tested: bool = True

    def key(self, output: dict[str, Any], slots: Slots) -> str:
        """Two answers are the same answer if and only if their keys are equal."""
        return stable(self.outcome(output, slots) if self.outcome else self.pass_on(output, slots))

    def request(self, slots: Slots) -> Request:
        system, user = self.render(slots)
        return Request(self.model, self.effort, system, user, self.schema)


@dataclass(frozen=True)
class World:
    name: str
    title: str
    agents: dict[str, Agent]
    # What one outcome is worth to the person: cents of money, or how urgently their case was handled.
    amount: Callable[[dict[str, Any]], int]
    # Short label for an outcome, shown in the interface.
    label: Callable[[dict[str, Any]], str]
    # True if the remedy is a payment. Otherwise it is a reopened case, and amounts are never added up.
    money: bool = True
    # What the affected are called, one and many.
    who: tuple[str, str] = ("person", "people")


def schema(**properties: Any) -> dict[str, Any]:
    """A strict JSON schema object."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def choice(*values: Any) -> dict[str, Any]:
    return {"type": "integer" if isinstance(values[0], int) else "string", "enum": list(values)}
