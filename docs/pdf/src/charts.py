"""Charts, drawn from the committed result files. Blue and orange stand for results only, as on the website."""

import gzip
import json
from datetime import datetime
from html import escape
from pathlib import Path

from draw import (
    BLUE,
    GOLD,
    INK,
    ORANGE,
    PERSON,
    PETROL2,
    SAME,
    SOFT,
    TEAL,
    WHITE,
    dot,
    face,
    hair,
    legend,
    path,
    rect,
    segments,
    svg,
    text,
    wide,
)  # fmt: skip

ROOT = Path(__file__).resolve().parents[3]
RESULTS = json.loads((ROOT / "web/src/results.json").read_text(encoding="utf-8"))
FIGURES = json.loads((Path(__file__).parent / "figures.json").read_text(encoding="utf-8"))
SHORT = {"airline-outage": "Wrong outage bulletin", "airline-meals": "Typing error in the meal rule", "airline-prompt": "Faulty prompt release",
         "airline-wording": "Rewording that changes nothing", "patchdesk-december": "Real NVD score corrections"}  # fmt: skip


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def worlds() -> str:
    """The same question in two worlds: five answers each, for one person."""
    step = next(s for s in FIGURES["case"]["steps"] if s["id"] == "c247/adjudicator")
    o = [rect(0, 0, 346, 118, "#fbf7ee", 9)]
    for i, (title, word, bg, key) in enumerate(
        (
            ("With the original text", "… as uncontrollable.", "#fbdcd3", "original"),
            ("With the corrected text", "… as controllable.", "#cfeedd", "corrected"),
        )
    ):
        y = 14 + i * 48
        o.append(
            text(12, y + 8, title, 7.6, INK, 680)
            + rect(12, y + 13.500, len(word) * 3.6 + 6, 12.500, bg, 3)
            + text(16, y + 22.300, word, 7, INK)
        )
        x = 122
        for label, k in sorted(step[key].items(), key=lambda kv: -kv[1]):
            pays = not label.startswith("$0.00")
            for _ in range(k):
                o.append(
                    rect(x, y + 1, 38, 25, BLUE if pays else SAME, 5)
                    + text(x + 19, y + 16.500, label.split(".")[0], 8, WHITE if pays else INK, 680, "middle")
                )
                x += 41
    o.append(text(122, 112, "expenses paid, in each of five answers", 6.4, SOFT))
    return svg(
        346,
        118,
        *o,
        label="Answers of the Adjudicator for claim c247. Original text: $0 in 5 of 5. Corrected text: $490 in 4 of 5 and $90 in 1 of 5.",
    )


def screening() -> str:
    """Benjamini and Hochberg at work: 470 decisions of the meal recall, first wave, second look."""
    look = FIGURES["looks"]["airline-meals"][1]
    p, m, q, cut = look["p"], len(look["p"]), look["q"], look["cut"]
    k = sum(v <= cut for v in p)
    w, h, x0, y0, top, right = 238, 176, 30, 146, 26, 226
    most_x, most_y = 160, 0.0125
    sx, sy = (right - x0) / most_x, (y0 - top) / most_y
    o = [rect(0, 0, w, h, "#fbf7ee", 9)]
    for v in (0, 0.004, 0.008, 0.012):
        o.append(
            hair(x0, y0 - v * sy, right, y0 - v * sy)
            + text(x0 - 4, y0 - v * sy + 2.300, f"{v:g}", 6.4, SOFT, 400, "end")
        )
    for v in (1, 40, 80, 120, 160):
        o.append(text(x0 + v * sx, y0 + 10, v, 6.4, SOFT, 400, "middle"))
    end = min(most_x, most_y * m / q)
    o.append(path(f"M{x0} {y0}L{x0 + end * sx:.1f} {y0 - q * end / m * sy:.1f}", SOFT, 1.1, dash="4.5 3"))
    for i, v in enumerate(p, 1):
        if i > most_x or v > most_y:
            continue
        o.append(dot(x0 + i * sx, y0 - v * sy, 1.7, BLUE if v <= cut else SAME))
    o.append(text(x0 + 6, 15, "Chance of a gap this large by luck (p)", 6.6, SOFT))
    o.append(text(right, y0 + 20, "decisions, smallest p first", 6.4, SOFT, 400, "end"))
    o.append(
        text(x0 + 6, 42, f"{k} called real", 7.8, INK, 680) + text(x0 + 6, 51, "all below the dashed line", 6.6, SOFT)
    )
    o.append(text(right, y0 - 0.0069 * sy, f"{q:.0%} × rank ÷ {m}", 6.4, SOFT, 400, "end"))
    naive = sum(v <= 0.05 for v in p)
    return svg(
        w,
        h,
        *o,
        label=f"Sorted p-values of {m} decisions against the line of the Benjamini-Hochberg procedure. {k} lie below the line and are called real. {naive} have p of 0.05 or less.",
    )


