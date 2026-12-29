"""Queue every ready-made correction as a full, audited recall. The worker does the rest.

python -m bench.recall_all airline [key ...]
"""

import asyncio
import sys
import uuid

from amends import db
from amends.api.app import preset
from worlds.registry import CORRECTIONS


async def main(world: str, keys: list[str]) -> None:
    pool = await db.connect(size=2)
    await db.migrate(pool)
    for key in keys or CORRECTIONS[world]:
        c = CORRECTIONS[world][key]
        await pool.execute(
            "insert into recalls(id, world, purpose, title, correction) values ($1,$2,'showcase',$3,$4)",
            f"{world}-{key}-{uuid.uuid4().hex[:4]}", world, c["title"], await preset(pool, world, c),
        )  # fmt: skip
        print("queued", key)
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2:]))
