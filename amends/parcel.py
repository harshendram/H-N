"""Carry files out of a container that can neither write files nor be reached: through its log.

    python -m amends.parcel FOLDER < log      puts the files back together

A file is written as numbered lines of text. A missing or damaged line is an error, never a silent gap.
"""

import base64
import gzip
import hashlib
import re
import sys
from pathlib import Path

WIDTH = 8000  # characters in one log line
_LINE = re.compile(r"PARCEL (\S+) (\d+)/(\d+) ([0-9a-f]{12}) (\S*)")


def send(name: str, data: bytes) -> None:
    text = base64.b64encode(gzip.compress(data, mtime=0)).decode()
    parts = [text[i : i + WIDTH] for i in range(0, len(text), WIDTH)]
    mark = hashlib.sha256(data).hexdigest()[:12]
    for i, part in enumerate(parts, 1):
        print(f"PARCEL {name} {i}/{len(parts)} {mark} {part}", flush=True)


def deliver(path: Path, data: bytes) -> None:
    """Write the file here, or send it through the log if this machine has no disk to write to."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        send(path.name, data)


def collect(log: str) -> dict[str, bytes]:
    found: dict[str, dict[int, str]] = {}
    facts: dict[str, tuple[int, str]] = {}
    for name, i, n, mark, part in _LINE.findall(log):
        found.setdefault(name, {})[int(i)] = part
        facts[name] = int(n), mark
    out = {}
    for name, parts in found.items():
        n, mark = facts[name]
        if set(parts) != set(range(1, n + 1)):
            raise ValueError(f"{name}: {len(parts)} of {n} parts arrived")
        data = gzip.decompress(base64.b64decode("".join(parts[i] for i in range(1, n + 1))))
        if hashlib.sha256(data).hexdigest()[:12] != mark:
            raise ValueError(f"{name}: damaged on the way")
        out[name] = data
    return out


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    for name, data in collect(sys.stdin.read()).items():
        target = folder / Path(name).name  # never outside the folder
        target.write_bytes(data)
        print(f"{target}: {len(data):,} bytes")
