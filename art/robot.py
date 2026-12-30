"""The people of the Recall House. All of them are rubber stamps: a round knob to hold, a waist, a wide foot with ink on it.

Every robot is made of three pieces that the website moves by itself: the body, the head (turns at the neck) and the right arm
(turns at the shoulder). The tool in the hand says who it is. Origin: the floor under the robot, looking towards +z.
"""

import math

from shapes import Part, arc, box, join, plate, rod, rounded, tube, turned

NECK = (0.0, 0.80, 0.0)
SHOULDER = (0.235, 0.655, 0.02)
KINDS = ["reader", "analyst", "adjudicator", "keeper", "engineer", "cashier", "guide"]


def ball(r, material, sides=16, rings=9, flat=1.0) -> Part:
    return turned(
        [(r * math.sin(math.pi * i / rings), -r * flat * math.cos(math.pi * i / rings)) for i in range(rings + 1)],
        material,
        sides,
    )


def body(kind: str) -> Part:
    main = "petrol" if kind in ("engineer", "guide") else "shell"
    foot = turned([(0.345, 0.0), (0.352, 0.012), (0.352, 0.05), (0.34, 0.06)], "ink", 26)
    plinth = turned(
        [(0.33, 0.06), (0.372, 0.06), (0.386, 0.075), (0.386, 0.15), (0.372, 0.168), (0.33, 0.175)], "petrol", 26
    )
    bell = turned(
        [(0.33, 0.175), (0.318, 0.20), (0.285, 0.25), (0.245, 0.32), (0.214, 0.40), (0.197, 0.48), (0.196, 0.55), (0.205, 0.62),
         (0.203, 0.68), (0.182, 0.725), (0.14, 0.752), (0.09, 0.762)], main, 26)  # fmt: skip
    ring = turned([(0.334, 0.172), (0.346, 0.18), (0.346, 0.196), (0.324, 0.205)], "brass", 26)
    neck = turned(
        [(0.085, 0.75), (0.085, 0.80), (0.108, 0.80), (0.112, 0.812), (0.108, 0.826), (0.0, 0.826)], "brass", 14
    )
    left = arm_shape(-1, (-0.33, 0.50, 0.24), main)
    badge = plate(rounded(0.105, 0.07, 0.014, 3), 0.008, "paper", 0.002).turn("x", -4).at(0, 0.60, 0.206)
    parts = [foot, plinth, bell, ring, neck, left, badge]
    if kind == "guide":  # a satchel with a strap
        strap = tube(
            [(-0.20, 0.69, 0.05), (-0.08, 0.63, 0.19), (0.10, 0.50, 0.225), (0.24, 0.36, 0.14), (0.30, 0.30, 0.02)],
            0.013,
            "leather",
            6,
        )
        parts += [strap, box(0.075, 0.17, 0.2, "leather", 0.02, 2).turn("z", 12).at(0.32, 0.26, 0.0)]
    if kind == "cashier":  # an apron
        parts.append(plate(rounded(0.24, 0.26, 0.05, 4), 0.012, "petrol", 0.003).turn("x", -14).at(0, 0.44, 0.214))
    return join(parts)


def arm_shape(side: int, hand, main) -> Part:
    x, y, z = SHOULDER
    joint = ball(0.052, "brass", 10, 6).at(side * x * 0.93, y, z)
    hx, hy, hz = hand
    elbow = (side * (x + 0.085), (y + hy) / 2 - 0.055, (z + hz) / 2 - 0.03)
    path = [
        (side * x, y, z),
        (side * (x + 0.05), y - 0.05, z + 0.0),
        elbow,
        ((elbow[0] + hx) / 2, (elbow[1] + hy) / 2 - 0.012, (elbow[2] + hz) / 2 + 0.01),
        (hx, hy, hz),
    ]
    return join([joint, tube(path, 0.026, "steel", 6), ball(0.05, main, 10, 6).at(hx, hy, hz)])


def arm(kind: str) -> Part:
    """Relative to the shoulder."""
    main = "petrol" if kind in ("engineer", "guide") else "shell"
    hand = (0.33, 0.60, 0.30)
    a = arm_shape(1, hand, main)
    x, y, z = hand
    tool = {
        "reader": lens, "analyst": flags, "adjudicator": stamp, "keeper": card, "engineer": spanner, "cashier": coin, "guide": pennant,
    }[kind]()  # fmt: skip
    return join([a, tool.at(x, y, z)]).at(-SHOULDER[0], -SHOULDER[1], -SHOULDER[2])


