"""Collect the totals of the five shared recalls from the public site. Needs no key and no database.

python -m bench.recalls https://tj9tcc0043.execute-api.us-east-1.amazonaws.com
"""

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

RECALLS = {
    "airline-outage": "airline-outage-a320",
    "airline-meals": "airline-meals-9798",
    "airline-wording": "airline-wording-2471",
    "airline-prompt": "airline-prompt-a0a3",
    "patchdesk-december": "patchdesk-december-3a9e",
}
OUT = Path("bench/results/recalls.json")


def totals(recall: dict[str, Any], decisions: set[str]) -> dict[str, Any]:
    last: dict[str, tuple[str, str]] = {}
    for event in recall["events"]:
        for step, verdict, via in event.get("settled", []) if event["kind"] == "settled" else []:
            if step in decisions:
                last[step] = (verdict, via)
    verdicts = Counter(v for v, _ in last.values())
    later = Counter(v for v, via in last.values() if via == "knock_on")
    stats, audit = recall["stats"], recall["stats"]["audit"]
    return {
        "recall": recall["id"], "decisions": len(last), "changed": verdicts["changed"],
        "unclear": verdicts["unstable"] + verdicts["cannot_replay"],
        "same": verdicts["unaffected"] + verdicts["same_input"],
        "later": later.total(), "later_changed": later["changed"],
        "later_unclear": later["unstable"] + later["cannot_replay"],
        "people_owed": stats.get("people_owed", 0), "owed": stats.get("owed", 0),
        "seconds": stats["seconds"], "asked": stats["asked"], "reused": stats["reused"],
        "audit": {
            "pile": audit["pile"], "checked": audit["checked"], "missed": len(audit["missed"]),
            "upper_share": audit["upper_share"], "rebuilt": audit["rebuilt"],
            "challenger_picked": len(audit["challenger"]["picked"]), "challenger_missed": len(audit["challenger"]["missed"]),
        },
    }  # fmt: skip


def everything(http: httpx.Client, recall_id: str) -> dict[str, Any]:
    """A recall with all of its events. The API gives at most 500 at a time."""
    events: list[dict[str, Any]] = []
    while True:
        page = http.get(f"/api/recalls/{recall_id}", params={"after": events[-1]["seq"] if events else 0}).json()
        if not page["events"]:
            return page | {"events": events}
        events += page["events"]


def main(url: str) -> None:
    out: dict[str, Any] = {}
    with httpx.Client(base_url=url, timeout=30) as http:
        known: dict[str, set[str]] = {}
        for name, recall_id in RECALLS.items():
            world = name.split("-")[0]
            if world not in known:
                known[world] = {d[0] for d in http.get(f"/api/worlds/{world}/decisions").raise_for_status().json()}
            out[name] = totals(everything(http, recall_id), known[world])
            print(name, out[name])
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1])
