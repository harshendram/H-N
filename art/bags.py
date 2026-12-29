"""Suitcases for the claims desk and freight for the patch desk. Each stands on y = 0, its broad side towards the viewer.

"body" is tinted for every single piece on the website. "strap" is only drawn once a decision has been checked.
"""

import math

from shapes import Part, arc, box, join, loft, plate, rod, rounded, sweep, tube


def strap(h, d, low, x=0.1, wide=0.075, fine=True, lift=0.0) -> Part:
    """A luggage strap around front, top, back and bottom, with its buckle."""
    t, r = 0.007, 0.045
    ring = [
        (x, p[1] + low + (h - low) / 2, p[0]) for p in rounded(d + 0.012 + lift, h - low + 0.012, r, 3 if fine else 1)
    ]
    band = sweep(
        ring,
        [(-t / 2, -wide / 2), (t / 2, -wide / 2), (t / 2, wide / 2), (-t / 2, wide / 2)],
        "strap",
        closed=True,
        up=(1, 0, 0),
    )
    if not fine:
        return band
    y = low + (h - low) * 0.62
    front = d / 2 + 0.012 + lift / 2
    buckle = box(wide + 0.02, 0.05, 0.016, "trim", 0.004).at(x, y, front) + box(
        wide - 0.01, 0.022, 0.02, "steel", 0.003
    ).at(x, y, front)
    return band + buckle


def handle(wide, rise, y, x=0.0, z=0.0, r=0.011, fine=True) -> Part:
    steps = 5 if fine else 1
    path = [(x - wide / 2, y - 0.01, z), *[(x + px, y + py, z) for px, py in arc(-wide / 2 + rise, 0, rise, 180, 90, steps)],
            *[(x + px, y + py, z) for px, py in arc(wide / 2 - rise, 0, rise, 90, 0, steps)], (x + wide / 2, y - 0.01, z)]  # fmt: skip
    return tube(path, r, "rubber", 8 if fine else 4)


def tag(x, y, z, fine=True) -> Part:
    """The paper tag from the check-in desk."""
    card = box(0.05, 0.13, 0.003, "paper", 0).at(0, -0.09, 0)
    if fine:
        bars = [
            box(w, 0.045, 0.004, "trim", 0).at(dx, -0.095, 0)
            for dx, w in (
                (-0.017, 0.004),
                (-0.010, 0.002),
                (-0.005, 0.005),
                (0.003, 0.002),
                (0.009, 0.004),
                (0.016, 0.003),
            )
        ]
        card = join(
            [
                card,
                *bars,
                box(0.036, 0.01, 0.004, "blue", 0).at(0, -0.05, 0),
                tube([(0, -0.03, 0), (0.006, 0, -0.012), (0, 0.012, -0.03)], 0.003, "paper", 5),
            ]
        )
    return card.turn("x", -9).turn("z", 7).at(x, y, z)


def wheel(x, z, fine=True) -> Part:
    if not fine:
        return box(0.05, 0.06, 0.05, "rubber", 0).at(x, 0.03, z)
    pair = [rod(0.026, 0.016, "rubber", 14, "x", bevel=0.004).at(dx, 0.026, 0) for dx in (-0.013, 0.013)]
    return join(
        [*pair, rod(0.012, 0.05, "steel", 8, "x").at(0, 0.026, 0), box(0.05, 0.03, 0.05, "trim", 0.01).at(0, 0.055, 0)]
    ).at(x, 0, z)


