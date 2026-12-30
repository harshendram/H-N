"""Adaption as a second provider, and a recall as training data. A stand-in plays Adaption's side."""

import asyncio
import json

import httpx
import pytest

from amends import config, training, worker
from amends.canonical import stable
from amends.runtime.adaption import AdaptionModel, SecondOpinion, reviewer
from amends.runtime.budget import BudgetSpent
from amends.runtime.model import Answer, ModelDown, NoKey
from amends.world import Request, schema
from tests.conftest import SHOP, ShopModel
from tests.test_crew import PROPOSE, TRY, Staff, go, shop  # noqa: F401

ASK = Request(config.LARGE, "low", "You check.", "Is it right?", schema(a={"type": "integer"}))


def reply(content):
    return httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
    })  # fmt: skip


@pytest.fixture
def adaption(pool, monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEY", "pt_test_x")
    made, seen, answers = AdaptionModel(pool), [], []

    def handler(request):
        seen.append(request)
        return answers.pop(0)

    headers = made.headers()
    made.http = httpx.AsyncClient(transport=httpx.MockTransport(handler), headers=headers)
    made.seen, made.answers = seen, answers
    return made


async def test_it_asks_adaption_its_own_way(adaption, pool):
    adaption.answers += [reply('{"a": 1}')]
    answer = await adaption.answer(ASK, purpose="test")
    (sent,) = adaption.seen
    body = json.loads(sent.read())
    assert str(sent.url) == "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"
    assert sent.headers["authorization"] == "Bearer pt_test_x" and "api-key" not in sent.headers
    assert body["model"] == config.ADAPTION_MODEL and "reasoning_effort" not in body
    assert body["response_format"]["json_schema"]["schema"] == ASK.schema
    assert answer.by == f"adaption/{config.ADAPTION_MODEL}"
    # Its price and its limit are kept apart from Azure's.
    assert float(await pool.fetchval("select usd from spend where purpose = 'test'")) == pytest.approx(0.0009)
    assert await pool.fetchval("select per_minute from limiter where model = $1", answer.by) < 25


async def test_background_work_does_not_starve_under_a_low_limit(adaption):
    adaption.answers += [reply('{"a": 1}')] * 3
    async with asyncio.timeout(15):
        for _ in range(3):
            await adaption.answer(ASK, purpose="showcase")


async def test_an_answer_that_ignores_the_schema_is_asked_again(adaption):
    adaption.answers += [reply('{"b": 1}'), reply('{"a": 2}')]
    assert (await adaption.answer(ASK, purpose="test")).output == {"a": 2}


class Fails:
    def __init__(self, error):
        self.error = error

    async def answer(self, request, *, purpose):
        raise self.error


class Says:
    async def answer(self, request, *, purpose):
        return Answer({"a": 7}, 1, 1, 1, "azure")


@pytest.mark.parametrize("error", [ModelDown("busy"), NoKey()])
async def test_the_check_takes_place_even_if_adaption_does_not_answer(error):
    assert (await SecondOpinion(Fails(error), Says()).answer(ASK, purpose="test")).by == "azure"


async def test_a_spent_budget_is_spent_for_both():
    with pytest.raises(BudgetSpent):
        await SecondOpinion(Fails(BudgetSpent()), Says()).answer(ASK, purpose="test")


async def test_without_a_key_nothing_changes(pool, monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEY", "")
    first = Says()
    assert reviewer(pool, first) is first


async def test_only_the_reviewers_ask_the_second_provider_and_the_log_says_so(shop, monkeypatch):  # noqa: F811
    staff, second = Staff([[TRY], [PROPOSE]]), Staff([])
    plain = second.answer

    async def named(request, *, purpose):
        a = await plain(request, purpose=purpose)
        return Answer(a.output, a.tokens_in, a.tokens_out, a.latency_ms, f"adaption/{config.ADAPTION_MODEL}")

    second.answer = named
    monkeypatch.setattr("tests.test_crew.crew.slot", _with(second))
    row, log = await go(shop, staff)
    assert row["status"] == "ready"
    assert set(second.asked) == {"called unaffected", "You proofread"}
    assert not {"called unaffected", "You proofread"} & set(staff.asked)
    assert log["challenge/1"]["data"]["model"].startswith("adaption/")
    assert log["investigate/1/1"]["data"]["model"] == config.LARGE


def _with(second):
    from amends import crew

    plain = crew.slot

    def slot(pool, model, name):
        return plain(pool, model, name, second)

    return slot


@pytest.fixture
async def recalled(shop):  # noqa: F811
    row, _ = await go(shop, Staff([[TRY], [PROPOSE]]))
    return await shop.fetchrow("select * from recalls where id = $1", row["recall_id"])


async def test_a_recall_becomes_training_data(shop, recalled):  # noqa: F811
    rows = [r async for r in training.rows(shop, SHOP, recalled)]
    changed = [r for r in rows if r["verdict"] == "changed"]
    assert changed and len(changed) <= len(rows) <= 2 * len(changed)
    # Later decisions followed another rule. They changed only because an earlier one did, and their question shows that.
    assert any("RULE pay for red and blue" in r["prompt"] for r in changed)
    for r in changed:  # the right answer is taught, the old one is given as the wrong one
        assert r["completion"] != r["rejected"]
        if "RULE pay for red and blue" in r["prompt"]:
            assert json.loads(r["completion"])["pay"] == "yes" and json.loads(r["rejected"])["pay"] == "no"
        assert r["agreement"] == 1
    assert [stable(r) for r in rows] == [stable(r) async for r in training.rows(shop, SHOP, recalled)]


@pytest.mark.parametrize("place", [
    {"upload_url": "https://s3.amazonaws.com/bucket/in/rows.jsonl?X-Amz-Signature=1"},
    {"upload_url": "https://bucket.s3.us-east-1.amazonaws.com/in/rows.jsonl?X-Amz-Signature=1"},
    {"upload_url": "https://s3.amazonaws.com/bucket/other?X=1", "s3_key": "in/rows.jsonl"},
])  # fmt: skip
async def test_sending_only_asks_for_the_price(place, monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEY", "pt_test_x")
    seen = []

    def handler(request):
        path = request.url.path.removeprefix("/api/v1")
        seen.append((request.method, path, request.headers.get("authorization"), request.read()))
        return httpx.Response(200, json={
            "/datasets/upload/initiate": place,
            "/datasets/upload/complete": {"dataset_id": "d1", "status": "awaiting_preprocessing"},
            "/datasets/d1/status": {"dataset_id": "d1", "status": "awaiting_input", "row_count": 2},
            "/datasets/d1/adapt": {"run_id": None, "estimate": True, "estimatedCreditsConsumed": 1.5},
        }.get(path, {}))  # fmt: skip

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        done = await training.send(http, "amends-x", b"{}\n{}\n")
    assert done["estimatedCreditsConsumed"] == 1.5 and done["rows"] == 2
    put = next(s for s in seen if s[0] == "PUT")
    assert put[2] is None and put[3] == b"{}\n{}\n"  # our key does not travel to the storage
    complete, adapt = json.loads(seen[2][3]), json.loads(seen[-1][3])
    assert complete["s3_key"] == "in/rows.jsonl" and complete["file_size_bytes"] == 6
    assert adapt["estimate"] is True and adapt["column_mapping"] == {"prompt": "prompt", "completion": "completion"}


def test_the_worker_uses_it():
    assert worker.reviewer is reviewer and ShopModel
