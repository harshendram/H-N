"""The baggage hall as a cut-open architect's model. All positions come from plan.json, which the website reads too."""

import math

import numpy as np
from scene import PLAN as P
from shapes import Part, bar, box, join, plate, rod, rounded, sweep, tube, turned

H, L, LOOP, B = P["hall"], P["lanes"], P["loop"], P["board"]
LONG = L["rows"] * L["row"]
MID = (LOOP["near"] + LOOP["far"]) / 2
R = (LOOP["near"] - LOOP["far"]) / 2


def upper(p):
    """Only what can be seen from above."""
    keep = p.t[p.v[p.t, 1].mean(1) > -0.3 * p.v[:, 1].max()]
    used, new = np.unique(keep, return_inverse=True)
    return Part(p.v[used], p.n[used], new.reshape(-1, 3), p.m[used])


def lane_x(i):
    return (i - (L["count"] - 1) / 2) * L["pitch"]


def lane_y(deep):
    return L["low"] + L["rise"] * deep / LONG


def walls():
    parts, wn = [], P["windows"]
    wide, step, t = H["right"] - H["left"], (H["right"] - H["left"]) / wn["count"], 0.45
    z = H["back"] - t / 2
    low, high, top = wn["bottom"], wn["top"], H["height"]
    parts.append(box(wide, 1.5, t, "plinth", 0.0, cuts=0.75).at(0, 0.75, z))
    parts.append(box(wide, 0.07, t + 0.1, "pale", 0.015, cuts=2.8).at(0, 1.53, z))
    parts.append(box(wide, low - 1.56, t, "wall", 0.0, cuts=0.62).at(0, (low + 1.56) / 2, z))
    parts.append(box(wide, top - high, t, "wall", 0.0, cuts=0.62).at(0, (top + high) / 2, z))
    parts.append(box(wide + 0.9, 0.1, t + 0.12, "cut", 0.01, cuts=2.8).at(0, top + 0.05, z))
    for i in range(wn["count"]):
        x, w = H["left"] + (i + 0.5) * step, wn["width"]
        pier = step - w
        parts.append(
            box(pier if i else pier / 2, high - low, t, "wall", 0.0, cuts=0.62).at(
                H["left"] + (i * step if i else pier / 4), (high + low) / 2, z
            )
        )
        parts.append(box(w + 0.24, 0.09, t + 0.34, "pale", 0.02, cuts=1.6).at(x, low - 0.03, z + 0.1))
        for dx in (-w / 2, -w / 6, w / 6, w / 2):
            parts.append(box(0.07, high - low, 0.12, "green", 0.0, cuts=1.4).at(x + dx, (high + low) / 2, z))
        for y in (low + 0.05, low + (high - low) * 0.36, low + (high - low) * 0.68, high - 0.04):
            parts.append(box(w, 0.06, 0.1, "green", 0.0, cuts=1.6).at(x, y, z))
    parts.append(
        box((step - wn["width"]) / 2, high - low, t, "wall", 0.0, cuts=0.62).at(
            H["right"] - (step - wn["width"]) / 4, (high + low) / 2, z
        )
    )
    for i in range(1, wn["count"]):
        x = H["left"] + i * step
        parts.append(box(0.46, top, 0.34, "wall", 0.02, cuts=0.62).at(x, top / 2, H["back"] + 0.17))
        parts.append(box(0.62, 0.5, 0.46, "plinth", 0.03).at(x, 0.25, H["back"] + 0.2))
    # Side walls, cut open towards the viewer
    for s, x, front in ((-1, H["left"], -10.6), (1, H["right"], -13.4)):
        long = front - H["back"] + t
        zc = (front + H["back"] - t) / 2
        parts.append(box(t, 1.5, long, "plinth", 0.0, cuts=0.75).at(x + s * t / 2, 0.75, zc))
        parts.append(box(t + 0.1, 0.07, long, "pale", 0.015, cuts=2.8).at(x + s * t / 2, 1.53, zc))
        parts.append(box(t, top - 1.56, long, "wall", 0.0, cuts=0.62).at(x + s * t / 2, (top + 1.56) / 2, zc))
        parts.append(box(t + 0.12, 0.1, long + 0.06, "cut", 0.01, cuts=2.8).at(x + s * t / 2, top + 0.05, zc))
        parts.append(box(t + 0.02, top, 0.07, "cut", 0.0, cuts=2.8).at(x + s * t / 2, top / 2, front + 0.03))
    # Pipes and a cable tray on the wall
    for y, r, m in ((3.05, 0.07, "pale"), (2.8, 0.045, "yellow"), (2.62, 0.045, "steel")):
        parts.append(
            tube(
                [
                    (H["left"] + 0.1, y, H["back"] + 0.55),
                    *[(x, y, H["back"] + 0.55) for x in np.arange(-22, 23, 2.0)],
                    (H["right"] - 0.1, y, H["back"] + 0.55),
                ],
                r,
                m,
                7,
            )
        )
    parts += [
        box(0.05, 0.62, 0.3, "steel", 0).at(H["left"] + i * step, 2.85, H["back"] + 0.5) for i in range(1, wn["count"])
    ]
    return join(parts)


TIP = -12.4  # the roof is cut open here


def _upper(q):
    return 9.75 + 0.2 * q, H["back"] + (TIP - H["back"]) * q


