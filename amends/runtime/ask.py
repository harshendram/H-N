"""Ask one agent one question, and keep only answers that pass the agent's own check."""

from amends.runtime.model import Answer, Model, ModelRefused
from amends.world import Agent, Request, Slots


async def ask(model: Model, agent: Agent, slots: Slots, request: Request, *, purpose: str, tries: int = 4) -> Answer:
    reason = ""
    for _ in range(tries):
        answer = await model.answer(request, purpose=purpose)
        try:
            agent.check(answer.output, slots)
            return answer
        except ValueError as error:
            reason = str(error)
    raise ModelRefused(f"{agent.name} kept giving invalid answers: {reason}")
