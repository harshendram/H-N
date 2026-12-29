"""The ready-made corrections for the patch desk: every one is a real change in the public record."""

import json
from pathlib import Path
from typing import Any

from worlds.patchdesk.desk import advisory

DATA = Path(__file__).resolve().parents[2] / "data" / "patchdesk" / "advisories.json"


def _edit(a: dict[str, Any]) -> tuple[str, int, str, str]:
    """The two score lines of the advisory, before and after."""

    def lines(vector: str, score: float) -> str:
        return "\n".join(advisory(a, vector, score).body.split("\n")[2:4])

    return f"advisory/{a['id']}", 1, lines(a["vector"], a["score"]), lines(a["corrected"], a["corrected_score"])


_FIXED = [a for a in json.loads(DATA.read_text(encoding="utf-8")) if "corrected" in a]

CORRECTIONS = {
    "december": {
        "title": f"{len(_FIXED)} corrected severity scores",
        "story": f"Between 1 and 28 December 2026, the US National Vulnerability Database replaced the scores of these "
        f"{len(_FIXED)} vulnerabilities. The desk had already decided on the old ones.",
        "edits": [_edit(a) for a in sorted(_FIXED, key=lambda a: -abs(a["score"] - a["corrected_score"]))],
    },
}