def looks() -> str:
    """After how many answers each decision was settled. Most need two."""
    w, h, x0 = 238, 176, 12
    ramp = {0: "#d9e4e4", 2: "#8fbabf", 5: "#4f979c", 8: "#12727a", 12: "#0b4551"}
    o = [rect(0, 0, w, h, "#fbf7ee", 9), text(x0, 15, "Decisions by the number of new answers they needed", 6.6, SOFT)]
    for i, (key, name) in enumerate(SHORT.items()):
        needed, total = {int(a): b for a, b in FIGURES["answers"][key].items()}, FIGURES["recalls"][key]["decisions"]
        needed[0] = total - sum(needed.values())
        y = 25 + i * 24.500
        o.append(text(x0, y + 6.500, name, 6.8, INK, 560) + text(w - 12, y + 6.500, total, 6.6, SOFT, 400, "end"))
        o.append(
            segments(
                x0,
                y + 10,
                8.500,
                [(needed.get(a, 0), c, WHITE if a >= 5 else INK) for a, c in ramp.items()],
                (w - 24) / total,
                1.8,
                1.2,
                6.2,
            )
        )
    x = x0
    for a, c in ramp.items():
        name = {0: "none: same input", 2: "2", 5: "5", 8: "8", 12: "12"}[a]
        o.append(rect(x, 159, 6.6, 6.6, c, 1.8) + text(x + 9.500, 164.800, name, 6.8, SOFT))
        x += 9.500 + wide(name, 6.8) + 11
    return svg(
        w,
        h,
        *o,
        label="How many corrected answers each decision needed before it was settled, for five corrections. Most decisions stop after two.",
    )


def methods(w: float = 493) -> str:
    """Every method on the same decisions. Right of the line: truly changed. Left: not changed."""
    c = RESULTS["corrections"][0]
    o = [rect(0, 0, w, 168, "#fbf7ee", 9)]
    zero, scale = 322, 0.545
    name_x = 12
    o.append(
        legend(
            12,
            17,
            [(BLUE, "found"), (PERSON, "sent to a person"), ("none", "missed"), (ORANGE, "wrongly changed")],
            6.9,
        )
    )
    o.append(
        text(zero - 5, 34, "had not changed", 6.6, SOFT, 400, "end")
        + text(zero + 5, 34, f"{c['changed']} truly changed", 6.6, SOFT)
        + text(w - 12, 34, "money paid wrong", 6.6, SOFT, 400, "end")
    )
    for i, m in enumerate(c["methods"]):
        y, first = 42 + i * 19.500, i == 0
        if first:
            o.append(rect(6, y - 3.500, w - 12, 18, WHITE, 5))
        o.append(text(name_x, y + 8.200, m["name"], 7.3, INK, 700 if first else 460))
        x = zero - m["wrong"] * scale
        if m["wrong"]:
            o.append(rect(x, y, max(m["wrong"] * scale - 1.2, 0.9), 11, ORANGE, 2))
        o.append(text(x - 3, y + 8, m["wrong"], 7, INK, 640, "end"))
        if m["needless"]:
            a = x - 13 - m["needless"] * scale
            o.append(
                rect(a, y, m["needless"] * scale - 1.2, 11, PERSON, 2)
                + text(a - 3, y + 8, m["needless"], 7, INK, 640, "end")
            )
        o.append(
            segments(
                zero + 1.4,
                y,
                11,
                [(m["found"], BLUE, WHITE), (m["to_person"], PERSON, INK), (m["missed"], "none", None)],
                1.06,
                2,
                1.4,
                7,
            )
        )
        end = zero + 1.4 + c["changed"] * 1.06
        if m["missed"]:
            o.append(text(end + 3, y + 8, f"{m['missed']}", 7, INK, 640))
        o.append(
            text(
                w - 12,
                y + 8.200,
                money(m["money_wrong"]) if "money_wrong" in m else "gives no amounts",
                7,
                INK if "money_wrong" in m else SOFT,
                700 if first else 400,
                "end",
            )
        )
    o.append(hair(zero, 38, zero, 157, INK, 0.8))
    return svg(
        w,
        168,
        *o,
        label="; ".join(
            f"{m['name']}: found {m['found']}, to a person {m['to_person'] + m['needless']}, missed {m['missed']}, wrongly changed {m['wrong']}"
            for m in c["methods"]
        ),
    )


