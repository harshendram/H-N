"""The model client: one structured answer per call, with retries that respect the provider."""

import asyncio
import json
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol

import asyncpg
import httpx

from amends import config
from amends.runtime import budget, limiter
from amends.world import Request


class ModelRefused(Exception):
    """The provider will not answer this request, however often we ask."""


class ModelDown(Exception):
    """The provider cannot answer right now."""


class NoKey(ModelDown):
    """No model key is set, so only stored answers are available."""


@dataclass
class Answer:
    output: dict[str, Any]
    tokens_in: int
    tokens_out: int
    latency_ms: int


class Model(Protocol):
    async def answer(self, request: Request, *, purpose: str) -> Answer: ...


class Breaker:
    """Stops calling a provider that keeps failing, then lets one probe through."""

    def __init__(self, failures: int = 6, rest: float = 15.0) -> None:
        self.failures, self.rest, self.count, self.until = failures, rest, 0, 0.0

    def guard(self) -> None:
        if self.count >= self.failures and time.monotonic() < self.until:
            raise ModelDown("resting after repeated failures")

    def ok(self) -> None:
        self.count = 0

    def fail(self) -> None:
        self.count += 1
        if self.count >= self.failures:
            self.until = time.monotonic() + self.rest


class AzureModel:
    def __init__(self, pool: asyncpg.Pool, *, attempts: int = 7) -> None:
        self.pool, self.attempts, self.breaker = pool, attempts, Breaker()
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(75, connect=10),  # the large model gets longer, see below
            limits=httpx.Limits(max_connections=80, max_keepalive_connections=40),
            headers={"api-key": config.AZURE_API_KEY},
        )

    async def close(self) -> None:
        await self.http.aclose()

    async def answer(self, request: Request, *, purpose: str) -> Answer:
        if not (config.AZURE_BASE_URL and config.AZURE_API_KEY):
            raise NoKey
        body = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "reasoning_effort": request.effort,
            "max_completion_tokens": config.ROOM[request.model],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": request.schema},
            },
        }
        patience = 300 if request.model == config.LARGE else 75
        last, cut_off = "no attempt", 0
        for attempt in range(self.attempts):
            self.breaker.guard()
            await budget.check(self.pool, purpose)
            await limiter.take(self.pool, request.model, visitor=purpose == "visitor")
            began = time.monotonic()
            try:
                reply = await self.http.post(
                    f"{config.AZURE_BASE_URL}/chat/completions",
                    json=body,
                    timeout=httpx.Timeout(patience, connect=10),
                )
            except httpx.HTTPError as error:
                last = type(error).__name__
                self.breaker.fail()
                await asyncio.sleep(min(2**attempt, 20) * random.uniform(0.5, 1))
                continue
            if reply.status_code == 200:
                self.breaker.ok()
                data = reply.json()
                usage = data["usage"]
                tokens = usage["prompt_tokens"], usage["completion_tokens"]
                await budget.charge(self.pool, purpose, budget.price(request.model, *tokens))
                if limit := reply.headers.get("x-ratelimit-limit-requests"):
                    await limiter.learn(self.pool, request.model, float(limit))
                choice = data["choices"][0]
                if choice["finish_reason"] == "content_filter" or choice["message"].get("refusal"):
                    raise ModelRefused("the provider's content filter stopped the answer")
                if choice["finish_reason"] == "length":
                    cut_off += 1
                    if cut_off == 2:  # every try is paid for, and a third would hardly be shorter
                        raise ModelRefused("the answer did not fit into its limit twice")
                try:
                    output = json.loads(choice["message"]["content"])
                except (TypeError, ValueError):
                    last = f"unreadable answer ({choice['finish_reason']})"
                    continue
                return Answer(output, *tokens, int((time.monotonic() - began) * 1000))
            if reply.status_code == 429:
                last = "429"
                wait = float(reply.headers.get("retry-after") or 2**attempt)
                await limiter.pause(self.pool, request.model, wait)
                await asyncio.sleep(min(wait, 20) * random.uniform(0.6, 1))
                continue
            if reply.status_code in (400, 422):
                raise ModelRefused(f"{reply.status_code}: {reply.text[:300]}")
            if reply.status_code in (401, 403, 404):  # a wrong key or a missing model says nothing about the question
                raise ModelDown(f"{reply.status_code}: {reply.text[:300]}")
            last = str(reply.status_code)
            self.breaker.fail()
            await asyncio.sleep(min(2**attempt, 20) * random.uniform(0.5, 1))
        raise ModelDown(last)
