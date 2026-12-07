#!/usr/bin/env python3
"""Render the header card (assets/cards/header-*.svg): avatar, name, tagline and two facts.

The one card drawn inverted, as a solid block of ink, with the avatar in greyscale filling its
left edge. Behind the text sits a matrix of small cells, the one from Aeralyth's storage bar:
most are faint, some are lit, and about a third slowly twinkle. It stays quiet under the text
and comes up towards the right edge.
"""
import base64
import json
import os
import urllib.request
from datetime import datetime

from cards import MUTED, PAD, RADIUS, card, ellipsize, enter, esc, icon, num, palette, text, text_width, write

TOKEN = os.environ["GH_TOKEN"]
HOMEPAGE = "https://admingod.ch"
# One line each, under the name.
TAGLINES = [
    "Building Aeralyth, a self-hostable cloud.",
    "Tuning AetherZ, a C++ chess engine.",
]
WIDTH, HEIGHT = 880, 220

# The matrix: square cells on a grid, from the avatar to the right edge.
PITCH, CELL = 9, 6
MATRIX_STRENGTH = 0.5  # opacity of a fully lit cell at the right edge
# The matrix is this dim under the text, and at full strength from CLEAR_X on.
TEXT_DIM, TEXT_END_X, CLEAR_X = 0.16, 600, 850
DIM_STEPS = 6  # how many steps the dimming is rounded to, to keep the number of shapes down
TWINKLE_SECONDS = (4.1, 5.3, 6.7, 8.9)
TWINKLE_PHASES = 3
CSS = (
    # Lit cells breathe; faint ones flash up now and then.
    "@keyframes breathe{0%,100%{opacity:.4}50%{opacity:1}}"
    "@keyframes flash{0%,62%,100%{opacity:.32}81%{opacity:1}}"
)


def fetch(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req) as res:
        return res.read(), res.headers.get_content_type()


def imul(a, b):
    return (a * b) & 0xFFFFFFFF


def cell_noise(column, row, channel):
    """A fixed pseudo-random number in 0..1 for the cell, so the matrix is the same on every run."""
    value = imul(column + 1, 374761393) ^ imul(row + 1, 668265263) ^ imul(channel + 1, 2246822519)
    value = imul(value ^ (value >> 13), 1274126177)
    return (value ^ (value >> 16)) / 2**32


def matrix(ink):
    """The cells as a few paths: one per brightness for the still ones, one per rhythm for the twinkling ones."""
    columns, rows = (WIDTH - HEIGHT) // PITCH, HEIGHT // PITCH
    left = HEIGHT + (WIDTH - HEIGHT - columns * PITCH) / 2 + (PITCH - CELL) / 2
    top = (HEIGHT - rows * PITCH) / 2 + (PITCH - CELL) / 2
    shapes = {}  # (opacity, animation or None) -> squares
    for column in range(columns):
        x = left + column * PITCH
        # Quiet under the text, full strength towards the right edge.
        clear = min(1, max(0, (x - TEXT_END_X) / (CLEAR_X - TEXT_END_X)))
        clear = clear * clear * (3 - 2 * clear) * (DIM_STEPS - 1)
        for row in range(rows):
            lit_roll, twinkle_roll, rhythm, dither = (cell_noise(column, row, channel) for channel in range(4))
            # Each cell rounds to the step below or above at random, so the steps blend instead of forming bands.
            dim = TEXT_DIM + (1 - TEXT_DIM) * int(clear + dither) / (DIM_STEPS - 1)
            # Lit cells gather towards the bottom, like a container filling up.
            lit = lit_roll < 0.14 + 0.34 * (row + 1) / rows
            level = 0.95 if lit else 0.2 + 0.08 * int(rhythm * 3)
            animation = None
            if twinkle_roll < 0.36:
                seconds = TWINKLE_SECONDS[int(rhythm * len(TWINKLE_SECONDS))]
                phase = int(twinkle_roll / 0.36 * TWINKLE_PHASES) / TWINKLE_PHASES
                animation = f"{'breathe' if lit else 'flash'} {seconds}s ease-in-out -{seconds * phase:.1f}s infinite"
                level = 1 if lit else 0.88
            opacity = round(level * dim * MATRIX_STRENGTH, 3)
            shapes.setdefault((opacity, animation), []).append(f"M{num(x)} {num(top + row * PITCH)}h{CELL}v{CELL}h-{CELL}z")
    out = []
    for (opacity, animation), squares in sorted(shapes.items(), key=lambda item: (item[0][1] or "", item[0][0])):
        style = f' style="animation:{animation}"' if animation else ""
        out.append(f'<path fill="{ink}" fill-opacity="{opacity:g}"{style} d="{"".join(squares)}"/>')
    return out


def render(theme, user, avatar):
    _, ink = palette(theme, invert=True)
    name = user["name"] or user["login"]
    x = HEIGHT + 40
    out = [
        # The avatar is a square as tall as the card, flush with its left edge and without its colours.
        f'<clipPath id="card"><rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}"/></clipPath>',
        '<filter id="grey" color-interpolation-filters="sRGB"><feColorMatrix type="saturate" values="0"/></filter>',
        f'<g clip-path="url(#card)"><image href="{avatar}" width="{HEIGHT}" height="{HEIGHT}" '
        'preserveAspectRatio="xMidYMid slice" filter="url(#grey)"/>',
        *enter(matrix(ink), kind="fade"),
        "</g>",
    ]
    # The name, the tagline and the facts come in one after the other.
    out += enter(f'<text x="{x - 3}" y="88" font-size="64" font-weight="800" letter-spacing="-2" fill="{ink}">{esc(name)}</text>')
    out += enter([text(x, 122 + i * 22, ellipsize(line, 16, WIDTH - x - PAD), ink, 16, opacity=MUTED)
                  for i, line in enumerate(TAGLINES)], 0.1)

    # Facts along the bottom: homepage and how long you've been here.
    since = datetime.fromisoformat(user["created_at"].replace("Z", "+00:00")).strftime("%b %Y")
    domain = HOMEPAGE.split("://", 1)[1]
    facts = []
    for icon_name, label, opacity in (("link", domain, 1), ("history", f"On GitHub since {since}", MUTED)):
        facts.append(icon(icon_name, x, 174, ink, 14, opacity))
        facts.append(text(x + 22, 186, label, ink, 14, 600 if opacity == 1 else 400, opacity))
        x += 22 + text_width(label, 14) + 22
    out += enter(facts, 0.2)

    return card(WIDTH, HEIGHT, theme, out, f"{name} · {domain}", invert=True, css=CSS)


def main():
    raw, _ = fetch("https://api.github.com/user")
    user = json.loads(raw)
    # Twice the size it's drawn at, to stay sharp on high-density screens.
    image, mime = fetch(user["avatar_url"] + f"&s={2 * HEIGHT}")
    # Embedded, because SVGs shown through <img> can't load external images.
    avatar = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    write("assets/cards/header", lambda theme: render(theme, user, avatar))


if __name__ == "__main__":
    main()