def _lower(q):
    return 8.35 + 1.43 * q, H["back"] + 0.3 + (TIP - H["back"] - 0.1) * q


def trusses():
    parts, step = [], (H["right"] - H["left"]) / P["windows"]["count"]
    back, tip = H["back"], TIP
    for i in range(1, P["windows"]["count"]):
        x = H["left"] + i * step
        a, b, c = (x, 9.75, back), (x, 9.95, tip), (x, 8.35, back + 0.3)
        parts += [bar(a, b, 0.12, 0.14, "green", cuts=1.6), bar(c, (x, 9.78, tip + 0.2), 0.12, 0.12, "green", cuts=1.6)]
        n = 6
        for k in range(n):
            u, v = k / n, (k + 0.5) / n
            (ay, az), (by, bz), (cy, cz) = _lower(u), _upper(v), _lower(u + 1 / n if k < n - 1 else 0.97)
            parts += [
                bar((x, ay, az), (x, by, bz), 0.06, 0.06, "green"),
                bar((x, by, bz), (x, cy, cz), 0.06, 0.06, "green"),
            ]
        parts.append(box(0.3, 0.5, 0.12, "steel", 0.01).at(x, 9.7, back + 0.36))
    for z in (-18.2, -16.3, -14.4, -12.5):
        parts.append(
            box(H["right"] - H["left"] - step * 1.6, 0.1, 0.1, "pale", 0.0, cuts=1.8).at(0, 10.02 + (z + 19) * 0.03, z)
        )
    return join(parts)


LAMPS = []  # where light comes from at night: x, y, z, strength


def pendant(x, y, z, drop, strength=1.0, size=1.0):
    LAMPS.append((x, y - drop, z, strength))
    shade = turned(
        [(0.05, 0.3), (0.09, 0.28), (0.12, 0.2), (0.34, 0.03), (0.35, 0.0), (0.33, 0.0), (0.11, 0.17), (0.0, 0.17)],
        "green",
        18,
    )
    bulb = turned([(0.0, 0.05), (0.2, 0.05), (0.24, 0.09), (0.0, 0.1)], "lamp", 14)
    return join([shade, bulb]).scale(size, size, size).at(x, y - drop, z) + rod(
        0.012, drop - 0.28 * size, "black", 5, "y", caps=False
    ).at(x, y - (drop - 0.28 * size) / 2, z)


def lanes():
    parts, count = [], L["count"]
    r, pitch = 0.034, 0.24
    roller = upper(rod(r, L["pitch"] - 0.16, "roller", 8, "x", caps=False))
    number = int(LONG / pitch)
    for i in range(count):
        x = lane_x(i)
        parts += [roller.at(x, lane_y((k + 0.5) * pitch) - r, L["front"] - (k + 0.5) * pitch) for k in range(number)]
        parts.append(
            bar(
                (x, lane_y(0) - 0.13, L["front"]),
                (x, lane_y(LONG) - 0.13, L["front"] - LONG),
                L["pitch"] - 0.08,
                0.02,
                "pan",
                0,
                cuts=0.7,
            )
        )
        # The slide from the lane to the loop. It carries the number of the day.
        z0, z1 = L["front"] + 0.02, LOOP["far"] - 0.76
        parts.append(
            bar(
                (x, L["low"] - 0.03, z0),
                (x, LOOP["height"] + 0.0, z1),
                L["pitch"] - 0.16,
                0.04,
                "pale",
                0.008,
                cuts=0.5,
            )
        )
        parts.append(box(L["pitch"] - 0.14, 0.05, 0.05, "steel", 0.012).at(x, L["low"] - 0.01, L["front"] + 0.01))

    def slope(d, up=0.0):
        return lane_y(d) + up, L["front"] - d

    for i in range(count + 1):
        x = lane_x(i) - L["pitch"] / 2
        (ya, za), (yb, zb) = slope(-0.02, 0.0), slope(LONG, 0.0)
        parts.append(bar((x, ya, za), (x, yb, zb), 0.09, 0.2, "green", 0.012, cuts=1.0))
        parts.append(bar((x, ya + 0.115, za), (x, yb + 0.115, zb), 0.05, 0.03, "steel", 0.0, cuts=1.0))
        parts.append(
            bar(
                (x, L["low"] + 0.03, L["front"]),
                (x, LOOP["height"] + 0.06, LOOP["far"] - 0.76),
                0.05,
                0.1,
                "green",
                0.008,
            )
        )
        edge = i in (0, count)  # what the pans hide is left out
        for d in (0.35, 3.9, 7.6, 11.3, LONG - 0.3)[: 5 if edge else 1]:
            y, z = slope(d)
            parts += [
                box(0.06, y - 0.08, 0.06, "pale", 0, cuts=0.7).at(x, (y - 0.08) / 2, z),
                box(0.15, 0.016, 0.15, "steel", 0).at(x, 0.008, z),
            ]
        if edge:
            for d in (0.35, 7.6):
                y, z = slope(d)
                parts.append(bar((x, 0.2, z), (x, slope(d + 3.6)[0] - 0.14, z - 3.6), 0.035, 0.035, "pale"))
    wide = count * L["pitch"] + 0.1
    for d in (0.35,):
        y, z = slope(d)
        parts.append(box(wide, 0.09, 0.07, "pale", 0, cuts=1.36).at(0, y - 0.2, z))
    y, z = slope(LONG + 0.03, 0.12)
    parts.append(box(wide, 0.34, 0.05, "green", 0.01, cuts=1.36).at(0, y, z))
    return join(parts)