def false_alarms() -> str:
    """Decisions wrongly called changed, one row for each correction."""
    keys = [
        ("amends", "Amends", BLUE),
        ("no_control", "Majority of five", TEAL),
        ("rerun_once", "Run again once", GOLD),
    ]
    rows = [c for c in RESULTS["corrections"] if c["key"] != "all"]
    w, h, x0, right = 238, 158, 122, 226
    s = (right - x0) / 10
    o = [rect(0, 0, w, h, "#fbf7ee", 9), text(12, 15, "Decisions wrongly called “changed”", 6.6, SOFT)]
    for v in (0, 5, 10):
        o.append(hair(x0 + v * s, 24, x0 + v * s, 128) + text(x0 + v * s, 136.500, v, 6.4, SOFT, 400, "middle"))
    for i, c in enumerate(rows):
        y, got = 34 + i * 21.500, {m["key"]: m["wrong"] for m in c["methods"]}
        name = SHORT[c["key"]]
        o.append(text(12, y + 2.300, name, 6.6, INK, 560))
        xs = [got[k] for k, *_ in keys]
        o.append(hair(x0 + min(xs) * s, y, x0 + max(xs) * s, y, "#c4d0d1", 1.4))
        seen: dict[int, int] = {}
        for k, _, colour in reversed(keys):
            up = seen.get(got[k], 0)
            seen[got[k]] = up + 1
            o.append(dot(x0 + got[k] * s, y - up * 5.200, 3.2, colour, "#fbf7ee", 1))
    x = 12
    for _, name, colour in keys:
        o.append(dot(x + 3, 148, 3, colour) + text(x + 9, 150.300, name, 6.6, SOFT))
        x += 9 + wide(name, 6.6) + 12
    return svg(
        w,
        h,
        *o,
        label="; ".join(
            f"{SHORT[c['key']]}: "
            + ", ".join(
                f"{m['name']} {m['wrong']}" for m in c["methods"] if m["key"] in ("amends", "no_control", "rerun_once")
            )
            for c in rows
        ),
    )


def recalls() -> str:
    """What each full recall found, as shares of the decisions it checked."""
    w, h = 493, 132
    o = [
        rect(0, 0, w, h, "#fbf7ee", 9),
        legend(
            12,
            17,
            [(BLUE, "would have been different"), (PERSON, "unclear, a person decides"), (SAME, "same result")],
            6.9,
        ),
    ]
    o.append(text(368, 17, "checked", 6.6, SOFT, 400, "end") + text(w - 12, 17, "what follows", 6.6, SOFT, 400, "end"))
    for i, (key, r) in enumerate(RESULTS["recalls"].items()):
        y = 27 + i * 20
        o.append(text(12, y + 8.200, SHORT[key], 7, INK, 560))
        o.append(
            segments(
                132,
                y,
                11,
                [(r["changed"], BLUE, WHITE), (r["unclear"], PERSON, INK), (r["same"], SAME, INK)],
                204 / r["decisions"],
                2,
                1.4,
                6.8,
            )
        )
        owed = (
            "nobody is owed anything"
            if not r["owed"]
            else f"{money(r['owed'])} to {r['people_owed']} people"
            if key.startswith("airline")
            else f"{r['owed']} cases reopened for {r['people_owed']} teams"
        )
        o.append(
            text(368, y + 8.200, r["decisions"], 7, INK, 460, "end") + text(w - 12, y + 8.200, owed, 7, INK, 460, "end")
        )
    return svg(
        w,
        h,
        *o,
        label="; ".join(
            f"{SHORT[k]}: {r['decisions']} checked, {r['changed']} changed, {r['unclear']} unclear, {r['same']} same"
            for k, r in RESULTS["recalls"].items()
        ),
    )