def ribbed(fine: bool) -> Part:
    """Hard shell with upright ribs."""
    w, h, d, low = 0.54, 0.84, 0.28, 0.06

    def ring(y, inset):
        wide, deep, r = w - 2 * inset, d - 2 * inset, 0.06 - inset * 0.4
        points = rounded(wide, deep, r, 4 if fine else 1)
        if fine:  # eight ribs on the front and on the back
            corner, flat, ribs = 5, wide - 2 * r, 8
            wave = [
                (flat * (0.5 - i / (ribs * 4)), deep / 2 - 0.0045 * (1 + math.cos(2 * math.pi * i / 4)))
                for i in range(1, ribs * 4)
            ]
            points = (
                points[:corner]
                + wave
                + points[corner : 3 * corner]
                + [(-x, -z) for x, z in wave]
                + points[3 * corner :]
            )
        return [(x, y, z) for x, z in points]

    top = h - 0.02
    steps = (
        ((low, 0.03), (low + 0.012, 0.012), (low + 0.035, 0.0), (top - 0.045, 0.0), (top - 0.015, 0.012), (top, 0.034))
        if fine
        else ((low, 0.02), (low + 0.03, 0), (top - 0.03, 0), (top, 0.025))
    )
    parts = [loft([ring(y, i) for y, i in steps], "body", 60)]
    parts += [wheel(x, z, fine) for x in (-0.2, 0.2) for z in (-0.09, 0.09)]
    parts.append(handle(0.16, 0.034, top, fine=fine))
    if fine:
        parts.append(
            plate(rounded(w + 0.006, top - low + 0.004, 0.05, 5), 0.014, "trim", 0.003).at(0, (top + low) / 2, 0)
        )
        parts.append(handle(0.16, 0.03, 0, r=0.01).turn("z", -90).at(w / 2, low + 0.4, 0))
        parts.append(box(0.24, 0.016, 0.034, "trim", 0.006).at(0, top + 0.004, -0.085))
        parts.append(box(0.06, 0.02, 0.006, "steel", 0.003).at(-0.17, top - 0.09, d / 2 + 0.001))
        parts.append(box(0.05, 0.03, 0.02, "steel", 0.004).at(w / 2 + 0.002, low + 0.62, 0))
    parts += [tag(-0.05, top + 0.02, 0.04, fine), strap(top, d, low, fine=fine, lift=0.002)]
    return join(parts)


def metal(fine: bool) -> Part:
    """Cabin case with cross ribs and metal corners."""
    w, h, d, low = 0.44, 0.62, 0.26, 0.055
    tall = h - low
    parts = [
        plate(rounded(w, tall, 0.045, 5 if fine else 1), d, "body", 0.026 if fine else 0.02, 3 if fine else 1).at(
            0, low + tall / 2, 0
        )
    ]
    parts += [wheel(x, z, fine) for x in (-0.15, 0.15) for z in (-0.08, 0.08)]
    parts.append(handle(0.15, 0.032, h, fine=fine))
    if fine:
        for i in range(9):
            y = low + 0.06 + i * (tall - 0.12) / 8
            for s in (1, -1):
                parts.append(box(w - 0.07, 0.014, 0.012, "body", 0.005, 1).at(0, y, s * d / 2))
        parts.append(plate(rounded(w + 0.008, tall + 0.008, 0.048, 6), 0.026, "steel", 0.005).at(0, low + tall / 2, 0))
        for x in (-1, 1):
            for y in (low + 0.03, h - 0.03):
                for z in (-1, 1):
                    parts.append(
                        box(0.062, 0.062, 0.05, "steel", 0.02, 2).at(x * (w / 2 - 0.027), y, z * (d / 2 - 0.021))
                    )
        for x in (-0.13, 0.13):
            parts.append(box(0.035, 0.05, 0.014, "steel", 0.004).at(x, h - 0.012, 0.018))
        parts.append(box(0.17, 0.014, 0.03, "trim", 0.005).at(0, h + 0.004, -0.08))
    parts += [tag(-0.05, h + 0.02, 0.04, fine), strap(h, d, low, 0.09, 0.068, fine=fine, lift=0.012 if fine else 0)]
    return join(parts)


def soft(fine: bool) -> Part:
    """Fabric case with pockets, zips and piping."""
    w, h, d, low = 0.52, 0.76, 0.24, 0.05
    tall = h - low
    parts = [
        plate(rounded(w, tall, 0.07, 5 if fine else 1), d, "body", 0.03 if fine else 0.025, 3 if fine else 1).at(
            0, low + tall / 2, -0.02
        )
    ]
    front = d / 2 - 0.02
    pocket = plate(rounded(w - 0.09, 0.36, 0.05, 4 if fine else 1), 0.06, "body", 0.02 if fine else 0, 2).at(
        0, low + 0.235, front + 0.018
    )
    parts += [pocket, handle(0.17, 0.034, h, fine=fine)]
    parts += [wheel(x, -0.09, fine) for x in (-0.18, 0.18)]
    if fine:
        parts.append(plate(rounded(w - 0.13, 0.16, 0.04, 4), 0.04, "body", 0.014, 2).at(0, low + 0.55, front + 0.008))
        for ow, oh, y, z in (
            (w - 0.088, 0.362, low + 0.235, front + 0.024),
            (w - 0.128, 0.162, low + 0.55, front + 0.014),
        ):
            parts.append(tube([(px, py + y, z) for px, py in rounded(ow, oh, 0.05, 4)], 0.0045, "trim", 5, closed=True))
        for z in (front - 0.02, -d / 2 + 0.002):
            parts.append(
                tube(
                    [(px, py + low + tall / 2, z) for px, py in rounded(w + 0.002, tall + 0.002, 0.07, 5)],
                    0.007,
                    "trim",
                    6,
                    closed=True,
                )
            )
        parts += [box(0.07, 0.05, 0.03, "rubber", 0.01).at(x, 0.025, 0.05) for x in (-0.17, 0.17)]
        parts.append(box(0.012, 0.035, 0.006, "steel", 0.002).turn("z", 8).at(0.12, low + 0.405, front + 0.05))
        parts.append(box(0.09, 0.03, 0.006, "leather", 0.003).at(0, low + 0.55, front + 0.029))
        parts.append(handle(0.18, 0.026, 0, r=0.01).turn("z", -90).at(w / 2, low + 0.42, -0.02))
    parts += [tag(-0.06, h + 0.02, 0.03, fine), strap(h, d + 0.05, low, 0.12, fine=fine, lift=0.012).at(0, 0, 0.008)]
    return join(parts)