def track(offset, y, steps=14, cut=1.25):
    """A path beside the middle of the loop. A positive offset lies outside."""
    out, n = [], round(2 * LOOP["half"] / cut)
    r = R + offset
    for k in range(n):
        out.append((-LOOP["half"] + 2 * LOOP["half"] * k / n, y, MID - r))
    out += [
        (LOOP["half"] + r * math.sin(math.pi * k / steps), y, MID - r * math.cos(math.pi * k / steps))
        for k in range(steps)
    ]
    for k in range(n):
        out.append((LOOP["half"] - 2 * LOOP["half"] * k / n, y, MID + r))
    out += [
        (-LOOP["half"] - r * math.sin(math.pi * k / steps), y, MID + r * math.cos(math.pi * k / steps))
        for k in range(steps)
    ]
    return out


def loop():
    parts, y = [], LOOP["height"]
    skirt = [(-0.035, -0.17), (0.035, -0.17), (0.035, 0.1), (0.02, 0.12), (-0.02, 0.12), (-0.035, 0.1)]
    for offset in (-0.76, 0.76):
        parts.append(sweep(track(offset, y - 0.03), skirt, "pale", closed=True, smooth=35))
        parts.append(
            sweep(
                track(offset, y - 0.23),
                [(-0.02, -0.04), (0.02, -0.04), (0.02, 0.04), (-0.02, 0.04)],
                "green",
                closed=True,
                smooth=35,
            )
        )
    parts.append(
        sweep(
            track(0, y - 0.26),
            [(-0.7, -0.03), (0.7, -0.03), (0.7, 0.03), (-0.7, 0.03)],
            "black",
            closed=True,
            smooth=35,
        )
    )
    for z in (LOOP["near"], LOOP["far"]):
        for x in np.arange(-LOOP["half"] + 0.6, LOOP["half"], 2.72):
            for s in (-1, 1):
                parts += [
                    box(0.08, y - 0.24, 0.08, "green", 0).at(x, (y - 0.24) / 2, z + s * 0.62),
                    box(0.18, 0.016, 0.18, "steel", 0).at(x, 0.008, z + s * 0.62),
                ]
            parts.append(box(0.06, 0.06, 1.24, "green", 0).at(x, 0.2, z))
    for x in (-13, -4.3, 4.4, 13.2):  # drives
        unit = join(
            [
                box(0.75, 0.36, 0.5, "green", 0.03).at(0, 0.28, 0),
                rod(0.13, 0.42, "steel", 14, "x", bevel=0.02).at(0.5, 0.3, 0),
                *[box(0.012, 0.3, 0.32, "steel", 0).at(0.34 + 0.05 * k, 0.3, 0) for k in range(6)],
                box(0.2, 0.12, 0.01, "yellow", 0).at(-0.15, 0.34, 0.255),
            ]
        )
        parts.append(unit.at(x, 0, MID))
    for x in np.arange(-19, 20, 3.4):  # light barriers
        parts.append(
            box(0.07, 0.16, 0.06, "black", 0.01).at(x, y + 0.15, LOOP["far"] - 0.76)
            + box(0.03, 0.03, 0.01, "beacon", 0).at(x, y + 0.18, LOOP["far"] - 0.725)
        )
    for s in (-1, 1):  # railings around the ends
        cx, r = s * LOOP["half"], R + 1.35
        a = [
            (cx + s * r * math.sin(math.radians(q)), 1.02, MID - r * math.cos(math.radians(q)))
            for q in range(0, 181, 15)
        ]
        parts += [tube(a, 0.028, "yellow", 7), tube([(x, 0.58, z) for x, _, z in a], 0.02, "yellow", 6)]
        parts += [rod(0.026, 1.02, "yellow", 7, "y").at(x, 0.51, z) for x, _, z in a[::3]]
        parts += [box(0.14, 0.014, 0.14, "steel", 0).at(x, 0.007, z) for x, _, z in a[::3]]
    return join(parts)