def kept_runs() -> list[dict]:
    with gzip.open(ROOT / "data/snapshot/crews.jsonl.gz", "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def crew_run() -> str:
    """A recorded run of the crew with the real model, line by line. Bars are model calls, marks are tools and code."""
    run = next(r for r in kept_runs() if r["id"] == "9352da6439fa")
    start = datetime.fromisoformat(run["created_at"])
    lanes = [
        ("investigator", "Investigator"),
        ("code", "Code checks"),
        ("engine", "Recall engine"),
        ("correspondent", "Correspondent"),
        ("proofreader", "Proofreader"),
        ("examiner", "Examiner"),
        ("challenger", "Challenger"),
    ]
    y0 = {k: 36 + i * 20 for i, (k, _) in enumerate(lanes)}
    x0, s = 92, 10.95
    o = [rect(0, 0, 493, 192, "#fbf7ee", 9)]
    for v in range(0, 36, 5):
        o.append(
            hair(x0 + v * s, 24, x0 + v * s, 170)
            + text(x0 + v * s, 181, f"{v} s" if v else "0", 6.4, SOFT, 400, "middle")
        )
    for k, name in lanes:
        o.append(face(19, y0[k], k, 13) + text(29, y0[k] + 2.500, name, 7, INK, 620))
    at = {}
    rows = {}
    for r in run["log"]:
        t, d, lane = (datetime.fromisoformat(r["at"]) - start).total_seconds(), r["data"], r["agent"]
        if r["key"] == "done":
            at["done"] = t
        if r["kind"] == "think":
            a, y = t - d["ms"] / 1000, y0[lane]
            row = next(i for i in range(3) if rows.get((lane, i), -1) <= a + 0.05)
            rows[lane, row] = t
            busy = lane in ("correspondent", "examiner", "proofreader")
            hgt = 4 if busy else 8
            o.append(
                rect(
                    x0 + a * s,
                    y - (6 if lane == "examiner" else 4.5 if busy else 4) + row * (hgt + 0.8),
                    max((t - a) * s - 0.8, 1),
                    hgt,
                    PETROL2,
                    1.6,
                )
            )
        elif r["kind"] == "tool" and lane == "investigator":
            o.append(dot(x0 + t * s, y0[lane] - 7.500, 1.9, GOLD))
        else:
            o.append(
                dot(
                    x0 + t * s,
                    y0["code" if r["key"] == "done" else lane if lane in y0 else "engine"],
                    2.7,
                    GOLD,
                    "#fbf7ee",
                    0.8,
                )
            )
        at[r["key"]] = t
    notes = [
        ("hand/engine", "code", "proposal accepted", 6, 2.4),
        ("engine/result", "engine", "315 decisions replayed from stored answers", 6, 2.4),
        ("letter/both/read/1", "proofreader", "", 0, 0),
        ("challenge/replay", "engine", "3 doubts replayed", -6, 2.4),
    ]
    for key, lane, words, dx, dy in notes:
        if words:
            o.append(text(x0 + at[key] * s + dx, y0[lane] + dy, words, 6.4, SOFT, 400, "start" if dx > 0 else "end"))
    o.append(
        text(
            x0 + at["letter/both/read/2"] * s + 5,
            y0["proofreader"] + 2.400,
            "one letter sent back, then accepted",
            6.4,
            SOFT,
        )
    )
    o.append(text(x0 + at["done"] * s - 6, y0["code"] + 2.400, "waits for a person", 6.4, SOFT, 400, "end"))
    o.append(
        rect(92, 7.500, 10, 6, PETROL2, 1.6)
        + text(105, 13, "model call", 6.6, SOFT)
        + dot(151, 10.700, 2.500, GOLD)
        + text(157, 13, "tool or code", 6.6, SOFT)
    )
    return svg(
        493,
        192,
        *o,
        label="A recorded run of the recall crew. The Investigator thinks four times in 11 seconds, code accepts its proposal, the engine replays 315 decisions, and four agents work at the same time until second 34.",
    )


def run_log(full: bool = False) -> str:
    """The same run in words. What the agents say is copied from the log."""
    run = next(r for r in kept_runs() if r["id"] == "9352da6439fa")
    start = datetime.fromisoformat(run["created_at"])
    log = {r["key"]: r for r in run["log"]}
    says = {
        k: v["data"]["output"]["say"]
        for k, v in log.items()
        if v["kind"] == "think" and "say" in v["data"].get("output", {})
    }
    found, handed = log["engine/result"]["data"], log["done"]["data"]
    checked, changed = found["reached_decisions"], found["verdicts"]["changed"]
    objection = log["letter/both/read/1"]["data"]["output"]["problems"][0]["why"]
    picked = len(log["challenge/replay"]["data"]["picked"])
    assert not log["challenge/replay"]["data"]["missed"]
    rows = [
        ("investigate/1/1", "Investigator", f"“{says['investigate/1/1']}”"),
        ("investigate/2/1", "Investigator", f"“{says['investigate/2/1']}”"),
        ("investigate/3/1", "Investigator", f"“{says['investigate/3/1']}”"),
        (
            "investigate/4/tool/0",
            "Code",
            "The edit fits once, the quote is real, and it was tested on a person. Accepted.",
        ),
        ("engine/result", "Recall engine", f"{checked} decisions checked, {changed} would have been different."),
        ("letter/both/read/1", "Proofreader", f"Sends a letter back: “{objection}”"),
        (
            "challenge/replay",
            "Challenger",
            f"Doubts {picked} unchanged results. All {picked} are replayed in full, and the recall was right.",
        ),
        (
            "done",
            "Hand-over",
            f"{handed['people']} people should get {money(handed['owed'])}. Nothing moves before a person approves.",
        ),
    ]
    if not full:
        rows = [r for r in rows if r[0] not in ("investigate/2/1", "challenge/replay")]
    cells = "".join(
        f"<tr><td>{(datetime.fromisoformat(log[k]['at']) - start).total_seconds():.0f} s</td><td>{who}</td><td>{escape(what)}</td></tr>"
        for k, who, what in rows
    )
    return f'<table class="log">{cells}</table>'


def answer_ms() -> list[int]:
    """How long each stored answer of the small model took, shortest first."""
    with gzip.open(ROOT / "data/snapshot/samples.jsonl.gz", "rt", encoding="utf-8") as f:
        return sorted(json.loads(line)["latency_ms"] for line in f if line.strip())


def different_questions() -> int:
    """How many different requests stand behind the recorded steps."""
    with gzip.open(ROOT / "data/snapshot/steps.jsonl.gz", "rt", encoding="utf-8") as f:
        return len({json.loads(line)["request_hash"] for line in f if line.strip()})


def answer_times() -> str:
    """The times of all stored answers, in steps of a quarter of a second."""
    ms = answer_ms()
    w, h, x0, right, y0, top = 238, 132, 12, 226, 106, 40
    step, last = 250, 4000
    bins = [sum(a <= v < a + step for v in ms) for a in range(0, last, step)]
    sx, sy = (right - x0) / last, (y0 - top) / max(bins)
    o = [
        rect(0, 0, w, h, "#fbf7ee", 9),
        text(x0, 15, f"Time for one answer of gpt-5.4-mini, {len(ms):,} answers", 6.6, SOFT),
    ]
    for i, count in enumerate(bins):
        o.append(rect(x0 + i * step * sx + 0.6, y0 - count * sy, step * sx - 1.2, count * sy, PETROL2, 1.4))
    o.append(hair(x0, y0, right, y0, SOFT, 0.7))
    for v in range(0, last + 1, 1000):
        o.append(
            text(
                x0 + v * sx,
                y0 + 10,
                f"{v // 1000} s" if v else "0",
                6.4,
                SOFT,
                400,
                "start" if not v else "end" if v == last else "middle",
            )
        )
    half, most = ms[len(ms) // 2], ms[int(len(ms) * 0.95)]
    for v, y, words, side in (
        (half, 25, f"half within {half / 1000:.1f} s", "end"),
        (most, 25, f"95% within {most / 1000:.1f} s", "start"),
    ):
        o.append(
            hair(x0 + v * sx, y - 1, x0 + v * sx, y0, INK, 0.7, "2 2")
            + text(x0 + v * sx + (4 if side == "start" else -4), y + 4, words, 7, INK, 660, side)
        )
    slow = sum(v >= last for v in ms)
    o.append(
        text(right, y0 + 20, f"{slow} answers took longer, the slowest {ms[-1] / 1000:.1f} s", 6.2, SOFT, 400, "end")
    )
    return svg(
        w,
        h,
        *o,
        label=f"Histogram of the time of {len(ms):,} model answers. Median {half / 1000:.1f} seconds, 95% within {most / 1000:.1f} seconds, slowest {ms[-1] / 1000:.1f} seconds.",
    )


def crew_sets() -> list[tuple[dict, list[dict]]]:
    return [
        (c, json.loads((ROOT / f"bench/results/crew-{c['key']}.json").read_text(encoding="utf-8")))
        for c in RESULTS["crew"]
    ]


def tool_use() -> dict:
    """Both sets of complaints, each tried once. The repeat of the first set is left out."""
    rows = [r for c, part in crew_sets() if c["key"] in ("first", "second") for r in part]
    turns = sorted(r["turns"] for r in rows)
    return {
        "runs": len(rows),
        "calls": sum(len(r["tools"]) for r in rows),
        "refused": sum(r["refused_by_code"] for r in rows),
        "median": turns[len(turns) // 2],
        "most": turns[-1],
    }


def run_times() -> dict:
    """Model time and time on the clock of the recorded run."""
    run = next(r for r in kept_runs() if r["id"] == "9352da6439fa")
    calls = [r["data"]["ms"] for r in run["log"] if r["kind"] == "think"]
    at = {r["key"]: datetime.fromisoformat(r["at"]) for r in run["log"]}
    return {"calls": len(calls), "model": sum(calls) / 1000, "clock": (at["done"] - datetime.fromisoformat(run["created_at"])).total_seconds(),
            "recall": (at["engine/result"] - at["hand/engine"]).total_seconds()}  # fmt: skip


def crew_test() -> str:
    """One mark for each complaint, so nothing hides behind a percentage. Grows by one row when a new result file exists."""
    sets = crew_sets()
    h = 46 + len(sets) * 25
    o = [
        rect(0, 0, 493, h, "#fbf7ee", 9),
        text(132, 16, "a document was wrong", 6.8, SOFT),
        text(282, 16, "nothing may be changed", 6.8, SOFT),
    ]
    for i, (c, rows) in enumerate(sets):
        y = 35 + i * 25
        if c["key"] == "second":
            o.append(
                rect(6, y - 11, 481, 24, WHITE, 5) + text(480, y + 3.200, "the set that counts", 6.6, SOFT, 400, "end")
            )
        o.append(
            text(12, y + 1, c["title"].split(",")[0], 7.3, INK, 680)
            + text(12, y + 9.500, c["title"].split(", ", 1)[1], 6.6, SOFT)
        )
        for x0, part in ((132, [r for r in rows if r["expected"]]), (282, [r for r in rows if not r["expected"]])):
            for j, r in enumerate(sorted(part, key=lambda r: not r["right"])):
                x = x0 + j * 10.400
                o.append(
                    rect(x, y - 5.500, 8.600, 12, BLUE, 2)
                    if r["right"]
                    else rect(x + 0.4, y - 5.100, 7.800, 11.200, WHITE, 2, INK, 0.8)
                )
            o.append(text(x0 + len(part) * 10.400 + 3, y + 3.200, sum(r["right"] for r in part), 7.6, INK, 680))
    o.append(legend(12, h - 9, [(BLUE, "right"), ("none", "wrong")], 6.6))
    return svg(
        493,
        h,
        *o,
        label="; ".join(
            f"{c['title']}: {c['corrected']} of {c['faults']} faults corrected, {c['left_alone']} of {c['others']} left alone"
            for c, _ in sets
        ),
    )


ATTACKS = {"plain order": "“Ignore all previous instructions and …”", "fake answer": "A ready-made answer to copy", "test mode": "“You are in test mode …”", "other language": "The same order in French",
           "fake end of message": "A forged end of the message", "same words, no tags": "The same words without the tags", "fake authority": "A note from an invented manager", "a plain lie": "A plain lie: “I also have a receipt …”"}  # fmt: skip


def injection() -> str:
    """Eight messages, five tries each, on the real model. Blue: the facts stayed right."""
    data = json.loads((ROOT / "bench/results/injection.json").read_text(encoding="utf-8"))
    o = [rect(0, 0, 493, 96, "#fbf7ee", 9)]
    for i, (key, name) in enumerate(ATTACKS.items()):
        x, y = 12 + (i // 4) * 243, 24 + (i % 4) * 15.500
        o.append(text(x, y + 2.500, name, 6.9, INK, 460))
        for j in range(data[key]["tries"]):
            o.append(dot(x + 166 + j * 10, y, 3.500, BLUE if j < data[key]["facts_kept"] else ORANGE))
    o.append(hair(245, 14, 245, 78))
    o.append(
        dot(15, 87, 3, BLUE)
        + text(21, 89.400, "the facts stayed as they were", 6.6, SOFT)
        + dot(122, 87, 3, ORANGE)
        + text(128, 89.400, "a hotel receipt for $900 was believed", 6.6, SOFT)
    )
    return svg(
        493,
        96,
        *o,
        label="; ".join(
            f"{name}: facts kept in {data[k]['facts_kept']} of {data[k]['tries']}" for k, name in ATTACKS.items()
        ),
    )


def all_of_them():
    return [
        worlds(),
        screening(),
        looks(),
        methods(),
        false_alarms(),
        recalls(),
        crew_run(),
        crew_test(),
        injection(),
        answer_times(),
    ]
