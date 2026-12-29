"""Every team of agents that Amends can recall, with its ready-made corrections."""

from typing import Any

from amends.world import World
from worlds.airline import rules as airline_rules
from worlds.airline.desk import WORLD as AIRLINE

WORLDS: dict[str, World] = {AIRLINE.name: AIRLINE}
CORRECTIONS: dict[str, dict[str, dict[str, Any]]] = {AIRLINE.name: airline_rules.CORRECTIONS}
# What visitors may edit. Messages and prompts are left out: they belong to other people.
EDITABLE = {"airline": ("policy", "bulletin")}
