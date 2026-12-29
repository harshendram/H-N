"""Walk the public site the way a visitor does: edit a rule, recall, look at one person, approve, get paid.

    python scripts/smoke.py https://... [--crash]

Uses only the public API. Exits with an error if any step does not do what the page promises.
"""

import sys
import time

import httpx


def main(url: str, crash: bool) -> None:
    site = httpx.Client(base_url=url, timeout=30)

    def get(path: str) -> dict:
        reply = site.get(path)
        reply.raise_for_status()
        return reply.json()

    (rule,) = (s for s in get("/api/worlds/airline/sources") if s["id"] == "policy/expenses")
    old = "more than 4 hours"
    assert old in rule["body"], "the meal rule has moved"
    ask = {"world": "airline", "source_id": rule["id"], "body": rule["body"].replace(old, "more than 3 hours", 1)}
    began = time.monotonic()
    made = site.post("/api/recalls", json=ask | {"people": 10, "crash": crash})
    made.raise_for_status()
    recall = f"/api/recalls/{made.json()['id']}"
    print("started", recall, flush=True)
    while (state := get(recall))["status"] not in ("review", "failed"):
        time.sleep(1.5)
    print(f"{state['status']} after {time.monotonic() - began:.0f}s, attempts {state['attempts']}, {state['stats']}")
    assert state["status"] == "review", state["error"]
    assert state["attempts"] == (2 if crash else 1)
    remedies = get(f"{recall}/remedies")
    for group in remedies["groups"]:
        print(f"  {group['group']}: {len(group['people'])} people, {group['total']}")
    if remedies["groups"]:
        group = remedies["groups"][0]
        person = get(f"{recall}/people/{group['people'][0]['id']}")
        print("  first person has", len(person["steps"]), "steps")
        approval = {"group": group["group"], "seal": group["seal"], "crash": crash}
        site.post(f"{recall}/approve", json=approval).raise_for_status()
        # Wait until every order is noted down as paid, not only until the bank has paid. After a crash, that is
        # later: the orders are sent a second time, and that is the moment when a careless system pays twice.
        while True:
            now = get(f"{recall}/remedies")
            states = next(g["states"] for g in now["groups"] if g["group"] == group["group"])
            if states.get("paid") == len(group["people"]):
                break
            assert time.monotonic() - began < 400, now["bank"]
            time.sleep(1)
        bank = now["bank"]
        assert bank["paid"] == len(group["people"]) and bank["twice"] == 0, bank
        assert not crash or bank["sent"] > bank["paid"], "the crash did not happen"
        print("  bank:", bank)
    print("ok")


if __name__ == "__main__":
    main(sys.argv[1], "--crash" in sys.argv)
