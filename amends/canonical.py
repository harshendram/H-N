"""Stable text and hashes, so that equal things compare equal byte for byte."""

import hashlib
import json
from typing import Any


def stable(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value: Any) -> str:
    return hashlib.sha256(stable(value).encode()).hexdigest()
