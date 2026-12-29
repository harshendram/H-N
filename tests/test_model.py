import httpx
import pytest

from amends import config
from amends.runtime.model import AzureModel, ModelDown, ModelRefused
from amends.world import Request, schema


def reply(content, finish="stop"):
    return httpx.Response(200, json={
        "choices": [{"finish_reason": finish, "message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 10},
    })  # fmt: skip


@pytest.fixture
def model(pool, monkeypatch):
    monkeypatch.setattr(config, "AZURE_BASE_URL", "https://model.test")
    monkeypatch.setattr(config, "AZURE_API_KEY", "x")
    made, seen, answers = AzureModel(pool), [], []

    def handler(request):
        seen.append(request)
        return answers.pop(0)

    made.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    made.seen, made.answers = seen, answers
    return made


def ask(name):
    return Request(name, "low", "s", "u", schema(a={"type": "integer"}))


async def test_a_cut_off_answer_is_paid_for_twice_at_most(model):
    model.answers += [reply("", "length")] * 5
    with pytest.raises(ModelRefused, match="did not fit"):
        await model.answer(ask(config.LARGE), purpose="test")
    assert len(model.seen) == 2


async def test_a_busy_provider_is_asked_again(model):
    model.answers += [httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(503), reply('{"a": 1}')]
    assert (await model.answer(ask(config.MEDIUM), purpose="test")).output == {"a": 1}


async def test_the_large_model_gets_more_room(model):
    model.answers += [reply('{"a": 1}'), reply('{"a": 1}')]
    for name in (config.MEDIUM, config.LARGE):
        await model.answer(ask(name), purpose="test")
    small, large = (r.read().decode() for r in model.seen)
    assert '"max_completion_tokens":3000' in small and '"max_completion_tokens":16000' in large


@pytest.mark.parametrize("status", [401, 403, 404])
async def test_a_wrong_key_is_not_taken_for_a_refusal(model, status):
    model.answers += [httpx.Response(status, text="no access")]
    with pytest.raises(ModelDown, match=str(status)):
        await model.answer(ask(config.MEDIUM), purpose="test")
    assert len(model.seen) == 1
