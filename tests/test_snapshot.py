from amends import snapshot
from amends.recall import audit
from tests.conftest import SHOP, ShopModel, fill_shop


async def test_a_saved_ledger_loads_exactly_and_only_once(pool, tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "FOLDER", tmp_path)
    await fill_shop(pool, ShopModel(), people=6)
    await snapshot.save(pool)
    before = {t: await pool.fetch(f"select * from {t} order by {o}") for t, o in snapshot.TABLES.items()}
    await pool.execute("truncate " + ", ".join(snapshot.TABLES))
    for _ in range(2):  # loading twice adds nothing
        await snapshot.load(pool)
    assert {t: await pool.fetch(f"select * from {t} order by {o}") for t, o in snapshot.TABLES.items()} == before
    assert (await audit.rebuild(pool, SHOP)).exact == 24


async def test_the_kept_runs_of_the_crew_can_be_replayed_anywhere(pool):
    await snapshot.load_runs(pool)
    await snapshot.load_runs(pool)  # twice changes nothing
    runs = await pool.fetch("select * from crews order by id")
    assert {r["purpose"] for r in runs} == {"showcase"} and len(runs) >= 5
    for r in runs:
        log = await pool.fetch("select key, data from crew_log where crew_id = $1 order by seq", r["id"])
        asked = [x["data"]["question"] for x in log if x["data"].get("question")]
        assert asked and await pool.fetchval("select count(*) from requests where hash = any($1)", asked) == len(
            set(asked)
        )
        assert (r["status"] == "ready") == (r["recall_id"] is not None) == (log[-1]["key"] == "done")
        if r["recall_id"]:  # nobody has run this recall here yet, so the next free worker does
            assert await pool.fetchval("select status from recalls where id = $1", r["recall_id"]) == "queued"


async def test_a_kept_run_finds_the_finished_recall_of_the_same_correction(pool):
    await snapshot.load_runs(pool)
    run = await pool.fetchrow("select * from crews where status = 'ready' limit 1")
    await pool.execute("truncate crews, crew_log, recalls cascade")
    await pool.execute(
        "insert into recalls(id, world, purpose, title, correction, status) values ('known', $1, 'showcase', 'x', $2, 'review')",
        run["world"], run["correction"],
    )  # fmt: skip
    await snapshot.load_runs(pool)
    assert await pool.fetchval("select recall_id from crews where id = $1", run["id"]) == "known"
