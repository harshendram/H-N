"""A few helpers for drawing SVG. One unit is one point on paper, so a font size here is the printed size."""

import base64
import re
from html import escape
from pathlib import Path

LOGOS = Path(__file__).resolve().parents[2] / "assets" / "logos"
INK, SOFT, PETROL, PETROL2, TEAL, GOLD = "#0f2f38", "#48626b", "#0e5564", "#14697a", "#12858a", "#c78a12"
HAIR, MIST, CREAM, PAPER, WHITE = "#d5dedd", "#e7eeee", "#f5ecd9", "#fdfaf3", "#ffffff"
BLUE, ORANGE, SAME, PERSON = "#1f74e0", "#ee6a24", "#8ea4ab", "#b9c8cc"  # results only
GONE, ADDED, BAD = "#fbdcd3", "#cfeedd", "#b2331f"
TINTS = {  # one-colour logos of Simple Icons, in the colour of their brand
    "docker": "#1d63ed", "fastapi": "#009688", "github": "#181717", "github-actions": "#2088FF", "mcp": "#0f2f38",
    "openai": "#0f2f38", "postgresql": "#4169E1", "python": "#3776AB", "react": "#149eca", "threejs": "#0f2f38",
    "typescript": "#3178C6", "uv": "#DE5FE9", "vite": "#9135FF",
}  # fmt: skip
FACES = {
    "investigator": "M10.5 4.5a6 6 0 1 0 0 12 6 6 0 0 0 0-12ZM15 15l5 5", "challenger": "M6 21V4M6 4.5c4-2 7 2 12 0v9c-5 2-8-2-12 0",
    "examiner": "M9 8.8a3.2 3.2 0 1 1 4.6 3c-1.1.6-1.6 1.2-1.6 2.5M12 18.3v.2", "correspondent": "M3.5 6h17v12h-17zM4 6.5l8 6.5 8-6.5",
    "proofreader": "M4.5 12.5l5 5L20 7", "code": "M12 3l7.5 2.8V12c0 4.6-3.2 7.6-7.5 9-4.3-1.4-7.5-4.4-7.5-9V5.800L12 3Z",
    "engine": "M12 4v16M7 20h10M4 8h16M4 8l-2 5.5h5L5 8M19 8l-2 5.5h5L20 8",
    "person": "M12 12.5a4.6 4.6 0 1 0 0-9.2 4.600 4.600 0 0 0 0 9.200ZM4 20.500c0-3.800 3.600-5.600 8-5.600s8 1.800 8 5.600",
    "bank": "M3 9.500 12 3l9 6.500H3Zm2.500 3v6m4.300-6v6m4.400-6v6m4.300-6v6M3 21.500h18",
    "agent": "M12 2.500v3M5.500 8.500a3 3 0 0 1 3-3h7a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3h-7a3 3 0 0 1-3-3zM9.500 10.500v2.500M14.500 10.500v2.500M9 21.500h6",
    "data": "M12 3c4.600 0 7.500 1.300 7.500 3s-2.900 3-7.500 3-7.500-1.300-7.500-3S7.400 3 12 3ZM4.500 6v12c0 1.700 2.900 3 7.500 3s7.500-1.300 7.500-3V6M4.500 12c0 1.700 2.900 3 7.500 3s7.500-1.300 7.500-3",
}  # fmt: skip


WIDE = {**dict.fromkeys("0123456789", 0.576), **dict(zip(" !\"#$%&'()*+,-./:;=?@_ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", (
    0.2, 0.292, 0.444, 0.583, 0.541, 0.966, 0.729, 0.246, 0.357, 0.357, 0.407, 0.636, 0.3, 0.333, 0.3, 0.298, 0.336, 0.336, 0.636, 0.613, 0.998, 0.507,
    0.709, 0.706, 0.721, 0.728, 0.672, 0.609, 0.794, 0.732, 0.282, 0.585, 0.695, 0.57, 0.844, 0.732, 0.782, 0.67, 0.782, 0.717, 0.667, 0.619, 0.724, 0.671, 0.954, 0.686, 0.677, 0.634,
    0.556, 0.592, 0.547, 0.592, 0.561, 0.307, 0.591, 0.584, 0.252, 0.25, 0.543, 0.252, 0.861, 0.584, 0.598, 0.592, 0.592, 0.362, 0.541, 0.314, 0.583, 0.529, 0.758, 0.546, 0.529, 0.509), strict=True))}  # fmt: skip


def wide(s: str, size: float) -> float:
    """The printed width of a text in Archivo, a little more at normal weight."""
    return sum(WIDE.get(c, 0.58) for c in s) * size


