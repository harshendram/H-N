import os

import pytest

from amends import parcel


def test_files_survive_the_trip_through_a_log(capsys):
    files = {"a.json": b"{}", "big.bin": os.urandom(50_000), "empty": b""}
    for name, data in files.items():
        parcel.send(name, data)
    lines = capsys.readouterr().out.splitlines()
    noisy = "\n".join(["started", *reversed(lines), "done"])  # other output, and lines out of order
    assert parcel.collect(noisy) == files


def test_a_lost_or_changed_line_is_noticed(capsys):
    parcel.send("x", os.urandom(20_000))
    lines = capsys.readouterr().out.splitlines()
    with pytest.raises(ValueError, match="parts arrived"):
        parcel.collect("\n".join(lines[:-1]))
    swapped = [lines[0].replace(" 1/", " 2/", 1), lines[1].replace(" 2/", " 1/", 1), *lines[2:]]
    with pytest.raises((ValueError, OSError, EOFError)):
        parcel.collect("\n".join(swapped))