def scanner(x, light):
    """A tunnel that the suitcases pass through."""
    parts, long = [], 2.3
    half, top, r = 1.06, 2.4, 0.42

    def over(grow):
        w, t, q = half + grow, top + grow, r + grow
        return [(0, 0.02, -w), (0, 0.9, -w), *[(0, t - q + q * math.sin(math.radians(a)), -w + q - q * math.cos(math.radians(a))) for a in range(0, 91, 15)],
                *[(0, t - q + q * math.cos(math.radians(a)), w - q + q * math.sin(math.radians(a))) for a in range(0, 91, 15)], (0, 0.9, w), (0, 0.02, w)]  # fmt: skip

    def section(thick, wide, r=0.05):
        return [(b, a) for a, b in rounded(wide, thick, r, 2)]

    shell = sweep(over(0.0), section(0.3, long, 0.07), "pale", up=(1, 0, 0), smooth=38)
    parts.append(shell)
    parts.append(sweep(over(0.155), section(0.03, 0.34, 0.012), "green", up=(1, 0, 0), smooth=38))
    for dx in (-0.72, 0, 0.72):
        parts.append(sweep(over(-0.158), section(0.025, 0.09, 0.01), light, up=(1, 0, 0), smooth=38).at(dx, 0, 0))
    for s in (-1, 1):
        parts.append(
            sweep(over(0.0), section(0.05, 0.025, 0.008), light, up=(1, 0, 0), smooth=38).at(
                s * (long / 2 + 0.004), 0, 0
            )
        )
        parts += [
            box(0.012, 0.44, 0.2, "rubber", 0)
            .turn("x", k * 0.4 - 1.4)
            .at(s * (long / 2 - 0.12), 2.02, -0.78 + k * 0.222)
            for k in range(8)
        ]
    # Service side towards the viewer
    parts += [
        plate(rounded(0.62, 0.42, 0.04), 0.03, "black", 0.01).at(-0.62, 1.62, half + 0.16),
        plate(rounded(0.54, 0.34, 0.03), 0.034, "screen").at(-0.62, 1.62, half + 0.163),
    ]
    parts += [
        box(0.9, 0.9, 0.02, "pale", 0.012).at(0.45, 1.1, half + 0.155),
        box(0.12, 0.03, 0.05, "black", 0.01).at(0.12, 1.12, half + 0.18),
    ]
    parts += [
        rod(0.03, 0.03, m, 12, "z").at(-0.8 + 0.12 * k, 1.27, half + 0.16)
        for k, m in enumerate(("beacon", "yellow", "gate"))
    ]
    parts += [box(0.5, 0.014, 0.02, "trim", 0).at(0.45, 0.45 + 0.05 * k, half + 0.158) for k in range(4)]
    parts += [
        box(0.95, 0.3, 0.95, "pale", 0.04, 2).at(0.35, top + 0.3, -0.1),
        box(0.6, 0.22, 0.6, "green", 0.03).at(-0.62, top + 0.26, -0.2),
    ]
    parts += [box(0.7, 0.012, 0.02, "trim", 0).at(0.35, top + 0.22 + 0.045 * k, 0.38) for k in range(4)]
    # Sign: the words are drawn on the website
    for dx in (-0.95, 0.95):
        parts.append(box(0.06, 0.62, 0.06, "green", 0).at(dx, top + 0.4, half - 0.12))
    parts.append(box(3.3, 0.66, 0.1, "green", 0.025, 2).at(0, top + 0.92, half - 0.1))
    return join(parts).at(x, 0, LOOP["near"])


def bed(name, light):
    b, parts = P[name], []
    long, wide = b["rows"] * b["row"], b["cols"] * b["col"]

    def y(d):
        return b["high"] + (b["low"] - b["high"]) * d / long

    group, r, pitch = 2 * b["col"], 0.032, 0.2
    n = b["cols"] // 2
    roller = upper(rod(r, group - 0.1, "roller", 8, "x", caps=False))
    for i in range(n):
        x = b["left"] + (i + 0.5) * group
        parts += [
            roller.at(x, y((k + 0.5) * pitch) - r, b["start"] + (k + 0.5) * pitch) for k in range(int(long / pitch))
        ]
        parts.append(
            bar(
                (x, y(0) - 0.12, b["start"]),
                (x, y(long) - 0.12, b["start"] + long),
                group - 0.05,
                0.02,
                "pan",
                0,
                cuts=0.6,
            )
        )
        parts.append(
            bar(
                (x, LOOP["height"], LOOP["near"] + 0.8),
                (x, b["high"] - 0.02, b["start"] + 0.02),
                group - 0.08,
                0.03,
                "steel",
                0.0,
                cuts=0.8,
            )
        )
    for i in range(n + 1):
        x = b["left"] + i * group
        edge = i in (0, n)
        parts.append(
            bar(
                (x, LOOP["height"] + 0.05, LOOP["near"] + 0.8), (x, y(0) + 0.02, b["start"]), 0.05, 0.12, "green", 0.008
            )
        )
        parts.append(
            bar(
                (x, y(0) + (0.05 if edge else -0.02), b["start"] - 0.02),
                (x, y(long) + (0.05 if edge else -0.02), b["start"] + long + 0.02),
                0.09 if edge else 0.05,
                0.24 if edge else 0.09,
                "green",
                0.012,
                cuts=0.8,
            )
        )
        for d in (0.3, long / 2, long - 0.3):
            parts += [
                box(0.06, y(d) - 0.1, 0.06, "pale", 0).at(x, (y(d) - 0.1) / 2, b["start"] + d),
                box(0.14, 0.014, 0.14, "steel", 0).at(x, 0.007, b["start"] + d),
            ]
    c, z = b["left"] + wide / 2, b["start"] + long
    parts.append(box(wide + 0.14, 0.32, 0.08, "pale", 0.02, 2, cuts=1.44).at(c, y(long) - 0.02, z + 0.06))
    parts.append(box(wide - 0.1, 0.05, 0.03, light, 0.008, cuts=1.44).at(c, y(long) + 0.03, z + 0.105))
    parts.append(box(wide + 0.14, 0.05, 0.06, "rubber", 0.015, cuts=1.44).at(c, y(long) + 0.16, z + 0.05))
    # Sign on two posts at the back edge
    sx = b["left"] + (1.9 if name == "owed" else 2.3)
    for dx in (-1.2, 1.2):
        parts.append(box(0.07, 2.35, 0.07, "green", 0).at(sx + dx, 1.17, LOOP["near"] + 1.12))
    parts.append(box(3.6, 0.72, 0.09, "green", 0.025, 2).at(sx, 2.5, LOOP["near"] + 1.12))
    return join(parts)


