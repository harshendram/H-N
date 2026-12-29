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
