#!/usr/bin/env python3
"""Render the header card (assets/cards/header-*.svg): avatar, name, tagline and a few facts.

The one card drawn inverted, as a solid block of ink, with the avatar in greyscale filling its
left edge.
"""
import base64
import json
import os
import urllib.request
from datetime import datetime

from cards import MUTED, PAD, RADIUS, card, ellipsize, esc, icon, palette, text, text_width, write

TOKEN = os.environ["GH_TOKEN"]
HOMEPAGE = "https://admingod.ch"
# One line each, under the name.
TAGLINES = [
    "Building Aeralyth, a self-hostable cloud.",
    "Tuning AetherZ, a C++ chess engine.",
]
WIDTH, HEIGHT = 880, 220


def fetch(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req) as res:
        return res.read(), res.headers.get_content_type()


def render(theme, user, avatar, working_on):
    _, ink = palette(theme, invert=True)
    name = user["name"] or user["login"]
    x = HEIGHT + 40
    out = [
        # The avatar is a square as tall as the card, flush with its left edge and without its colours.
        f'<clipPath id="card"><rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}"/></clipPath>',
        '<filter id="grey" color-interpolation-filters="sRGB"><feColorMatrix type="saturate" values="0"/></filter>',
        f'<g clip-path="url(#card)"><image href="{avatar}" width="{HEIGHT}" height="{HEIGHT}" '
        'preserveAspectRatio="xMidYMid slice" filter="url(#grey)"/></g>',
        f'<text x="{x - 3}" y="88" font-size="64" font-weight="800" letter-spacing="-2" fill="{ink}">{esc(name)}</text>',
    ]
    for i, line in enumerate(TAGLINES):
        out.append(text(x, 122 + i * 22, ellipsize(line, 16, WIDTH - x - PAD), ink, 16, opacity=MUTED))

    # Facts along the bottom: homepage, the project being worked on, and how long you've been here.
    since = datetime.fromisoformat(user["created_at"].replace("Z", "+00:00")).strftime("%b %Y")
    domain = HOMEPAGE.split("://", 1)[1]
    facts = [("link", domain, 1)]
    if working_on:
        facts.append((None, f"Working on {working_on}", 1))
    facts.append(("history", f"On GitHub since {since}", MUTED))
    for icon_name, label, opacity in facts:
        if icon_name:
            out.append(icon(icon_name, x, 174, ink, 14, opacity))
        else:
            out.append(f'<circle cx="{x + 7}" cy="181" r="4" fill="{ink}"/>')
        out.append(text(x + 22, 186, label, ink, 14, 600 if opacity == 1 else 400, opacity))
        x += 22 + text_width(label, 14) + 22

    return card(WIDTH, HEIGHT, theme, out, f"{name} · {domain}", invert=True)


def latest_project(login):
    """Name of your most recently pushed public repo, skipping this profile repo, forks and archives."""
    raw, _ = fetch(f"https://api.github.com/users/{login}/repos?type=owner&sort=pushed&per_page=10")
    for repo in json.loads(raw):
        if repo["name"].lower() != login.lower() and not repo["fork"] and not repo["archived"]:
            return repo["name"]
    return None


def main():
    raw, _ = fetch("https://api.github.com/user")
    user = json.loads(raw)
    # Twice the size it's drawn at, to stay sharp on high-density screens.
    image, mime = fetch(user["avatar_url"] + f"&s={2 * HEIGHT}")
    # Embedded, because SVGs shown through <img> can't load external images.
    avatar = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    working_on = latest_project(user["login"])
    write("assets/cards/header", lambda theme: render(theme, user, avatar, working_on))


if __name__ == "__main__":
    main()