def way_out():
    e, b = P["exit"], P["owed"]
    a, z, y = b["left"] - 0.3, e["gate"], e["height"]
    parts, wide, c = [], z - a, (a + z) / 2
    parts.append(box(wide, 0.06, 0.86, "rubber", 0.02, cuts=1.4).at(c, y - 0.03, e["z"]))
    for s in (-1, 1):
        parts.append(box(wide, 0.2, 0.07, "pale", 0.015, cuts=1.4).at(c, y - 0.06, e["z"] + s * 0.48))
        parts.append(box(wide, 0.03, 0.03, "green", 0.0, cuts=1.4).at(c, y + 0.055, e["z"] + s * 0.48))
    parts.append(rod(0.05, 0.9, "steel", 12, "z").at(a, y - 0.05, e["z"]))
    for x in np.arange(a + 0.4, z, 2.4):
        parts += [box(0.06, y - 0.12, 0.06, "pale", 0).at(x, (y - 0.12) / 2, e["z"] + s * 0.42) for s in (-1, 1)] + [
            box(0.05, 0.05, 0.84, "pale", 0).at(x, 0.12, e["z"])
        ]
    # An aircraft container takes the suitcases in
    x0, x1, w, h = z - 0.35, z + 1.75, 1.0, 1.9
    outline = [(-w, 0.18), (w * 0.55, 0.18), (w, 0.66), (w, h), (-w, h)]
    shell = [bar((x0, *p[::-1]), (x1, *p[::-1]), 0.05, 0.05, "steel") for p in outline]
    for (za, ya), (zb, yb) in zip(outline, outline[1:] + outline[:1], strict=True):
        for x in (x0, x1):
            shell.append(bar((x, ya, za), (x, yb, zb), 0.06, 0.06, "steel", 0.008))
        mid, size = ((ya + yb) / 2, (za + zb) / 2), math.hypot(yb - ya, zb - za)
        skin = box(x1 - x0, 0.02, size, "steel", 0, cuts=0.7).turn("x", math.degrees(math.atan2(ya - yb, zb - za)))
        shell.append(skin.at((x0 + x1) / 2, *mid))
    shell.append(plate(outline, 0.02, "black").turn("y", 90).at(x1 - 0.05, 0, 0).scale(1, 1, -1))
    shell += [
        box(0.012, 0.98, 0.13, "mint", 0).turn("x", 1.5 * ((k % 3) - 1)).at(x0 + 0.03, 1.36, -0.88 + k * 0.142)
        for k in range(13)
    ]
    shell += [box(x1 - x0 - 0.2, 0.03, 0.03, "pale", 0).at((x0 + x1) / 2, 0.75 + 0.35 * k, w + 0.012) for k in range(3)]
    parts.append(join(shell).at(0, 0, e["z"]))
    parts += [
        box(x1 - x0, 0.1, 2.1, "yellow", 0.02).at((x0 + x1) / 2, 0.09, e["z"]),
        box(0.1, 0.09, 2.0, "gate", 0.02).at(x0 - 0.02, h + 0.1, e["z"]),
    ]
    parts += [
        box(0.08, 2.5, 0.08, "green", 0).at(x0 - 0.12, 1.25, e["z"] - 1.15),
        box(0.08, 2.5, 0.08, "green", 0).at(x0 - 0.12, 1.25, e["z"] + 1.15),
        box(0.1, 0.62, 2.9, "green", 0.025, 2).at(x0 - 0.12, 2.62, e["z"]),
    ]
    return join(parts)


