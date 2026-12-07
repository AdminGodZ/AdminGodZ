#!/usr/bin/env python3
"""Render the contribution calendar card (assets/cards/calendar-*.svg) from the GitHub API.

Last year's contributions as a heatmap, each day a square of ink that gets more solid the more
you contributed, with the current and longest streak. The weeks fade in from left to right.
"""
import json
import os
import sys
import urllib.request
from datetime import date

from cards import MUTED, PAD, card, enter, num, palette, text, write

TOKEN = os.environ["GH_TOKEN"]
WIDTH, HEIGHT = 880, 228
GAP = 3
GRID_TOP = 84

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
# Opacity of a day's square, from no contributions to the most.
LEVEL_SHADES = (0.09, 0.3, 0.52, 0.76, 1)
QUERY = """{ viewer { contributionsCollection { contributionCalendar { totalContributions
    weeks { contributionDays { date weekday contributionCount contributionLevel } } } } } }"""


def fetch_calendar():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY}).encode(),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    with urllib.request.urlopen(req) as res:
        data = json.load(res)
    if data.get("errors"):
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["viewer"]["contributionsCollection"]["contributionCalendar"]


def streaks(days):
    """(current, longest) runs of days with contributions. Today without any doesn't break the run yet."""
    longest = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        longest = max(longest, run)
    counts = [day["contributionCount"] for day in days]
    if counts and not counts[-1]:
        counts.pop()
    current = 0
    for count in reversed(counts):
        if not count:
            break
        current += 1
    return current, longest


def square(x, y, size, ink, level):
    return (f'<rect x="{num(x)}" y="{num(y)}" width="{num(size)}" height="{num(size)}" rx="2" fill="{ink}" '
            f'fill-opacity="{LEVEL_SHADES[level]:g}"/>')


def render(theme, calendar):
    _, ink = palette(theme)
    weeks = calendar["weeks"]
    days = [day for week in weeks for day in week["contributionDays"]]
    total = calendar["totalContributions"]
    current, longest = streaks(days)
    step = (WIDTH - 2 * PAD + GAP) / len(weeks)
    size = step - GAP
    right = WIDTH - PAD

    streak = f"{current}-day streak" if current else "No current streak"
    out = enter([
        text(PAD, 44, f"{total:,} contributions", ink, 18, 700, tail=" in the last year", tail_size=14),
        text(right, 44, streak, ink, 14, 600, anchor="end", tail=f", best {longest}"),
    ])

    # Month names above the column holding the 1st, unless too close to the edge or the previous name.
    last = -3
    for c, week in enumerate(weeks):
        first = next((day["date"] for day in week["contributionDays"] if day["date"].endswith("-01")), None)
        if first and c - last >= 3 and c < len(weeks) - 2:
            out.append(text(PAD + c * step, GRID_TOP - 10, date.fromisoformat(first).strftime("%b"), ink, 11, opacity=MUTED))
            last = c

    for c, week in enumerate(weeks):
        out += enter([square(PAD + c * step, GRID_TOP + day["weekday"] * step, size, ink, LEVELS.index(day["contributionLevel"]))
                      for day in week["contributionDays"]], c * 0.012, "fade")

    # Key, bottom right: the squares from fewest to most contributions.
    key_y = GRID_TOP + 7 * step + 6
    out.append(text(right, key_y + 10, "More", ink, 11, opacity=MUTED, anchor="end"))
    x = right - 32 - len(LEVELS) * 15
    for level in range(len(LEVELS)):
        out.append(square(x + level * 15, key_y, 11, ink, level))
    out.append(text(x - 6, key_y + 10, "Less", ink, 11, opacity=MUTED, anchor="end"))

    label = f"{total:,} contributions in the last year, current streak {current} days, longest {longest}"
    return card(WIDTH, HEIGHT, theme, out, label)


def main():
    calendar = fetch_calendar()
    write("assets/cards/calendar", lambda theme: render(theme, calendar))
    print(f"{calendar['totalContributions']} contributions over {len(calendar['weeks'])} weeks", file=sys.stderr)


if __name__ == "__main__":
    main()
