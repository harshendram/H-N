"""Invent passengers and claims for the real flights. The facts come from code, the wording from a model.

python -m worlds.airline.claims
"""

import asyncio
import json
import random
from pathlib import Path

from amends import config, db
from amends.runtime.model import AzureModel
from amends.world import Request, schema

FLIGHTS = Path("data/airline/flights.json")
OUT = Path("data/airline/claims.json")

FIRST = (
    "Amara Bilal Chloe Dario Elena Farid Grace Hiro Imani Jonas Keiko Liam Mei Noor Oscar Priya Quinn Rosa Samir "
    "Tessa Uma Viktor Wen Ximena Yusuf Zoe Aditi Bruno Carmen Diego Esther Femi Gita Hugo Ines Jamal Kavya Lucia "
    "Mateo Nadia Omar Petra Rahul Sofia Tomas Vera"
).split()
LAST = (
    "Abara Bennett Castillo Dhar Eriksen Farouk Garcia Haddad Ibarra Jensen Kaur Lindqvist Mbeki Nakamura Okafor "
    "Petrov Quintero Rossi Silva Tanaka Ueda Varga Walsh Xu Yilmaz Zapata Acheampong Bauer Cohen Duarte Fischer "
    "Gupta Hansen Iyer Kowalski Larsen Moreau Novak Osei Park"
).split()
STYLES = [
    "short and blunt", "polite and detailed", "angry", "typed on a phone, a few typos", "formal letter",
    "rambling, facts scattered", "matter of fact", "tired and sad", "second language English, clear enough",
]  # fmt: skip


def _cents(rng: random.Random, low: float, high: float) -> float:
    return round(rng.uniform(low, high) + rng.choice([0, 0.5, 0.25, 0.99]) - 0.5, 2)


def _facts(rng: random.Random, flight: dict, *, repeat: bool) -> dict:
    party = rng.choices([1, 2, 3, 4], [58, 26, 9, 7])[0]
    evidence = lambda: rng.choices(["receipt", "partial_or_unclear", "none"], [72, 16, 12])[0]  # noqa: E731
    overnight = flight["cancelled"] or flight["delay_min"] > 420 or int(flight["departs"][:2]) >= 19
    hotel = overnight and rng.random() < (0.72 if flight["cancelled"] else 0.5)
    serious, some = (0.42, 0.18) if repeat else (0.16, 0.22)
    roll = rng.random()
    if roll < serious:
        hardship = rng.choice(["long_wait_without_help", "vulnerable_traveller"])
    elif roll < serious + some:
        hardship = "missed_event"
    else:
        hardship = "none"
    facts = {
        "party_size": party,
        "meals": {"usd": _cents(rng, 11, 34) * party, "evidence": evidence()} if rng.random() < 0.9 else None,
        "hotel": {"usd": _cents(rng, 95, 245) * ((party + 1) // 2), "evidence": evidence()} if hotel else None,
        "transport": {"usd": _cents(rng, 14, 72), "evidence": evidence()} if hotel and rng.random() < 0.6 else None,
        "hardship": hardship,
        "style": rng.choice(STYLES),
    }
    if not any(facts[k] for k in ("meals", "hotel", "transport")):
        facts["meals"] = {"usd": _cents(rng, 11, 30) * party, "evidence": "receipt"}
    for k in ("meals", "hotel", "transport"):
        if facts[k]:
            facts[k]["usd"] = round(facts[k]["usd"], 2)
    return facts


def invent(seed: int = 719) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    flights = json.loads(FLIGHTS.read_text(encoding="utf-8"))
    names = [f"{a} {b}" for a in FIRST for b in LAST]
    rng.shuffle(names)
    people: list[dict] = []
    claims: list[dict] = []

    def person() -> str:
        people.append({"id": f"p{len(people) + 1:03d}", "name": names[len(people)]})
        return people[-1]["id"]

    def claim(who: str, flight: dict, *, repeat: bool = False) -> None:
        claims.append({
            "person": who, "flight": flight["id"], "day": flight["day"],
            "decided_day": min(31, flight["day"] + rng.choice([1, 1, 2])),
            "facts": _facts(rng, flight, repeat=repeat),
        })  # fmt: skip

    early = [f for f in flights if f["day"] <= 18]
    window = [f for f in flights if 19 <= f["day"] <= 23]
    late = [f for f in flights if f["day"] >= 26]
    early_people = [person() for _ in range(110)]
    for who in early_people:
        claim(who, rng.choice(early))
    outage = [f for f in window if f["outage"]]
    other = [f for f in window if not f["outage"]]
    outage_people = [person() for _ in range(165)]
    for i, who in enumerate(outage_people):
        claim(who, outage[i % len(outage)])
    for _ in range(45):
        claim(person(), rng.choice(other))
    # People who fly again a week later. Over-represented on purpose: only they can show an effect on later claims.
    for who in rng.sample(outage_people, 105):
        claim(who, rng.choice(late), repeat=True)
    for who in rng.sample(early_people, 25):
        claim(who, rng.choice(late), repeat=True)
    while len(claims) < 600:
        claim(person(), rng.choice(late))
    claims.sort(key=lambda c: (c["decided_day"], c["day"], c["person"]))
    for i, c in enumerate(claims):
        c["id"] = f"c{i + 1:03d}"
    return people, claims


WRITER = (
    "You write realistic messages from airline passengers to an airline's claims team, for a software "
    "demonstration. For each numbered brief write one message of 25 to 90 words in the style given. State every "
    "expense with its amount and what evidence the passenger has. Describe the hardship in the passenger's own "
    "words if there is one; if it is 'none', do not mention any. State how many people travelled together. Do not "
    "use the category names from the brief. Do not name an airline. Do not ask for a goodwill credit."
)


def _brief(i: int, claim: dict, flight: dict) -> str:
    f = claim["facts"]
    what = (
        "cancelled"
        if flight["cancelled"]
        else f"arrived {flight['delay_min'] // 60} h {flight['delay_min'] % 60} min late"
    )
    spent = "; ".join(
        f"{k}: ${f[k]['usd']:.2f}, evidence: {f[k]['evidence'].replace('_', ' ')}"
        for k in ("meals", "hotel", "transport")
        if f[k]
    )
    return (
        f"{i}. Flight from {flight['from_city']} to {flight['to_city']} on {flight['day']} July, {what}. "
        f"People: {f['party_size']}. Expenses: {spent}. Hardship: {f['hardship'].replace('_', ' ')}. Style: {f['style']}."
    )


async def main() -> None:
    people, claims = invent()
    flights = {f["id"]: f for f in json.loads(FLIGHTS.read_text(encoding="utf-8"))}
    pool = await db.connect()
    await db.migrate(pool)
    model = AzureModel(pool)
    size = 10

    async def write(group: list[dict]) -> None:
        user = "\n".join(_brief(i + 1, c, flights[c["flight"]]) for i, c in enumerate(group))
        shape = schema(messages={"type": "array", "items": {"type": "string"}})
        for _ in range(4):
            reply = await model.answer(Request(config.MEDIUM, "none", WRITER, user, shape), purpose="build")
            if len(reply.output["messages"]) == len(group):
                for c, text in zip(group, reply.output["messages"], strict=True):
                    c["message"] = text.strip()
                return
        raise RuntimeError("the writer kept returning the wrong number of messages")

    await asyncio.gather(*(write(claims[i : i + size]) for i in range(0, len(claims), size)))
    OUT.write_text(
        json.dumps({"people": people, "claims": claims}, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n"
    )
    print(len(people), "people,", len(claims), "claims")
    await model.close()
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