def cabin(i, light):
    """A control room. Its light shows whether this worker is alive."""
    c = P["cabins"][i]
    w, h, d = 3.1, 2.5, 2.2
    parts = [
        box(w + 0.1, 0.14, d + 0.1, "black", 0.02).at(0, 0.07, 0),
        box(w, 0.86, d, "green", 0.03, 2, cuts=0.9).at(0, 0.57, 0),
        box(w + 0.04, 0.05, d + 0.04, "pale", 0.012).at(0, 1.02, 0),
    ]
    parts += [
        box(w - 0.3, 1.16, 0.02, light, 0).at(0, 1.6, d / 2 - 0.42),
        box(w - 0.3, 0.02, d - 0.4, light, 0).at(0, 2.15, 0),
    ]
    parts += [box(0.02, 1.16, d - 0.4, light, 0).at(s * (w / 2 - 0.42), 1.6, 0) for s in (-1, 1)]
    for sx in (-1, 1):
        parts += [
            box(0.13, 1.2, 0.13, "pale", 0.02).at(sx * (w / 2 - 0.065), 1.6, z * (d / 2 - 0.065)) for z in (-1, 1)
        ]
    parts += [box(0.06, 1.16, 0.08, "pale", 0.01).at(x, 1.6, d / 2 - 0.05) for x in (-0.5, 0.5)] + [
        box(0.08, 1.16, 0.06, "pale", 0.01).at(s * (w / 2 - 0.05), 1.6, 0.1) for s in (-1, 1)
    ]
    parts += [
        box(w + 0.36, 0.16, d + 0.36, "pale", 0.04, 2, cuts=0.9).at(0, h - 0.2, 0),
        box(w + 0.1, 0.06, d + 0.1, "cut", 0.01).at(0, h - 0.09, 0),
    ]
    # Someone's workplace behind the glass
    z = d / 2 - 0.26
    parts += [
        box(2.4, 0.05, 0.26, "wood", 0.01).at(0, 1.14, z),
        box(0.46, 0.3, 0.03, "black", 0.012).at(-0.98, 1.36, z - 0.02),
        box(0.46, 0.3, 0.03, "black", 0.012).at(-0.02, 1.36, z - 0.02),
        box(0.05, 0.1, 0.05, "black", 0).at(-0.98, 1.19, z),
        box(0.05, 0.1, 0.05, "black", 0).at(-0.02, 1.19, z),
    ]
    parts += [
        turned([(0, 0), (0.035, 0), (0.04, 0.09), (0, 0.09)], "beacon", 10).at(0.72, 1.165, z),
        turned([(0, 0), (0.06, 0), (0.05, 0.1), (0, 0.1)], "white", 10).at(1.0, 1.165, z),
        *[
            turned([(0, 0), (0.05, 0.1), (0.03, 0.2), (0, 0.24)], "leaf", 7).turn("x", a).at(1.0, 1.24, z)
            for a in (-22, 0, 20)
        ],
    ]
    parts += [
        box(0.9, 0.34, 0.6, "pale", 0.03, 2).at(0.6, h + 0.12, -0.3),
        rod(0.2, 0.02, "black", 18, "y").at(0.6, h + 0.3, -0.3),
        box(0.8, 0.012, 0.02, "trim", 0).at(0.6, h + 0.06, 0.005),
        box(0.8, 0.012, 0.02, "trim", 0).at(0.6, h + 0.14, 0.005),
    ]
    parts += [
        rod(0.02, 0.3, "steel", 8, "y").at(-1.1, h + 0.08, 0.5),
        turned([(0.09, 0), (0.09, 0.03), (0.075, 0.05), (0.07, 0.17), (0, 0.21)], "beacon", 14).at(-1.1, h + 0.2, 0.5),
    ]
    parts += [
        box(0.02, 1.9, 0.8, "pale", 0.01).at(-w / 2 - 0.005, 1.1, -0.45),
        box(0.05, 0.03, 0.12, "steel", 0.008).at(-w / 2 - 0.04, 1.1, -0.16),
        box(0.5, 0.13, 0.9, "steel", 0.01).at(-w / 2 - 0.27, 0.07, -0.45),
    ]
    parts.append(box(1.35, 0.4, 0.05, "pale", 0.015).at(0.62, 0.62, d / 2 + 0.02))
    return join(parts).at(c["x"], 0, c["z"])