def vintage(fine: bool) -> Part:
    """Old travelling case, carried on its long side."""
    w, h, d = 0.62, 0.42, 0.22
    parts = [box(w, h, d, "body", 0.022, 3 if fine else 1).at(0, h / 2 + 0.008, 0)]
    parts.append(handle(0.17, 0.04, h + 0.008, r=0.013, fine=fine).paint("leather"))
    if fine:
        parts.append(box(w + 0.006, 0.014, d + 0.006, "leather", 0.004).at(0, h * 0.66, 0))
        for x in (-1, 1):
            for y in (0.04, h - 0.024):
                for z in (-1, 1):
                    parts.append(
                        box(0.08, 0.08, 0.075, "leather", 0.022, 2).at(x * (w / 2 - 0.034), y, z * (d / 2 - 0.032))
                    )
        for x in (-0.19, 0.19):
            belt = sweep(
                [(x, p[1] + h / 2 + 0.008, p[0]) for p in rounded(d + 0.01, h + 0.01, 0.03, 3)],
                [(-0.003, -0.017), (0.003, -0.017), (0.003, 0.017), (-0.003, 0.017)],
                "leather",
                closed=True,
                up=(1, 0, 0),
            )
            parts += [
                belt,
                box(0.05, 0.04, 0.012, "steel", 0.004).at(x, h * 0.55, d / 2 + 0.008),
                box(0.026, 0.02, 0.014, "leather", 0.002).at(x, h * 0.55, d / 2 + 0.009),
            ]
            parts.append(box(0.04, 0.05, 0.016, "steel", 0.005).at(x * 0.52, h * 0.7, d / 2 + 0.004))
        parts += [box(0.04, 0.03, 0.05, "leather", 0.008).at(x, h + 0.014, 0) for x in (-0.085, 0.085)]
        parts += [
            box(0.035, 0.012, 0.035, "rubber", 0.004).at(x, 0.005, z) for x in (-0.24, 0.24) for z in (-0.07, 0.07)
        ]
        sticker = [
            box(0.085, 0.06, 0.003, "blue", 0.001).turn("z", 9).at(0.03, 0.13, d / 2 + 0.0015),
            rod(0.036, 0.004, "paper", 20, "z").at(-0.075, 0.18, d / 2 + 0.001),
        ]
        parts += sticker
    parts += [tag(-0.05, h + 0.03, 0.05, fine), strap(h + 0.008, d, 0.0, 0.03, 0.068, fine=fine, lift=0.006)]
    return join(parts)


