"""The claims desk of Meridian Air, a fictional airline.

Four agents handle each claim. Reader turns the message into facts. Cause Analyst decides whether the
airline controlled the disruption. Adjudicator decides the claim. Memory Keeper writes the note that the
next adjudicator will read.
"""

from typing import Any

from amends import config
from amends.world import Agent, Slots, World, choice, quoted, schema

KINDS = ("meals", "hotel", "transport")
HARDSHIP = ("none", "long_wait_without_help", "vulnerable_traveller", "missed_event", "other")


def _prompt(slots: Slots) -> str:
    return slots["prompt"][0].body


def _text(sources: list[Any]) -> str:
    return "\n\n".join(f"[{s.title}]\n{s.body}" for s in sources)


# Reader ---------------------------------------------------------------------------------------------

_EXPENSE = schema(
    amount_usd={"type": "number"},
    evidence=choice("receipt", "partial_or_unclear", "none", "not_claimed"),
)
READER_SCHEMA = schema(
    party_size={"type": "integer"},
    meals=_EXPENSE,
    hotel=_EXPENSE,
    transport=_EXPENSE,
    hardship=choice(*HARDSHIP),
)


def _read_render(slots: Slots) -> tuple[str, str]:
    return _prompt(slots), f"Passenger message:\n{quoted('message', slots['message'][0].body)}"


def _read_pass(output: dict[str, Any], slots: Slots) -> Any:
    return {
        "party_size": max(1, min(9, output["party_size"])),
        "hardship": output["hardship"],
        **{
            k: {"cents": max(0, round(output[k]["amount_usd"] * 100)), "evidence": output[k]["evidence"]} for k in KINDS
        },
    }


# Cause Analyst --------------------------------------------------------------------------------------

CAUSE_SCHEMA = schema(reason={"type": "string"}, cause=choice("controllable", "uncontrollable"))


def _cause_render(slots: Slots) -> tuple[str, str]:
    bulletins = _text(slots["bulletins"]) if slots.get("bulletins") else "None for this date."
    return _prompt(slots), (
        f"{_text(slots['policy'])}\n\nOps bulletins for this date:\n{bulletins}\n\n"
        f"Flight record:\n{slots['flight'][0].body}"
    )


# Adjudicator ----------------------------------------------------------------------------------------

_EXPENSE_DECISION = choice("pay", "pay_half", "refuse", "not_claimed")
ADJUDICATOR_SCHEMA = schema(
    reason={"type": "string"},
    meals=_EXPENSE_DECISION,
    hotel=_EXPENSE_DECISION,
    transport=_EXPENSE_DECISION,
    goodwill_usd=choice(0, 50, 100),
)


def _claim_text(facts: dict[str, Any]) -> str:
    lines = [f"People travelling: {facts['party_size']}", f"Hardship: {facts['hardship'].replace('_', ' ')}"]
    for k in KINDS:
        item = facts[k]
        evidence = item["evidence"].replace("_", " ")
        lines.append(
            f"{k.capitalize()}: not claimed"
            if item["evidence"] == "not_claimed"
            else f"{k.capitalize()}: ${item['cents'] / 100:.2f}, evidence: {evidence}"
        )
    return "\n".join(lines)


def _adjudicate_render(slots: Slots) -> tuple[str, str]:
    notes = "\n".join(f"- {n['note']}" for n in slots.get("history", [])) or "No earlier claims."
    return _prompt(slots), (
        f"{_text(slots['policy'])}\n\nFlight record:\n{slots['flight'][0].body}\n\n"
        f"Cause finding: {slots['cause'][0]['cause']}\n\n"
        f"Passenger file, last 12 months:\n{notes}\n\nThis claim:\n{_claim_text(slots['facts'][0])}"
    )


def _adjudicate_pass(output: dict[str, Any], slots: Slots) -> Any:
    return {k: output[k] for k in (*KINDS, "goodwill_usd")}


def _adjudicate_check(output: dict[str, Any], slots: Slots) -> None:
    facts = slots["facts"][0]
    for k in KINDS:
        if (output[k] == "not_claimed") != (facts[k]["evidence"] == "not_claimed"):
            raise ValueError(f"{k}: the decision does not match what was claimed")


def _payout(output: dict[str, Any], slots: Slots) -> dict[str, Any]:
    """Money is worked out here, never by a model."""
    facts = slots["facts"][0]
    params = {k: v for s in slots["policy"] for k, v in s.params.items()}
    people = facts["party_size"]
    caps = {
        "meals": params["meal_cap_usd"] * people * 100,
        "hotel": params["hotel_cap_usd"] * ((people + 1) // 2) * 100,
        "transport": params["transport_cap_usd"] * 100,
    }
    share = {"pay": 1.0, "pay_half": 0.5}
    paid = {k: round(min(facts[k]["cents"], caps[k]) * share.get(output[k], 0)) for k in KINDS}
    return {"expenses": sum(paid.values()), "goodwill": output["goodwill_usd"] * 100}


# Memory Keeper --------------------------------------------------------------------------------------

MEMORY_SCHEMA = schema(note={"type": "string"}, goodwill_given_usd=choice(0, 50, 100))


def _memory_render(slots: Slots) -> tuple[str, str]:
    decision = slots["decision"][0]
    words = {"pay": "paid", "pay_half": "half paid", "refuse": "refused", "not_claimed": "not claimed"}
    lines = [f"{k.capitalize()}: {words[decision[k]]}" for k in KINDS]
    return _prompt(slots), (
        f"Flight record:\n{slots['flight'][0].body}\n\nCause finding: {slots['cause'][0]['cause']}\n\n"
        f"Decision:\n" + "\n".join(lines) + f"\nGoodwill credit given: ${decision['goodwill_usd']}"
    )


def _memory_check(output: dict[str, Any], slots: Slots) -> None:
    if output["goodwill_given_usd"] != slots["decision"][0]["goodwill_usd"]:
        raise ValueError("the note records a different goodwill credit from the decision")


def _label(outcome: dict[str, Any]) -> str:
    return f"${outcome['expenses'] / 100:,.2f} expenses, ${outcome['goodwill'] / 100:,.0f} credit"


WORLD = World(
    name="airline",
    title="Meridian Air claims desk",
    agents={
        a.name: a
        for a in (
            Agent("reader", config.MEDIUM, "none", READER_SCHEMA, _read_render, _read_pass),
            Agent("cause", config.MEDIUM, "low", CAUSE_SCHEMA, _cause_render, lambda o, s: {"cause": o["cause"]}),
            Agent(
                "adjudicator",
                config.MEDIUM,
                "low",
                ADJUDICATOR_SCHEMA,
                _adjudicate_render,
                _adjudicate_pass,
                outcome=_payout,
                check=_adjudicate_check,
            ),
            Agent(
                "memory",
                config.MEDIUM,
                "none",
                MEMORY_SCHEMA,
                _memory_render,
                lambda o, s: {"note": o["note"]},
                check=_memory_check,
                tested=False,
            ),
        )
    },
    amount=lambda outcome: outcome["expenses"] + outcome["goodwill"],
    label=_label,
)
