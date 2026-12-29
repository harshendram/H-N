"""Pick real severity corrections from downloaded NVD records and write a small extract.

    python -m worlds.patchdesk.corrections folder-with-nvd-json

The folder holds pages from the public CVE history API (hist_*.json) and the CVE API (cve_*.json).
Kept from the public record: CVE id, description, dates, and the CVSS 3.1 vector before and after the change.
"""

import glob
import json
import math
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

OUT = Path("data/patchdesk/advisories.json")
CORRECTED, OTHERS = 78, 122
_W = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "UI": {"N": 0.85, "R": 0.62},
    "CIA": {"H": 0.56, "L": 0.22, "N": 0.0},
}


def score(vector: str) -> float:
    """The CVSS 3.1 base score, from the published formula."""
    m = dict(part.split(":") for part in vector.split("/"))
    wide = m["S"] == "C"
    rights = {"N": 0.85, "L": 0.68 if wide else 0.62, "H": 0.5 if wide else 0.27}[m["PR"]]
    hurt = 1 - math.prod(1 - _W["CIA"][m[k]] for k in "CIA")
    impact = 7.52 * (hurt - 0.029) - 3.25 * (hurt - 0.02) ** 15 if wide else 6.42 * hurt
    if impact <= 0:
        return 0.0
    ease = 8.22 * _W["AV"][m["AV"]] * _W["AC"][m["AC"]] * rights * _W["UI"][m["UI"]]
    raw = round(min((1.08 if wide else 1) * (impact + ease), 10) * 100_000)
    return raw / 100_000 if raw % 10_000 == 0 else (raw // 10_000 + 1) / 10


def _vector(text: str) -> str:
    return re.sub(r"^(NIST )?(CVSS:3\.1/)?", "", text).strip()


def main(folder: str) -> None:
    changes: dict[str, dict] = {}
    for path in sorted(glob.glob(f"{folder}/hist_*.json")):
        for item in json.loads(Path(path).read_text(encoding="utf-8"))["cveChanges"]:
            event = item["change"]
            sides: dict[bool, list] = defaultdict(lambda: [None, None])
            for d in event["details"]:
                if d["type"] == "CVSS V3.1":
                    for i, k in enumerate(("oldValue", "newValue")):
                        if d.get(k):
                            sides[d[k].startswith("NIST")][i] = _vector(d[k])
            for before, after in sides.values():
                # A score of 0 is a placeholder, not a judgement, so those changes are left out.
                if before and after and score(before) != score(after) and min(score(before), score(after)) > 0:
                    found = {"before": before, "after": after, "changed": event["created"]}
                    old = changes.get(event["cveId"])
                    if old is None or found["changed"] < old["changed"]:
                        changes[event["cveId"]] = found
    records = {}
    for path in sorted(glob.glob(f"{folder}/cve_*.json")):
        for item in json.loads(Path(path).read_text(encoding="utf-8"))["vulnerabilities"]:
            c = item["cve"]
            text = next((x["value"] for x in c["descriptions"] if x["lang"] == "en"), "")
            vectors = [_vector(m["cvssData"]["vectorString"]) for m in c.get("metrics", {}).get("cvssMetricV31", [])]
            records[c["id"]] = {
                "id": c["id"],
                "published": c["published"],
                "text": " ".join(text.split()),
                "now": vectors[:1],
            }
    rng = random.Random(45046)
    corrected = [
        {**records[k], "vector": v["before"], "corrected": v["after"], "changed": v["changed"]}
        for k, v in sorted(changes.items())
        if k in records and len(records[k]["text"]) >= 60
    ]
    others = [
        {**r, "vector": r["now"][0]}
        for k, r in sorted(records.items())
        if k not in changes and r["now"] and "2026-12-01" <= r["published"] < "2026-12-28" and 80 <= len(r["text"]) <= 900
        and score(r["now"][0]) > 0
    ]  # fmt: skip
    picked = rng.sample(corrected, min(CORRECTED, len(corrected))) + rng.sample(others, OTHERS)
    for a in picked:
        a.pop("now")
        a["text"] = a["text"] if len(a["text"]) <= 700 else a["text"][:700].rsplit(" ", 1)[0] + " ..."
        a["score"] = score(a["vector"])
        if "corrected" in a:
            a["corrected_score"] = score(a["corrected"])
    picked.sort(key=lambda a: a["id"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(picked, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(f"{len(corrected)} usable corrections found, {len(picked)} advisories written")


if __name__ == "__main__":
    main(sys.argv[1])