def duffel(fine: bool) -> Part:
    """Travel bag with webbing handles."""
    w, h, d = 0.62, 0.36, 0.32
    n = 20 if fine else 6

    def ring(x, k):
        out = []
        for i in range(n):
            a = 2 * math.pi * i / n
            c, s = math.cos(a), math.sin(a)
            r = 1 / (abs(c) ** 3.2 + abs(s) ** 3.2) ** (1 / 3.2)
            sag = 1 - 0.05 * math.sin(math.pi * (x / w + 0.5)) if s > 0 else 1
            out.append((x, 0.012 + h / 2 + k * r * s * h / 2 * sag, k * r * c * d / 2))
        return out

    steps = (
        (
            (-0.5, 0.72),
            (-0.488, 0.9),
            (-0.45, 0.985),
            (-0.3, 1),
            (0, 1.012),
            (0.3, 1),
            (0.45, 0.985),
            (0.488, 0.9),
            (0.5, 0.72),
        )
        if fine
        else ((-0.5, 0.8), (-0.45, 1), (0.45, 1), (0.5, 0.8))
    )
    parts = [loft([ring(x * w, k) for x, k in steps], "body", 60)]
    if fine:
        for z in (-1, 1):
            path = [
                (-0.13, 0.02, z * d * 0.5),
                (-0.13, h * 0.72, z * (d / 2 + 0.006)),
                (-0.1, h + 0.03, z * 0.09),
                (-0.05, h + 0.085, z * 0.05),
                (0.05, h + 0.085, z * 0.05),
                (0.1, h + 0.03, z * 0.09),
                (0.13, h * 0.72, z * (d / 2 + 0.006)),
                (0.13, 0.02, z * d * 0.5),
            ]
            parts.append(
                sweep(path, [(-0.004, -0.017), (0.004, -0.017), (0.004, 0.017), (-0.004, 0.017)], "trim", up=(1, 0, 0))
            )
        parts.append(box(w * 0.86, 0.006, 0.022, "trim", 0.002).at(0, h + 0.008, 0))
        parts += [
            plate(rounded(0.2, 0.17, 0.03), 0.012, "trim", 0.004).turn("y", 90).at(s * (w / 2 - 0.002), h / 2, 0)
            for s in (-1, 1)
        ]
        parts.append(box(0.022, 0.03, 0.008, "steel", 0.002).at(0.22, h + 0.012, 0.012))
        parts.append(plate(rounded(0.15, 0.13, 0.02), 0.02, "body", 0.006).at(0, 0.16, d / 2 + 0.002))
    else:
        parts.append(handle(0.2, 0.08, h - 0.01, fine=False))
    parts += [tag(-0.1, h + 0.05, 0.1, fine), strap(h + 0.012, d, 0.012, 0.0, 0.068, fine=fine, lift=0.014)]
    return join(parts)


# Freight for the patch desk


def label(x, y, z, fine) -> Part:
    sheet = box(0.15, 0.1, 0.002, "paper", 0)
    if fine:
        sheet = join(
            [
                sheet,
                *[
                    box(w, 0.034, 0.003, "trim", 0).at(dx, -0.02, 0)
                    for dx, w in (
                        (-0.05, 0.006),
                        (-0.038, 0.003),
                        (-0.028, 0.008),
                        (-0.014, 0.003),
                        (-0.004, 0.006),
                        (0.01, 0.003),
                        (0.02, 0.008),
                        (0.036, 0.004),
                        (0.048, 0.006),
                    )
                ],
                box(0.07, 0.008, 0.003, "trim", 0).at(-0.022, 0.032, 0),
                box(0.04, 0.008, 0.003, "trim", 0).at(-0.037, 0.016, 0),
            ]
        )
    return sheet.at(x, y, z)


def carton(w, h, d, fine: bool) -> Part:
    parts = [
        box(w, h, d, "body", 0.007, 1).at(0, h / 2, 0),
        label(-w * 0.2, h * 0.66, d / 2 + 0.002, fine),
        tag(0.05, h * 0.99, d / 2 + 0.008, fine),
    ]
    if fine:
        parts.append(box(0.055, 0.002, d + 0.002, "tape", 0).at(0, h + 0.0005, 0))
        parts += [box(0.055, 0.09, 0.002, "tape", 0).at(0, h - 0.044, s * (d / 2 + 0.0008)) for s in (-1, 1)]
        parts.append(box(0.003, 0.0025, d - 0.01, "trim", 0).at(0, h + 0.0012, 0))
        for x in (w * 0.22, w * 0.32):  # this way up
            parts.append(box(0.008, 0.045, 0.002, "trim", 0).at(x, h * 0.2, d / 2 + 0.001))
            parts.append(
                plate([(-0.016, 0), (0.016, 0), (0, 0.022)], 0.002, "trim").at(x, h * 0.2 + 0.02, d / 2 + 0.001)
            )
    parts.append(strap(h, d, 0.0, w * 0.18, fine=fine))
    return join(parts)


