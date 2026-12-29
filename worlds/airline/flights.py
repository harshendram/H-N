"""Pick real flights from the US DOT on-time file and write a small extract.

    python -m worlds.airline.flights path/to/On_Time_..._2024_7.zip

Kept from the public record: date, route, scheduled time, delay, cancellation and cause. Removed: the
airline's name and flight number. Invented: the flight number shown and the remark.
"""

import csv
import io
import json
import random
import sys
import zipfile
from pathlib import Path

OUT = Path("data/airline/flights.json")
CAUSE = {"A": "carrier", "B": "weather", "C": "air traffic control", "D": "security"}
FIELDS = {
    "CarrierDelay": "carrier",
    "WeatherDelay": "weather",
    "NASDelay": "air traffic control",
    "LateAircraftDelay": "late inbound aircraft",
}
REMARKS = {
    "carrier": [
        "hydraulic fault found at the gate", "crew reached their duty limit", "cabin crew member sick, "
        "no reserve available", "brake sensor replaced", "refuelling truck not available", "cabin not cleaned "
        "in time", "nose wheel tyre changed", "baggage loading ran late",
    ],
    "weather": ["thunderstorms at the destination", "low visibility at departure", "lightning, ramp closed"],
    "air traffic control": ["flow control at the destination", "airspace volume limits", "runway works"],
    "late inbound aircraft": [
        "inbound aircraft late, cause not recorded", "inbound aircraft late after a gate conflict",
        "inbound aircraft late after a technical check",
    ],
}  # fmt: skip
OUTAGE_REMARKS = [
    "crew-tracking system down",
    "check-in and dispatch systems offline",
    "crew out of position after the systems outage",
    "aircraft out of position after the systems outage",
]

# (first day, last day, causes, cancelled, shortest delay, longest delay, how many, outage)
PICKS = [
    (1, 18, ["carrier"], False, 185, 238, 18, False),
    (1, 18, ["carrier", "late inbound aircraft"], False, 250, 700, 24, False),
    (1, 18, ["weather", "air traffic control"], None, 200, 700, 18, False),
    (19, 23, ["carrier"], True, 0, 0, 34, True),
    (19, 23, ["carrier"], False, 185, 900, 22, True),
    (19, 23, ["weather", "air traffic control"], None, 200, 900, 16, False),
    (26, 30, ["carrier"], False, 185, 238, 38, False),
    (26, 30, ["carrier", "late inbound aircraft"], False, 250, 700, 48, False),
    (26, 30, ["carrier"], True, 0, 0, 14, False),
    (26, 30, ["weather", "air traffic control"], None, 200, 700, 22, False),
]


def main(path: str) -> None:
    rng = random.Random(20240719)
    pools: list[list[dict]] = [[] for _ in PICKS]
    archive = zipfile.ZipFile(path)
    name = next(n for n in archive.namelist() if n.endswith(".csv"))
    with archive.open(name) as raw:
        rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8"))
        head = next(rows)
        at = {k: head.index(k) for k in (
            "DayofMonth", "Reporting_Airline", "Origin", "OriginCityName", "Dest", "DestCityName", "CRSDepTime",
            "ArrDelayMinutes", "Cancelled", "CancellationCode", *FIELDS)}  # fmt: skip
        for row in rows:
            cancelled = row[at["Cancelled"]] == "1.00"
            delay = float(row[at["ArrDelayMinutes"]] or 0)
            if not cancelled and delay < 185:
                continue
            day = int(row[at["DayofMonth"]])
            if cancelled:
                cause = CAUSE.get(row[at["CancellationCode"]])
            else:
                parts = {v: float(row[at[k]] or 0) for k, v in FIELDS.items()}
                cause = max(parts, key=parts.get)
                if parts[cause] < 0.8 * delay:  # keep flights with one clear main cause
                    continue
            for i, (a, b, causes, want, lo, hi, _, _) in enumerate(PICKS):
                if a <= day <= b and cause in causes and (want is None or want == cancelled):
                    if cancelled or lo <= delay <= hi:
                        pools[i].append({
                            "day": day, "from": row[at["Origin"]], "from_city": row[at["OriginCityName"]],
                            "to": row[at["Dest"]], "to_city": row[at["DestCityName"]],
                            "departs": row[at["CRSDepTime"]].zfill(4), "cancelled": cancelled,
                            "delay_min": int(delay), "cause": cause, "_airline": row[at["Reporting_Airline"]],
                        })  # fmt: skip
                        break
    flights, number = [], 1000
    for pool, (*_, count, outage) in zip(pools, PICKS, strict=True):
        by_airline: dict[str, list[dict]] = {}
        for f in pool:
            by_airline.setdefault(f.pop("_airline"), []).append(f)
        names = sorted(by_airline)
        for i in range(count):  # take turns between airlines, so that no single one is singled out
            f = rng.choice(by_airline[names[i % len(names)]])
            number += rng.randint(3, 19)
            remark = rng.choice(OUTAGE_REMARKS if outage else REMARKS[f["cause"]])
            flights.append({"id": f"MA{number}-{f['day']:02d}", **f, "outage": outage, "remark": remark})
    OUT.write_text(json.dumps(flights, indent=1), encoding="utf-8", newline="\n")
    print(len(flights), "flights;", "pool sizes", [len(p) for p in pools])


if __name__ == "__main__":
    main(sys.argv[1])