def desk():
    """Where unclear cases wait for a person."""
    parts = [
        plate(rounded(4.4, 2.5, 0.5, 6), 0.1, "mint", 0.02).turn("x", 90).at(0, 0.05, 0),
        plate(rounded(3.3, 1.7, 0.3, 5), 0.012, "plinth").turn("x", 90).at(0, 0.106, 0.05),
    ]
    parts += [
        box(2.1, 0.055, 0.86, "wood", 0.014, 2).at(0, 0.86, 0),
        box(0.5, 0.62, 0.7, "pale", 0.015).at(-0.72, 0.52, 0),
        box(0.06, 0.72, 0.7, "pale", 0.01).at(0.98, 0.47, 0),
    ]
    parts += [box(0.44, 0.012, 0.012, "trim", 0).at(-0.72, 0.34 + 0.2 * k, 0.355) for k in range(3)]
    paper = join(
        [box(0.21, 0.006, 0.297, "paper", 0).turn("y", k * 7 - 9).at(0.006 * k, 0.006 * k, 0) for k in range(5)]
    )
    parts += [
        paper.at(-0.02, 0.892, 0.1),
        box(0.23, 0.05, 0.31, "paper", 0.003).turn("y", 6).at(0.42, 0.914, -0.06),
        box(0.24, 0.004, 0.32, "blue", 0).turn("y", 6).at(0.42, 0.941, -0.06),
    ]
    stamp = turned(
        [(0.0, 0), (0.045, 0), (0.045, 0.025), (0.018, 0.04), (0.016, 0.08), (0.032, 0.11), (0.024, 0.14), (0, 0.145)],
        "leather",
        14,
    )
    parts += [
        stamp.at(0.17, 0.888, 0.2),
        box(0.13, 0.022, 0.09, "black", 0.006).at(0.72, 0.9, 0.22),
        box(0.11, 0.004, 0.07, "blue", 0).at(0.72, 0.912, 0.22),
    ]
    lamp = [
        turned([(0, 0), (0.1, 0), (0.1, 0.02), (0.02, 0.03), (0, 0.03)], "green", 16),
        tube([(0, 0.02, 0), (-0.05, 0.28, 0), (0.1, 0.5, 0.05), (0.2, 0.5, 0.08)], 0.011, "steel", 7),
        turned([(0.02, 0.1), (0.05, 0.09), (0.115, 0), (0.105, 0), (0, 0.07)], "green", 16)
        .turn("z", 18)
        .at(0.24, 0.42, 0.09),
        turned([(0, 0.01), (0.07, 0.01), (0, 0.05)], "lamp", 12).turn("z", 18).at(0.24, 0.415, 0.09),
    ]
    parts.append(join(lamp).at(-0.72, 0.888, -0.18))
    LAMPS.append((P["desk"]["x"] - 0.45, 1.75, P["desk"]["z"] + 0.1, 0.35))
    parts += [
        turned([(0, 0), (0.04, 0), (0.042, 0.09), (0.035, 0.09), (0, 0.02)], "white", 14).at(0.86, 0.888, -0.16),
        box(0.52, 0.34, 0.025, "black", 0.01).turn("x", -8).turn("y", 180).at(-0.05, 1.16, -0.24),
        box(0.16, 0.012, 0.14, "black", 0.004).at(-0.05, 0.894, -0.26),
        box(0.03, 0.16, 0.02, "black", 0).at(-0.05, 0.96, -0.27),
    ]
    chair = [
        box(0.5, 0.08, 0.48, "trim", 0.03, 2).at(0, 0.5, 0),
        box(0.46, 0.56, 0.07, "trim", 0.03, 2).turn("x", 8).at(0, 0.86, -0.24),
        rod(0.03, 0.34, "steel", 10, "y").at(0, 0.3, 0),
    ]
    chair += [
        bar((0, 0.14, 0), (0.28 * math.cos(q), 0.09, 0.28 * math.sin(q)), 0.04, 0.035, "black")
        + rod(0.03, 0.03, "black", 8, "x").at(0.28 * math.cos(q), 0.035, 0.28 * math.sin(q))
        for q in np.arange(5) * 2 * math.pi / 5
    ]
    parts.append(join(chair).turn("y", 14).at(0.12, 0.1, -0.85))
    pot = [turned([(0, 0), (0.17, 0), (0.21, 0.34), (0.18, 0.34), (0.17, 0.3), (0, 0.3)], "white", 18)]
    for k in range(13):
        a, lean, tall = k * 2.4, 16 + (k * 37) % 34, 0.55 + 0.05 * ((k * 5) % 7)
        blade = plate(
            [(0, 0), (0.05, tall * 0.3), (0.045, tall * 0.65), (0, tall), (-0.045, tall * 0.65), (-0.05, tall * 0.3)],
            0.006,
            "leaf",
        )
        pot.append(blade.turn("x", lean).turn("y", math.degrees(a)).at(0.05 * math.sin(a), 0.28, 0.05 * math.cos(a)))
    parts += [
        join(pot).at(-1.75, 0.1, -0.55),
        box(0.5, 1.05, 0.55, "pale", 0.015).at(1.75, 0.62, -0.5),
        *[box(0.44, 0.28, 0.01, "white", 0.006).at(1.75, 0.3 + 0.32 * k, -0.22) for k in range(3)],
        *[box(0.12, 0.02, 0.02, "steel", 0).at(1.75, 0.38 + 0.32 * k, -0.205) for k in range(3)],
    ]
    return join(parts).at(P["desk"]["x"], 0, P["desk"]["z"])


def board():
    w, h, d = B["cols"] * B["cell"] + 0.8, B["rows"] * B["line"] + 0.62, 0.5
    parts = [box(w, h, d, "black", 0.05, 2, cuts=1.6).at(0, 0, -d / 2 - 0.02)]
    for s in (-1, 1):
        parts += [
            box(w + 0.1, 0.1, d + 0.16, "green", 0.02, cuts=1.6).at(0, s * (h / 2 + 0.03), -d / 2 + 0.02),
            box(0.1, h + 0.16, d + 0.16, "green", 0.02, cuts=1.2).at(s * (w / 2 + 0.03), 0, -d / 2 + 0.02),
        ]
    front = join(parts).turn("x", math.degrees(B["tilt"]))
    ropes = [
        tube([(x, h / 2, -0.25), (x, 9.7 - B["y"], -0.05)], 0.022, "steel", 6)
        for x in (-w * 0.42, -w * 0.14, w * 0.14, w * 0.42)
    ]
    return join(
        [
            front,
            *ropes,
            bar((-w / 2, 9.72 - B["y"], -0.05), (w / 2, 9.72 - B["y"], -0.05), 0.12, 0.12, "green", cuts=1.6),
        ]
    ).at(B["x"], B["y"], B["z"])


def lamps():
    """Posts between the two runs of the loop, and pendants over the lanes."""
    parts = []
    for x in np.arange(-17.6, 18, 7.04):
        parts += [
            rod(0.055, 4.5, "green", 10, "y").at(x, 2.25, MID),
            box(0.34, 0.03, 0.34, "steel", 0.01).at(x, 0.015, MID),
            rod(0.085, 0.7, "green", 10, "y", bevel=0.02).at(x, 0.35, MID),
        ]
        parts.append(
            tube(
                [
                    (x, 4.35 + 0.35 * math.sin(math.radians(q)), MID - 1.25 * math.cos(math.radians(q)))
                    for q in range(0, 181, 18)
                ],
                0.03,
                "green",
                7,
            )
        )
        parts += [pendant(x, 4.4, MID + s * 1.25, 0.42, 0.8, 1.1) for s in (-1, 1)]
    for x in (-19.4, 8.9, 14.5, 20.0):
        parts.append(pendant(x, 9.8, -12.5, 2.5, 1.3, 1.3))
    return join(parts)