def crate(fine: bool) -> Part:
    """Reusable plastic crate with a lid."""
    w, h, d = 0.58, 0.38, 0.34
    parts = [
        box(w - 0.03, h - 0.04, d - 0.03, "body", 0.014, 2 if fine else 1).at(0, (h - 0.04) / 2, 0),
        box(w, 0.045, d, "body", 0.012, 2 if fine else 1).at(0, h - 0.022, 0),
    ]
    if fine:
        parts += [
            box(0.016, h - 0.1, 0.014, "body", 0.004).at(x, (h - 0.08) / 2, s * (d / 2 - 0.014))
            for x in (-0.24, -0.16, -0.08, 0, 0.08, 0.16, 0.24)
            for s in (-1, 1)
        ]
        parts += [box(0.014, 0.035, 0.14, "trim", 0.006).at(s * (w / 2 - 0.013), h * 0.62, 0) for s in (-1, 1)]
        parts += [box(0.05, 0.05, 0.012, "trim", 0.004).at(x, h - 0.03, d / 2 + 0.003) for x in (-0.2, 0.2)]
        parts.append(box(w - 0.08, 0.008, d - 0.08, "body", 0.004).at(0, h + 0.002, 0))
    parts += [
        label(-0.03, h * 0.45, d / 2 + 0.0, fine),
        tag(0.17, h * 0.98, d / 2 + 0.01, fine),
        strap(h, d, 0.0, 0.1, fine=fine),
    ]
    return join(parts)


def flight_case(fine: bool) -> Part:
    """Case for a server, with metal edges."""
    w, h, d, low = 0.56, 0.62, 0.34, 0.05
    parts = [box(w, h - low, d, "body", 0.008, 1).at(0, (h + low) / 2, 0)] + [
        wheel(x, z, fine) for x in (-0.21, 0.21) for z in (-0.11, 0.11)
    ]
    if fine:
        e = 0.022
        for y in (low + e / 2, h - e / 2):
            parts += [box(w + 0.006, e, e, "steel", 0.004).at(0, y, s * (d / 2 - e / 2 + 0.003)) for s in (-1, 1)]
            parts += [box(e, e, d + 0.006, "steel", 0.004).at(s * (w / 2 - e / 2 + 0.003), y, 0) for s in (-1, 1)]
        parts += [
            box(e, h - low, e, "steel", 0.004).at(
                x * (w / 2 - e / 2 + 0.003), (h + low) / 2, z * (d / 2 - e / 2 + 0.003)
            )
            for x in (-1, 1)
            for z in (-1, 1)
        ]
        parts += [
            box(0.055, 0.055, 0.055, "steel", 0.02, 2).at(x * (w / 2 - 0.022), y, z * (d / 2 - 0.022))
            for x in (-1, 1)
            for y in (low + 0.024, h - 0.022)
            for z in (-1, 1)
        ]
        parts += [
            box(0.075, 0.09, 0.012, "steel", 0.004).at(x, h * 0.72, d / 2 + 0.004)
            + box(0.022, 0.05, 0.02, "trim", 0.004).at(x, h * 0.72, d / 2 + 0.006)
            for x in (-0.17, 0.17)
        ]
        parts.append(box(w + 0.007, 0.012, d + 0.007, "steel", 0.003).at(0, h * 0.72, 0))
    parts += [
        label(-0.02, h * 0.42, d / 2 + 0.002, fine),
        tag(0.0, h * 1.0, d / 2 + 0.012, fine),
        strap(h, d, low, 0.09, fine=fine, lift=0.012),
    ]
    return join(parts)


SUITCASES = [ribbed, metal, soft, vintage, duffel]
FREIGHT = [
    lambda f: carton(0.5, 0.52, 0.34, f),
    crate,
    lambda f: carton(0.4, 0.74, 0.3, f),
    flight_case,
    lambda f: carton(0.6, 0.3, 0.32, f),
]


def tray() -> Part:
    """One tray of the sorting loop. It carries two suitcases side by side across the belt (z)."""
    parts = [
        box(0.7, 0.03, 1.32, "rubber", 0.01).at(0, -0.015, 0),
        box(0.6, 0.012, 0.03, "mint", 0.004).at(0, 0.002, 0),
    ]
    parts += [box(0.7, 0.07, 0.03, "mint", 0.01).at(0, 0.012, s * 0.66) for s in (-1, 1)]
    parts += [box(0.02, 0.035, 1.3, "mint", 0.006).at(s * 0.34, 0.0, 0) for s in (-1, 1)]
    parts.append(box(0.3, 0.14, 0.5, "black", 0).at(0, -0.1, 0))
    return join(parts)
