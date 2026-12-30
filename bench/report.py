"""Rebuild every published table from the committed result files. Asks no model and needs no database.

python -m bench.report
"""

import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

RESULTS = Path("bench/results")
METHODS = {
    "amends": "Amends",
    "rerun_once": "Run everything again once",
    "no_control": "Majority of five new runs",
    "ask_model": "Ask a model what would change",
    "readers": "Everyone who read the document",
    "time_window": "Everyone decided in that period",
}
TITLES = {
    "airline-outage": "Wrong outage bulletin (large effect)",
    "airline-prompt": "Faulty prompt release (spread out)",
    "airline-meals": "Typing error in the meal rule (small effect)",
    "airline-wording": "Rewording that changes nothing",
    "patchdesk-december": "Real NVD score corrections",
}


def score(rows: list[dict[str, Any]], method: str, money: bool) -> dict[str, Any]:
    out: dict[str, Any] = {"found": 0, "missed": 0, "to_person": 0, "wrong": 0, "needless": 0, "knock_on_found": 0}
    paid: dict[str, int] = defaultdict(int)
    owed: dict[str, int] = defaultdict(int)
    held: set[str] = set()
    for r in rows:
        truth, m = r["truth"], r[method]
        flagged = m["verdict"] == "changed" if method == "amends" else m["changed"]
        unsure = method == "amends" and (m["verdict"] in ("unstable", "cannot_replay") or (flagged and not m["clear"]))
        if truth["changed"]:
            owed[r["person"]] += truth["due"] - r["received"]
        if unsure:
            held.add(r["person"])
        elif flagged and "due" in m:
            paid[r["person"]] += m["due"] - r["received"]
        if truth["ambiguous"]:
            continue
        if truth["changed"]:
            out["to_person" if unsure else "found" if flagged else "missed"] += 1
            out["knock_on_found"] += flagged and not unsure and r["via"] == "knock_on"
        elif unsure:
            out["needless"] += 1  # a person looks at a decision that was fine: work, but no harm
        elif flagged:
            out["wrong"] += 1
    if money and "due" in rows[0][method]:
        # The same people are left out for every method: nobody can say what they are truly owed.
        held -= (no_truth := {r["person"] for r in rows if r["truth"]["ambiguous"]})
        people = ({*paid} | {*owed}) - held - no_truth
        out["money_wrong"] = sum(abs(max(0, paid[p]) - max(0, owed[p])) for p in people)
        out["people_paid_wrong"] = sum(max(0, paid[p]) != max(0, owed[p]) for p in people)
        out["people_held"] = len(held)
    return out


def together(corrections: list[dict[str, Any]]) -> dict[str, Any]:
    """The plain sum over all corrections. Money counts only where there is money."""
    add = lambda key: sum(c[key] for c in corrections)  # noqa: E731
    methods = []
    for i, (key, name) in enumerate(METHODS.items()):
        each = [c["methods"][i] for c in corrections]
        counts = {
            k: sum(m[k] for m in each) for k in ("found", "missed", "to_person", "wrong", "needless", "knock_on_found")
        }
        with_money = [m for m in each if "money_wrong" in m]
        money = {k: sum(m[k] for m in with_money) for k in ("money_wrong", "people_paid_wrong", "people_held")}
        methods.append({"key": key, "name": name, **counts, **(money if with_money else {})})
    return {
        "key": "all", "title": f"All {len(corrections)} together", "money": True, "people": add("people"),
        "decisions": add("decisions"), "set_aside": add("set_aside"), "changed": add("changed"), "knock_on": add("knock_on"),
        "truth_answers": corrections[0]["truth_answers"], "stats": {}, "methods": methods,
    }  # fmt: skip


CREW = {
    "first": "First set, before the change",
    "first-again": "First set again, after the change",
    "second": "Second set, never seen before",
}


def crew() -> list[dict[str, Any]]:
    """How often the Investigator found the wrong document by itself, and how often it left the right ones alone."""
    out = []
    for key, title in CREW.items():
        path = RESULTS / f"crew-{key}.json"
        if not path.exists():
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        faults, others = [r for r in rows if r["expected"]], [r for r in rows if not r["expected"]]
        out.append({
            "key": key, "title": title, "faults": len(faults), "corrected": sum(r["right"] for r in faults),
            "wrong_edit": sum(r["end"] == "proposed" and not r["right"] for r in rows),
            "others": len(others), "left_alone": sum(r["right"] for r in others),
            "refused": sum(r["refused_by_code"] for r in rows),
            "seconds": round(median(r["seconds"] for r in rows)), "usd": round(sum(r["usd"] for r in rows) / len(rows), 3),
            "misses": [{"report": r["report"], "why": r["why"]} for r in rows if not r["right"]],
        })  # fmt: skip
    return out