def cart(x, z, turn):
    parts = [
        box(2.2, 0.1, 1.25, "steel", 0.02, cuts=0.8).at(0, 0.42, 0),
        box(2.3, 0.07, 1.35, "yellow", 0.015, cuts=0.8).at(0, 0.36, 0),
    ]
    parts += [
        rod(0.19, 0.12, "rubber", 16, "z", bevel=0.03).at(px, 0.19, pz)
        + rod(0.09, 0.13, "steel", 10, "z").at(px, 0.19, pz)
        for px in (-0.75, 0.75)
        for pz in (-0.5, 0.5)
    ]
    parts += [rod(0.025, 1.3, "green", 7, "y").at(px, 1.1, pz) for px in (-1.05, 1.05) for pz in (-0.58, 0.58)]
    parts += [
        box(2.25, 0.05, 1.3, "green", 0.02, cuts=0.8).at(0, 1.77, 0),
        bar((1.1, 0.34, 0), (1.75, 0.2, 0), 0.05, 0.05, "black"),
        box(0.03, 1.1, 1.15, "mint", 0, cuts=0.25).at(-1.05, 1.1, 0),
    ]
    return join(parts).turn("y", turn).at(x, 0, z)


def things():
    """Small things that make a place look used."""
    parts = [cart(-22.6, 8.0, 96), cart(-22.3, 11.1, 84)]
    for x, z in ((-21.9, 5.9), (21.6, 6.9), (11.9, 6.6)):
        parts.append(turned([(0.19, 0), (0.19, 0.03), (0.13, 0.04), (0.04, 0.46), (0, 0.48)], "yellow", 14).at(x, 0, z))
        parts.append(turned([(0.098, 0.18), (0.07, 0.3)], "white", 14).at(x, 0, z))
    # Along the back wall
    parts += [
        turned([(0, 0), (0.09, 0), (0.09, 0.5), (0.04, 0.58), (0, 0.6)], "beacon", 14).at(x, 0.9, H["back"] + 0.75)
        for x in (-23.4, 23.6)
    ]
    clock = [rod(0.72, 0.16, "green", 32, "z", bevel=0.03), rod(0.64, 0.17, "white", 32, "z").at(0, 0, 0.012)]
    clock += [box(0.035, 0.1, 0.01, "black", 0).at(0, 0.54, 0.105).turn("z", 30 * k) for k in range(12)]
    clock += [
        box(0.05, 0.36, 0.014, "black", 0).at(0, 0.15, 0.115).turn("z", -222),
        box(0.035, 0.52, 0.014, "black", 0).at(0, 0.22, 0.13).turn("z", -145),
        rod(0.05, 0.05, "beacon", 12, "z").at(0, 0, 0.11),
    ]
    parts.append(join(clock).at(P["hall"]["left"] + 8 * 50 / 9, 6.6, H["back"] + 0.44))
    # Stacked empty tubs and a ladder at the right wall
    tub = join([box(0.75, 0.24, 0.5, "mint", 0.03, 2), box(0.8, 0.04, 0.55, "plinth", 0.012).at(0, 0.12, 0)])
    parts += [tub.turn("y", (k * 37) % 9 - 4).at(23.4, 0.13 + 0.2 * k, -9.4) for k in range(7)] + [
        tub.turn("y", (k * 53) % 7 - 3).at(23.5, 0.13 + 0.2 * k, -10.3) for k in range(4)
    ]
    ladder = [rod(0.022, 3.4, "steel", 6, "y").at(s * 0.21, 1.7, 0) for s in (-1, 1)] + [
        rod(0.015, 0.42, "steel", 6, "x").at(0, 0.3 + 0.3 * k, 0) for k in range(10)
    ]
    parts.append(join(ladder).turn("x", -11).at(-22.2, 0, H["back"] + 1.35))
    parts += [
        rod(0.05, 1.0, "yellow", 12, "y", bevel=0.02).at(x, 0.5, z)
        for x, z in ((12.3, 7.2), (12.3, 10.0), (21.3, 7.2), (21.3, 9.9), (-20.4, 12.3), (-9.6, 12.3))
    ]
    return join(parts)


def build() -> Part:
    """The whole hall. Fills LAMPS on the way."""
    LAMPS.clear()
    parts = {
        "walls": walls(), "trusses": trusses(), "lanes": lanes(), "loop": loop(), "scan_a": scanner(P["scan"]["corrected"], "scan_a"), "scan_b": scanner(P["scan"]["original"], "scan_b"),
        "owed": bed("owed", "blue"), "person": bed("person", "white"), "exit": way_out(), "cabin_a": cabin(0, "cabin_a"), "cabin_b": cabin(1, "cabin_b"), "desk": desk(), "board": board(), "lamps": lamps(), "things": things(),
    }  # fmt: skip
    for name, p in parts.items():
        print(f"{name}: {len(p.v):,} points, {len(p.t):,} triangles", flush=True)
    return join(parts.values())


def floor() -> Part:
    w, d = H["right"] - H["left"] + 0.9, H["front"] - H["back"] + 0.45
    z = (H["front"] + H["back"] - 0.45) / 2
    return box(w, 0.5, d, "cut", 0.02).at(0, -0.256, z)
