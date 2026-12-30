"""Adaption Labs as a second model provider: https://docs.adaptionlabs.ai

Models of one family tend to share blind spots. If the Challenger and the Proofreader come from another family than the
agents they check, they are more likely to see what those agents missed. With ADAPTION_API_KEY set, these two ask a model
that Adaption hosts. Without a key, or while Adaption does not answer, they ask Azure, and the crew's log says who it was.
"""

from typing import Any

import asyncpg

from amends import config
from amends.runtime.budget import BudgetSpent
from amends.runtime.model import Answer, AzureModel, Model, ModelDown, ModelRefused
from amends.world import Request


class AdaptionModel(AzureModel):
    """Adaption's chat completions take the same request, with other names and a bearer key."""

    def __init__(self, pool: asyncpg.Pool, *, attempts: int = 3) -> None:
        super().__init__(pool, attempts=attempts)

    def headers(self) -> dict[str, str]:
        return {"authorization": f"Bearer {config.ADAPTION_API_KEY}"}

    def address(self) -> str:
        return config.ADAPTION_BASE_URL if config.ADAPTION_API_KEY else ""

    def name(self, request: Request) -> str:
        return f"adaption/{config.ADAPTION_MODEL}"

    def body(self, request: Request) -> dict[str, Any]:
        body = super().body(request) | {"model": config.ADAPTION_MODEL}
        del body["reasoning_effort"]  # the levels differ from model to model
        return body


class SecondOpinion:
    """Asks the second provider first. Whatever goes wrong there, the check still takes place."""

    def __init__(self, second: Model, first: Model) -> None:
        self.second, self.first = second, first

    async def answer(self, request: Request, *, purpose: str) -> Answer:
        try:
            return await self.second.answer(request, purpose=purpose)
        except BudgetSpent:
            raise
        except (ModelDown, ModelRefused):
            return await self.first.answer(request, purpose=purpose)


def reviewer(pool: asyncpg.Pool, first: Model) -> Model:
    """Who checks the work of our agents: another model family if there is a key for it."""
    return SecondOpinion(AdaptionModel(pool), first) if config.ADAPTION_API_KEY else first