def main() -> None:
    summary: dict[str, Any] = {"titles": TITLES, "corrections": [], "oracle": None, "recalls": None, "crew": crew()}
    for name, title in TITLES.items():
        path = RESULTS / f"{name}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows, money = data["rows"], data["world"] == "airline"
        clear = [r for r in rows if not r["truth"]["ambiguous"]]
        summary["corrections"].append({
            "key": name, "title": title, "money": money, "people": data["people_checked"], "decisions": len(rows),
            "set_aside": len(rows) - len(clear), "changed": sum(r["truth"]["changed"] for r in clear),
            "knock_on": sum(r["truth"]["changed"] and r["via"] == "knock_on" for r in clear),
            "truth_answers": data["truth_answers_per_world"], "stats": data["stats"],
            "methods": [{"key": k, "name": v, **score(rows, k, money)} for k, v in METHODS.items()],
        })  # fmt: skip
    if len(summary["corrections"]) > 1:
        summary["corrections"].insert(0, together(summary["corrections"]))
    for part in ("oracle", "recalls"):
        if (RESULTS / f"{part}.json").exists():
            summary[part] = json.loads((RESULTS / f"{part}.json").read_text(encoding="utf-8"))
    text = json.dumps(summary, indent=1)
    Path("web/src/results.json").write_text(text, encoding="utf-8", newline="\n")
    Path("docs/RESULTS.md").write_text(_markdown(summary), encoding="utf-8", newline="\n")
    print(_markdown(summary))


def _markdown(s: dict[str, Any]) -> str:
    lines = [
        "# Results",
        "",
        "Made by `python -m bench.report` from the files in `bench/results`. Do not edit by hand.",
        "",
    ]
    for c in s["corrections"]:
        lines += [
            f"## {c['title']}", "",
            f"{c['decisions']} decisions{'' if c['key'] == 'all' else f' about {c["people"]} people or teams picked at random'}. Truth: {c['truth_answers']} fresh answers "
            f"per decision in each world. {c['changed']} decision{'' if c['changed'] == 1 else 's'} truly changed, {c['knock_on']} of them only through an "
            f"earlier decision. {c['set_aside']} had no single right answer and {'is' if c['set_aside'] == 1 else 'are'} left out.", "",
            "| Method | Found | Missed | Sent to a person | Wrongly changed | Sent to a person without need |"
            + (" Paid too much or too little | People whose payment waits |" if c["money"] else ""),
            "|---|---|---|---|---|---|" + ("---|---|" if c["money"] else ""),
        ]  # fmt: skip
        for m in c["methods"]:
            row = f"| {m['name']} | {m['found']} | {m['missed']} | {m['to_person']} | {m['wrong']} | {m['needless']} |"
            if c["money"]:
                row += (
                    f" ${m['money_wrong'] / 100:,.0f} | {m['people_held']} |"
                    if "money_wrong" in m
                    else " gives no amounts | |"
                )
            lines.append(row)
        lines.append("")
    if s["recalls"]:
        lines += [
            "## The five full recalls", "",
            "All reached decisions, not a sample. Collected from the public site with `python -m bench.recalls URL`. "
            "\"Later\" decisions did not read the wrong document, but came after one that did.", "",
            "| Correction | Decisions checked | Changed | Unclear | Later ones: changed / checked | Owed | Audit: missed in the random check | Missed among the opponent's picks |",
            "|---|---|---|---|---|---|---|---|",
        ]  # fmt: skip
        for k, r in s["recalls"].items():
            owed = f"${r['owed'] / 100:,.2f}" if k.startswith("airline") else f"{r['owed']} reopened cases"
            a = r["audit"]
            lines.append(
                f"| {TITLES[k]} | {r['decisions']} | {r['changed']} | {r['unclear']} | {r['later_changed']} / {r['later']} "
                f"| {owed} to {r['people_owed']} | {a['missed']} of {a['checked']} | {a['challenger_missed']} of {a['challenger_picked']} |"
            )
        lines.append("")
    if s["oracle"]:
        lines += [
            "## Check against the written policy", "",
            "Every reached claim, compared with the policy coded by hand (expenses only, no model). Claims where the desk had "
            "already broken the policy by itself are left out.", "",
            "| Correction | Should change | Found | Right amount | Sent to a person | Missed | Wrongly changed |",
            "|---|---|---|---|---|---|---|",
        ]  # fmt: skip
        for k, o in s["oracle"].items():
            lines.append(
                f"| {TITLES[f'airline-{k}']} | {o['should_change']} | {o['found']} | {o['amount_right']} | {o['to_person']} "
                f"| {o['missed']} | {o['wrongly_changed']} |"
            )
        lines.append("")
    if s["crew"]:
        lines += [
            "## Can the crew find the mistake on its own?", "",
            "Two sets of 24 complaints. Their right answers were committed before the model saw them. In half of each set a "
            "document is wrong; in the other half nothing may be changed. The first set found a weakness and the Investigator's "
            "instructions were changed after it, so only the second set counts. One of the five misses in the first run was a "
            "mistake in our answer key: two lines had to change, and the key allowed one.", "",
            "| Test | Faults corrected | Left alone when nothing was wrong | Wrong edits proposed | Attempts refused by code | Model time, median | Cost each |",
            "|---|---|---|---|---|---|---|",
        ]  # fmt: skip
        for c in s["crew"]:
            lines.append(
                f"| {c['title']} | {c['corrected']} of {c['faults']} | {c['left_alone']} of {c['others']} | {c['wrong_edit']} "
                f"| {c['refused']} | {c['seconds']} s | ${c['usd']:.2f} |"
            )
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
