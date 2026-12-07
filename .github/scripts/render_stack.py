#!/usr/bin/env python3
"""Render the stack card (assets/cards/stack-*.svg). Edit STACK to change what it shows.

One column per group, divided by hairlines, with every logo drawn in the card's ink. The columns
come in one after the other.
"""
from cards import MUTED, PAD, card, enter, icon, palette, rule, text, write

# (name, icon in icons/) per group.
STACK = {
    "Devices": [
        ("Arch Linux", "archlinux"),
        ("macOS", "apple"),
    ],
    "Languages": [
        ("TypeScript", "typescript"),
        ("Rust", "rust"),
        ("Python", "python"),
    ],
    "Frameworks": [
        ("Next.js", "nextdotjs"),
        ("React", "react"),
        ("Actix Web", "actix"),
    ],
}
WIDTH = 880
LABEL_Y, FIRST_Y, ROW = 44, 80, 34  # baselines of the group name and the first item; space per item


def render(theme):
    _, ink = palette(theme)
    column = (WIDTH - 2 * PAD) / len(STACK)
    height = FIRST_Y + (max(map(len, STACK.values())) - 1) * ROW + PAD + 4
    out = []
    for i, (group, items) in enumerate(STACK.items()):
        # Every column after the first starts at a hairline and is inset from it.
        x = PAD + i * column + (PAD if i else 0)
        if i:
            out.append(rule(PAD + i * column, PAD, PAD + i * column, height - PAD, ink))
        column_items = [text(x, LABEL_Y, group, ink, 13, opacity=MUTED)]
        for j, (name, logo) in enumerate(items):
            y = FIRST_Y + j * ROW
            column_items.append(icon(logo, x, y - 15, ink, 18))
            column_items.append(text(x + 30, y, name, ink, 15, 600))
        out += enter(column_items, i * 0.08)

    label = "; ".join(f"{group}: {', '.join(name for name, _ in items)}" for group, items in STACK.items())
    return card(WIDTH, height, theme, out, f"Stack. {label}")


if __name__ == "__main__":
    write("assets/cards/stack", render)