def n(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def svg(w: float, h: float, *parts: str, label: str, cls: str = "") -> str:
    return (
        f'<svg class="{cls}" xmlns="http://www.w3.org/2000/svg" viewBox="-0.600 -0.600 {n(w + 1.2)} {n(h + 1.2)}" width="{n(w)}pt" height="{n(h)}pt" '
        f'role="img" aria-label="{escape(label, quote=True)}" font-family="Archivo Variable, Archivo, sans-serif">{"".join(parts)}</svg>'
    )


def rect(x, y, w, h, fill=WHITE, r=5.0, stroke="none", sw=0.7, dash="", extra="") -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{n(x)}" y="{n(y)}" width="{n(max(w, 0))}" height="{n(h)}" rx="{n(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d} {extra}/>'


def text(x, y, s, size=7.6, fill=INK, weight=400, anchor="start", extra="") -> str:
    return f'<text x="{n(x)}" y="{n(y)}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'


def lines(x, y, ss, size=6.8, step=8.4, **kw) -> str:
    return "".join(text(x, y + i * step, s, size, **kw) for i, s in enumerate(ss))


def dot(x, y, r=3.0, fill=PETROL, stroke="none", sw=0.8) -> str:
    return f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def path(d, stroke=PETROL, sw=1.0, fill="none", dash="", extra="") -> str:
    k = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"{k} {extra}/>'


def hair(x1, y1, x2, y2, stroke=HAIR, sw=0.6, dash="") -> str:
    return path(f"M{n(x1)} {n(y1)}L{n(x2)} {n(y2)}", stroke, sw, dash=dash)


def way(points, stroke=PETROL2, sw=1.05, r=7.0, dash="", head=True, both=False) -> str:
    """A line with round corners and an arrow head at its end."""
    out = []
    for i, (x, y) in enumerate(points):
        if i == 0:
            out.append(f"M{n(x)} {n(y)}")
        elif i == len(points) - 1:
            out.append(f"L{n(x)} {n(y)}")
        else:

            def to(p, x=x, y=y):
                d = ((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5
                k = min(r, d / 2) / d
                return f"{n(x + (p[0] - x) * k)} {n(y + (p[1] - y) * k)}"

            out.append(f"L{to(points[i - 1])}Q{n(x)} {n(y)} {to(points[i + 1])}")
    s = path("".join(out), stroke, sw, dash=dash)
    if head:
        s += _head(points[-2], points[-1], stroke, sw)
    if both:
        s += _head(points[1], points[0], stroke, sw)
    return s


def _head(a, b, stroke, sw) -> str:
    d = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    ux, uy, k = (b[0] - a[0]) / d, (b[1] - a[1]) / d, 3.6
    p = [
        (b[0] - ux * k - uy * k * 0.62, b[1] - uy * k + ux * k * 0.62),
        b,
        (b[0] - ux * k + uy * k * 0.62, b[1] - uy * k - ux * k * 0.62),
    ]
    return path("M" + "L".join(f"{n(x)} {n(y)}" for x, y in p), stroke, sw)


def badge(x, y, k) -> str:
    return dot(x, y, 5.4, GOLD) + text(x, y + 2.55, k, 7.2, WHITE, 700, "middle")


def face(x, y, who, size=16.0, fill=PETROL, line=WHITE) -> str:
    """One of the round signs that stand for an agent on the website."""
    k = size * 0.56 / 24
    return (
        dot(x, y, size / 2, fill)
        + f'<path d="{FACES[who]}" transform="translate({n(x - 12 * k)} {n(y - 12 * k)}) scale({k:.4f})" fill="none" stroke="{line}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def logo_uri(name: str) -> str:
    data = (LOGOS / f"{name}.svg").read_text(encoding="utf-8")
    if name in TINTS:
        data = data.replace("<svg ", f'<svg fill="{TINTS[name]}" ', 1)
    data = re.sub(r"^<\?xml[^>]*\?>\s*", "", data)
    return "data:image/svg+xml;base64," + base64.b64encode(data.encode()).decode()


def logo(name, x, y, w, h=None) -> str:
    return f'<image href="{logo_uri(name)}" x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h or w)}"/>'


def segments(x, y, h, parts, scale, r=2.2, gap=1.4, size=7.2) -> str:
    """A stacked bar. parts: (value, colour, text colour or None for no label)."""
    out, at = [], x
    for value, colour, ink in parts:
        if not value:
            continue
        w = value * scale
        hollow = colour == "none"
        out.append(rect(at + (0.4 if hollow else 0), y + (0.4 if hollow else 0), max(w - gap, 0.9) - (0.8 if hollow else 0), h - (0.8 if hollow else 0),
                        WHITE if hollow else colour, r, INK if hollow else "none", 0.8))  # fmt: skip
        if ink and w - gap > len(f"{value:,}") * size * 0.58 + 3:
            out.append(text(at + (w - gap) / 2, y + h / 2 + size * 0.35, f"{value:,}", size, ink, 640, "middle"))
        at += w
    return "".join(out)


def legend(x, y, items, size=7.0, gap=12.0) -> str:
    out = []
    for colour, name in items:
        hollow = colour == "none"
        out.append(
            rect(x, y - 5.6, 6.6, 6.6, WHITE if hollow else colour, 1.8, INK if hollow else "none", 0.8)
            + text(x + 9.6, y, name, size, SOFT)
        )
        x += 9.6 + wide(name, size) + gap
    return "".join(out)