def lens() -> Part:
    grip = rod(0.017, 0.17, "oakdark", 10, "y", bevel=0.004).at(0, 0.03, 0)
    ferrule = rod(0.013, 0.05, "brass", 10, "y").at(0, 0.135, 0)
    rim = tube(
        [(0.105 * math.cos(a), 0.262 + 0.105 * math.sin(a), 0) for a in [2 * math.pi * i / 20 for i in range(20)]],
        0.014,
        "brass",
        6,
        closed=True,
    )
    glass = (
        turned([(0.0, -0.012), (0.06, -0.010), (0.1, 0.0), (0.06, 0.010), (0.0, 0.012)], "lens", 20)
        .turn("x", 90)
        .at(0, 0.262, 0)
    )
    return join([grip, ferrule, rim, glass]).turn("x", 18)


def flags() -> Part:
    out = []
    for side, (a, b) in ((-1, ("cream", "petrol")), (1, ("petrol", "cream"))):
        pole = rod(0.009, 0.5, "oakdark", 8, "y").at(0, 0.21, 0)
        cloth = join(
            [
                plate([(0.0, 0.0), (0.2, 0.0), (0.0, 0.17)], 0.008, a),
                plate([(0.2, 0.0), (0.2, 0.17), (0.0, 0.17)], 0.008, b),
            ]
        ).at(0.009, 0.285, 0)
        f = join([pole, cloth, ball(0.015, "brass", 8, 6).at(0, 0.465, 0)])
        out.append((f if side > 0 else f.turn("y", 180)).turn("z", -side * 24))
    return join(out).turn("x", 8)


def stamp() -> Part:
    knob = turned(
        [
            (0.0, 0.17),
            (0.03, 0.166),
            (0.045, 0.145),
            (0.045, 0.125),
            (0.026, 0.10),
            (0.019, 0.06),
            (0.024, 0.02),
            (0.05, 0.0),
            (0.05, -0.012),
            (0, -0.012),
        ],
        "oakdark",
        20,
    )
    base = box(0.17, 0.035, 0.11, "brass", 0.006).at(0, -0.03, 0)
    rubber = box(0.16, 0.016, 0.1, "ink", 0.003).at(0, -0.055, 0)
    return join([knob, base, rubber]).at(0, -0.05, 0.05)


def card() -> Part:
    one = join([plate(rounded(0.17, 0.115, 0.01, 3), 0.004, "paper"), box(0.13, 0.007, 0.002, "petrol", 0).at(0, 0.03, 0.003),
                *(box(0.13 - 0.03 * (i % 2), 0.004, 0.002, "same", 0).at(-0.015 * (i % 2), 0.008 - 0.018 * i, 0.003) for i in range(3))])  # fmt: skip
    return join([one.turn("z", 8).at(0.03, 0.085, -0.006), one.turn("z", -6).at(-0.01, 0.09, 0.006)]).turn("x", -14)


def spanner() -> Part:
    ring = tube(
        [
            (0.036 * math.cos(a), 0.2 + 0.036 * math.sin(a), 0)
            for a in [math.radians(-60 + 300 * i / 14) for i in range(15)]
        ],
        0.014,
        "steel",
        7,
    )
    return join([box(0.028, 0.2, 0.014, "steel", 0.004).at(0, 0.07, 0), ring]).turn("z", -14)


def coin() -> Part:
    face = turned(
        [
            (0.0, -0.011),
            (0.062, -0.011),
            (0.068, -0.006),
            (0.068, 0.006),
            (0.062, 0.011),
            (0.052, 0.011),
            (0.05, 0.007),
            (0.0, 0.007),
        ],
        "brass",
        28,
    )
    return face.turn("x", 78).at(0, 0.10, 0.01)


def pennant() -> Part:
    pole = rod(0.01, 0.62, "oakdark", 8, "y").at(0, 0.24, 0)
    cloth = plate([(0.0, 0.0), (0.27, 0.09), (0.0, 0.18)], 0.008, "ink").at(0.01, 0.35, 0)
    return join([pole, cloth, ball(0.018, "brass", 8, 6).at(0, 0.555, 0)]).turn("z", -10)


