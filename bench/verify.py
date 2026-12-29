"""Check the published results from the stored answers. Needs the loaded snapshot, but no model key.

    python -m bench.verify

1. Rebuilds every recorded model request from the graph and compares it letter for letter.
2. Runs every benchmarked recall again from the stored answers and compares each verdict with the published one.
"""

import asyncio
import json
import sys

from amends import db
from amends.api.app import preset
from amends.recall import audit
from amends.recall.engine import Correction, Recall
from amends.recall.replay import Sampler
from amends.runtime.model import NoKey
from bench.report import RESULTS
from worlds.registry import CORRECTIONS, WORLDS


class Offline:
    async def answer(self, request, *, purpose):
        raise NoKey


async def main() -> bool:
    pool = await db.connect(size=12)
    good = True
    for world in WORLDS.values():
        r = await audit.rebuild(pool, world)
        good &= r.steps == r.exact > 0
        print(f"{world.title}: {r.exact} of {r.steps} recorded requests rebuilt exactly")
    for path in sorted(RESULTS.glob("*-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        ready_made = CORRECTIONS[data["world"]][data["correction"]]
        correction = Correction.of(await preset(pool, data["world"], ready_made))
        sampler = Sampler(pool, Offline(), purpose="verify")
        try:
            settled = await Recall(pool, WORLDS[data["world"]], correction, sampler).run()
        except NoKey:
            print(f"{path.stem}: some answers are missing from the snapshot")
            good = False
            continue
        same = sum(settled[r["step"]].verdict == r["amends"]["verdict"] for r in data["rows"])
        good &= same == len(data["rows"])
        print(
            f"{path.stem}: {same} of {len(data['rows'])} published verdicts reproduced, {sampler.count.asked} new questions"
        )
    await pool.close()
    return good


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
