"""Every team of agents that Amends can recall, with its ready-made corrections."""

from typing import Any

from amends.world import World
from worlds.airline import rules as airline_rules
from worlds.airline.desk import WORLD as AIRLINE
from worlds.patchdesk import rules as patch_rules
from worlds.patchdesk.desk import WORLD as PATCHDESK

WORLDS: dict[str, World] = {w.name: w for w in (AIRLINE, PATCHDESK)}
CORRECTIONS: dict[str, dict[str, dict[str, Any]]] = {
    AIRLINE.name: airline_rules.CORRECTIONS,
    PATCHDESK.name: patch_rules.CORRECTIONS,
}
# What visitors may edit. Messages and prompts are left out: they belong to other people.
EDITABLE = {"airline": ("policy", "bulletin"), "patchdesk": ("policy",)}
# What the recall crew may propose to correct. It has to quote a source for every correction, so it may do more.
CORRECTABLE = {"airline": ("policy", "bulletin"), "patchdesk": ("policy", "advisory")}