def head(kind: str) -> Part:
    """Relative to the neck: a knob with a dark face and two eyes that shine."""
    r = 0.262
    main = "petrol" if kind in ("engineer", "guide") else "shell"
    skull = turned(
        [(0.0, -0.0), (0.10, 0.004), (0.165, 0.026), (0.222, 0.075), (0.254, 0.14), (r, 0.205), (0.252, 0.275), (0.218, 0.345), (0.158, 0.40),
         (0.085, 0.428), (0.0, 0.436)], main, 28)  # fmt: skip
    parts = [skull, face(r), *ears(r)]
    if kind == "analyst":
        parts.append(turned([(0.04, 0.43), (0.05, 0.437), (0.03, 0.46), (0.014, 0.50), (0.0, 0.505)], "brass", 14))
    if kind == "keeper":  # reading glasses pushed up
        parts += [
            tube(
                [
                    (x + 0.055 * math.cos(a), 0.352 + 0.043 * math.sin(a), 0.205)
                    for a in [2 * math.pi * i / 16 for i in range(16)]
                ],
                0.007,
                "brass",
                6,
                closed=True,
            )
            .turn("x", -14)
            .at(0, 0.02, 0.04)
            for x in (-0.075, 0.075)
        ]
    if kind == "adjudicator":  # a judge's band
        parts.append(turned([(0.256, 0.275), (0.262, 0.282), (0.236, 0.328), (0.228, 0.326)], "petrol", 36))
    if kind == "engineer":  # headset
        band = tube(
            [
                (0.268 * math.cos(a), 0.215 + 0.262 * math.sin(a), -0.02)
                for a in [math.radians(8 + 164 * i / 16) for i in range(17)]
            ],
            0.017,
            "ink",
            8,
        )
        parts += [
            band,
            tube([(-0.27, 0.17, 0.02), (-0.255, 0.10, 0.12), (-0.17, 0.055, 0.215)], 0.008, "steel", 6),
            ball(0.02, "ink", 8, 6).at(-0.165, 0.055, 0.22),
        ]
    if kind == "cashier":  # eyeshade
        parts.append(turned([(0.244, 0.30), (0.252, 0.304), (0.246, 0.334), (0.236, 0.332)], "brass", 36))
        shade = (
            plate([*arc(0, 0, 0.36, 20, 160, 16), *arc(0, 0, 0.235, 160, 20, 16)], 0.01, "petrolpale")
            .turn("x", 78)
            .at(0, 0.315, 0.035)
        )
        parts.append(shade)
    if kind == "guide":  # a conductor's cap
        cap = turned(
            [(0.222, 0.335), (0.236, 0.34), (0.236, 0.392), (0.262, 0.412), (0.264, 0.44), (0.24, 0.458), (0.0, 0.468)],
            "petroldeep",
            36,
        )
        band = turned([(0.237, 0.344), (0.241, 0.348), (0.241, 0.372), (0.237, 0.376)], "ink", 36)
        peak = (
            plate([*arc(0, 0, 0.325, 28, 152, 14), *arc(0, 0, 0.215, 152, 28, 14)], 0.014, "petroldeep", 0.004)
            .turn("x", 68)
            .at(0, 0.362, 0.012)
        )
        parts += [cap, band, peak, ball(0.024, "brass", 10, 7).at(0, 0.405, 0.246)]
    return join(parts)


def face(r) -> Part:
    """A dark window that follows the round head, with a brass rim."""
    wide, high, steps = 0.98, 0.215, 14

    def on(a, y, out):
        # radius of the skull at this height
        t = max(-1.0, min(1.0, (y - 0.205) / 0.232))
        rr = r * math.sqrt(max(0.0, 1 - t * t * 0.86)) + out
        return (rr * math.sin(a), y, rr * math.cos(a))

    v, n, t = [], [], []
    rows = 6
    for j in range(rows + 1):
        q = 2 * j / rows - 1
        half = wide / 2 * (1 - abs(q) ** 3.2 * 0.42)
        for i in range(steps + 1):
            a = half * (2 * i / steps - 1)
            p = on(a, 0.212 + q * high / 2, 0.0085)
            v.append(p)
            n.append((math.sin(a), q * 0.35, math.cos(a)))
    for j in range(rows):
        for i in range(steps):
            k = j * (steps + 1) + i
            t += [(k, k + 1, k + steps + 2), (k, k + steps + 2, k + steps + 1)]
    from shapes import MATERIALS

    glass = Part(v, n, t, [MATERIALS.index("face")] * len(v))
    outline = [i for i in range(steps + 1)] + [(j + 1) * (steps + 1) - 1 for j in range(1, rows + 1)]
    outline += [rows * (steps + 1) + i for i in range(steps - 1, -1, -1)] + [
        j * (steps + 1) for j in range(rows - 1, 0, -1)
    ]
    rim = tube([v[k] for k in outline], 0.0085, "brass", 5, closed=True)
    eyes = []
    for a in (-0.215, 0.215):
        x, y, z = on(a, 0.218, 0.0125)
        e = plate(rounded(0.05, 0.088, 0.0249, 4), 0.006, "eye").turn("y", math.degrees(a)).at(x, y, z)
        eyes.append(e)
    return join([glass, rim, *eyes])


def ears(r):
    cap = turned([(0.0, 0.03), (0.03, 0.028), (0.048, 0.016), (0.052, 0.0), (0.052, -0.02)], "brass", 12)
    return [cap.turn("z", -90 * s).at(s * (r - 0.004), 0.20, -0.02) for s in (1, -1)]


def pieces() -> dict[str, Part]:
    out = {}
    for k in KINDS:
        out[f"{k}/body"], out[f"{k}/head"], out[f"{k}/arm"] = body(k), head(k), arm(k)
    return out
