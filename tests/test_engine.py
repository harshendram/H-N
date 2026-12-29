import asyncio
from dataclasses import fields

import pytest

from amends import ledger
from amends.recall.engine import Correction, Edit, Recall, Settled
from amends.recall.replay import Sampler
from amends.world import Read
from tests.conftest import FIXED, RULE, SHOP, ShopModel, fill_shop

FIX = Correction((Edit("rule", 1, FIXED),))


async def recall(pool, model, correction=FIX, **kw):
    sampler = Sampler(pool, model, purpose="test")
    return await Recall(pool, SHOP, correction, sampler, **kw).run(), sampler


def people(result, verdict, via=None):
    return {s[:3] for s, r in result.items() if r.verdict == verdict and s.endswith("judge") and via in (None, r.via)}


async def test_finds_exactly_the_wronged_and_the_harm_that_spread(pool):
    await fill_shop(pool, ShopModel())
    result, _ = await recall(pool, ShopModel())
    blue = {f"p{i:02d}" for i in range(30) if i % 3 == 1}
    assert people(result, "changed", "direct") == blue
    # Their second claim never touched the wrong rule. It lost its credit because of the first decision.
    assert people(result, "changed", "knock_on") == blue
    first, second = result["p01a/judge"], result["p01b/judge"]
    assert (first.outcome, second.outcome) == ({"cents": 1000}, {"cents": 5000})
    assert "p00b/judge" not in people(result, "changed")


async def test_unchanged_inputs_cost_nothing(pool):
    await fill_shop(pool, ShopModel())
    model = ShopModel()
    result, _ = await recall(pool, model)
    assert result["p00a/note"].verdict == "same_input"
    assert model.calls < 30 * 12


async def test_a_correction_that_changes_nothing_flags_almost_nobody(pool):
    await fill_shop(pool, ShopModel(noise=0.1), people=60)
    result, _ = await recall(pool, ShopModel(noise=0.1, seed=2), Correction((Edit("rule", 1, RULE + "."),)))
    assert len(people(result, "changed")) <= 1


async def test_noise_does_not_hide_the_wronged(pool):
    await fill_shop(pool, ShopModel(noise=0.1), people=60)
    result, _ = await recall(pool, ShopModel(noise=0.1, seed=3))
    blue = {f"p{i:02d}" for i in range(60) if i % 3 == 1}
    found = people(result, "changed", "direct")
    refused_by_luck = blue - found
    assert len(found - blue) <= 2
    assert all(result[f"{p}a/judge"].verdict in ("unaffected", "unstable") for p in refused_by_luck)
    assert len(found) >= 0.75 * len(blue)


@pytest.mark.parametrize(("crash_after", "at_once"), [(1, True), (7, True), (40, False), (95, False)])
async def test_a_crashed_recall_restarts_to_the_same_result(pool, crash_after, at_once):
    async def something_is_saved():
        while not await pool.fetchval("select count(*) from samples"):
            await asyncio.sleep(0.01)

    await fill_shop(pool, ShopModel())
    with pytest.raises(asyncio.CancelledError):
        await recall(
            pool, ShopModel(noise=0.1, seed=5, crash_after=crash_after, dying=None if at_once else something_is_saved)
        )
    stored = await pool.fetchval("select count(*) from samples")
    model = ShopModel(noise=0.1, seed=6)
    result, sampler = await recall(pool, model)
    # An answer that was still in the air when the worker died is lost. Every stored one is used again.
    assert sampler.count.reused >= stored
    assert stored > 0 or at_once
    again, quiet = await recall(pool, ShopModel(seed=99))
    assert quiet.count.asked == 0
    assert again == result


async def test_a_tampered_record_is_never_guessed(pool):
    await fill_shop(pool, ShopModel())
    await pool.execute("update sources set body = body || ' (edited)' where id = 'claim/p01a'")
    result, _ = await recall(pool, ShopModel())
    assert result["p01a/judge"].verdict == "cannot_replay"
    assert result["p01b/judge"].verdict == "cannot_replay"  # its input is now unknown as well
    assert result["p04a/judge"].verdict == "changed"


async def test_scope_keeps_whole_people_together(pool):
    await fill_shop(pool, ShopModel())
    result, _ = await recall(pool, ShopModel(), subjects=["p01", "p02"])
    assert {s[:3] for s in result} == {"p01", "p02"}
    assert result["p01b/judge"].verdict == "changed"


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        ([("a/finding", "changed", "direct")], "direct"),  # the same claim read the bulletin one step earlier
        ([("b/note", "carried", "direct")], "knock_on"),  # only another claim did
        ([("a/finding", "changed", "direct"), ("b/note", "carried", "direct")], "direct"),  # both: do not overstate
        ([("a/finding", "unaffected", "direct"), ("b/note", "carried", "direct")], "knock_on"),  # own finding held
        ([("a/decision", "changed", "knock_on")], "knock_on"),  # later steps of a claim that was hit from outside
        ([("a/finding", "unaffected", "direct")], "direct"),
    ],
)
def test_harm_travelled_only_if_it_came_from_another_case(before, expected):
    def step(i):
        return ledger.Step(**{f.name: None for f in fields(ledger.Step)} | {"id": i, "case_id": i.split("/")[0]})

    r = Recall(None, SHOP, FIX, None)
    r.steps = {i: step(i) for i, _, _ in before}
    r.settled = {i: Settled(i, 1, verdict, via) for i, verdict, via in before}
    assert r._via(step("a/adjudicator"), [Read("x", "step", i) for i, _, _ in before]) == expected
