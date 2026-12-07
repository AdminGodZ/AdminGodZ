"""Drawing helpers shared by the README cards: the palette, icons, text layout and the card frame.

Every card is drawn in one ink on one paper: white on black in dark mode, black on white in light.
Hierarchy comes from size, weight and the ink's opacity, never from a second colour. The only
motion is a short entrance when a card loads. Each card is written twice, as <name>-dark.svg and <name>-light.svg, and shown through a
<picture> element so GitHub picks the one matching the visitor's theme.
"""
import functools
import html
import os
import re

ICON_DIR = os.path.join(os.path.dirname(__file__), "icons")
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
PAD = 24
# Transparent space around every card, so two half-width cards line up with a full-width one.
MARGIN = 6
RADIUS = 8
HALF, FULL = "49.9%", "99.8%"

# (paper, ink) per theme. These two are the only colours any card uses.
THEMES = {"dark": ("#000000", "#ffffff"), "light": ("#ffffff", "#000000")}
# Opacities of the ink: secondary text, hairlines, and the steps of a share bar from largest to smallest.
MUTED, RULE = 0.62, 0.2
SHADES = (1, 0.55, 0.3, 0.16)
# Keeps digits the same width, so numbers don't change length as they tick up.
TABULAR = ' style="font-variant-numeric:tabular-nums"'

# The entrance every card plays once when it loads, then never moves again. Skipped for visitors
# who ask for reduced motion. Never put one of these classes on an element that has its own
# transform attribute (an icon): the animation would replace it. Wrap it with enter() instead.
#   in    fade in while rising a few pixels    grow  grow from the left edge
#   fade  fade in                              rise  grow up from the bottom edge
STYLE = (
    "<style>"
    ".in{animation:in .7s cubic-bezier(.2,.7,.2,1) backwards}"
    "@keyframes in{from{opacity:0;transform:translateY(5px)}}"
    ".fade{animation:fade .6s ease-out backwards}"
    "@keyframes fade{from{opacity:0}}"
    ".grow{transform-box:fill-box;transform-origin:left;animation:grow .9s cubic-bezier(.2,.8,.2,1) backwards}"
    "@keyframes grow{from{transform:scaleX(0)}}"
    ".rise{transform-box:fill-box;transform-origin:bottom;animation:rise .7s cubic-bezier(.2,.8,.2,1) backwards}"
    "@keyframes rise{from{transform:scaleY(0)}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    "</style>"
)

esc = html.escape


def entering(kind, wait=0.0):
    """Attributes that make an element play the kind entrance (see STYLE), wait seconds after the card loads."""
    return f' class="{kind}"' + (f' style="animation-delay:{wait:.2f}s"' if wait else "")


def enter(elements, wait=0.0, kind="in"):
    """elements (one or a list) in a group that plays an entrance together."""
    if isinstance(elements, str):
        elements = [elements]
    return [f"<g{entering(kind, wait)}>", *elements, "</g>"]


def palette(theme, invert=False):
    """(paper, ink) for the theme, swapped for a card that stands out as a solid block of ink."""
    paper, ink = THEMES[theme]
    return (ink, paper) if invert else (paper, ink)


def num(value):
    """A coordinate with at most one decimal and no trailing zeros."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


@functools.cache
def _icon(name):
    with open(os.path.join(ICON_DIR, f"{name}.svg")) as f:
        svg = f.read()
    view_box = float(re.search(r'viewBox="0 0 ([\d.]+)', svg).group(1))
    return view_box, re.search(r' d="([^"]+)"', svg).group(1)


def icon(name, x, y, ink, size=14, opacity=1):
    """Octicons (MIT) and Simple Icons (CC0) from the icons/ folder, scaled to size px."""
    view_box, path = _icon(name)
    return (f'<path transform="translate({num(x)} {num(y)}) scale({size / view_box:g})" fill="{ink}" '
            f'fill-opacity="{opacity:g}" d="{path}"/>')


def text_width(text, size):
    """Rough rendered width of text in a sans-serif font, erring on the wide side."""
    width = 0.0
    for ch in text:
        if ch in "iljtf.,:;'|!() ":
            width += 0.3
        elif ch in "mwMW":
            width += 0.85
        elif ch.isupper() or ch.isdigit():
            width += 0.64
        else:
            width += 0.54
    return width * size * 1.1


def wrap(text, size, max_width, max_lines):
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if text_width(candidate, size) <= max_width:
            line = candidate
            continue
        lines.append(line)
        line = word
        if len(lines) == max_lines:
            break
    else:
        lines.append(line)
        return [l for l in lines if l]
    # Out of room: trim the last line and mark it as cut off.
    last = lines[-1]
    while last and text_width(last + "…", size) > max_width:
        last = last[:-1]
    lines[-1] = last.rstrip(" ,.;:") + "…"
    return lines


def ellipsize(text, size, max_width):
    """text, cut short with an ellipsis if it would be wider than max_width."""
    if text_width(text, size) <= max_width:
        return text
    while text and text_width(text + "…", size) > max_width:
        text = text[:-1]
    return text.rstrip(" -_") + "…"


def text(x, y, content, ink, size=13, weight=400, opacity=1, anchor="start", tail="", tail_size=None, extra=""):
    """A line of text. tail follows it in regular weight and muted, for a unit or a caption."""
    attrs = [f'x="{num(x)}"', f'y="{num(y)}"', f'font-size="{size}"', f'fill="{ink}"']
    if weight != 400:
        attrs.append(f'font-weight="{weight}"')
    if opacity != 1:
        attrs.append(f'fill-opacity="{opacity:g}"')
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if tail:
        # A space between the two belongs to the first part: renderers may drop one that opens a tspan.
        if tail.startswith(" "):
            content, tail = content + " ", tail[1:]
        tail = f'<tspan font-size="{tail_size or size}" font-weight="400" fill-opacity="{MUTED:g}">{esc(tail)}</tspan>'
    return f'<text {" ".join(attrs)}{extra}>{esc(content)}{tail}</text>'


def rule(x1, y1, x2, y2, ink):
    """A hairline between two points."""
    return f'<line x1="{num(x1)}" y1="{num(y1)}" x2="{num(x2)}" y2="{num(y2)}" stroke="{ink}" stroke-opacity="{RULE:g}"/>'


def percent(share):
    return f"{share:.0%}" if share >= 0.005 else "<1%"


def shade(i):
    return SHADES[min(i, len(SHADES) - 1)]


def share_bar(parts, x, y, width, ink, height=6, gap=2, wait=0.0):
    """(name, share) parts as one bar, each segment a step lighter than the one before it, growing in from the left.

    Without any parts, an empty outline keeps the bar's place.
    """
    if not parts:
        return [f'<rect x="{x + 0.5}" y="{y + 0.5}" width="{width - 1}" height="{height - 1}" rx="1" fill="none" '
                f'stroke="{ink}" stroke-opacity="{RULE:g}"/>']
    out, room = [], width - gap * (len(parts) - 1)
    for i, (_, share) in enumerate(parts):
        segment = max(share * room, 1)
        out.append(f'<rect x="{num(x)}" y="{y}" width="{num(segment)}" height="{height}" rx="1" fill="{ink}" '
                   f'fill-opacity="{shade(i):g}"/>')
        x += segment + gap
    return enter(out, wait, "grow")


def legend(parts, x, y, ink, right, size=12):
    """A swatch in the segment's shade, the name and its share for each part, left to right.

    Parts that would run past right are left out.
    """
    out = []
    for i, (name, share) in enumerate(parts):
        if x + 14 + text_width(f"{name} {percent(share)}", size) / 1.1 > right:
            break
        out.append(f'<rect x="{num(x)}" y="{y - 8}" width="8" height="8" rx="1" fill="{ink}" fill-opacity="{shade(i):g}"/>')
        out.append(text(x + 14, y, f"{name} ", ink, size, tail=percent(share)))
        x += 14 + text_width(f"{name} {percent(share)}", size) + 16
    return out


def card(width, height, theme, body, label, invert=False, css=""):
    """A card of the given inner size around body, as a complete SVG document.

    Normally paper with a hairline border; with invert, a solid block of ink drawn on in paper.
    css adds the card's own rules to the shared STYLE.
    """
    paper, ink = palette(theme, invert)
    outer_w, outer_h = width + 2 * MARGIN, height + 2 * MARGIN
    frame = (f'<rect width="{width}" height="{height}" rx="{RADIUS}" fill="{paper}"/>' if invert else
             f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="{RADIUS}" fill="{paper}" '
             f'stroke="{ink}" stroke-opacity="{RULE:g}"/>')
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{outer_w}" height="{outer_h}" '
        f'viewBox="0 0 {outer_w} {outer_h}" role="img" aria-label="{esc(label)}">',
        f"<title>{esc(label)}</title>",
        STYLE + (f"<style>{css}</style>" if css else ""),
        f'<g transform="translate({MARGIN} {MARGIN})">',
        frame,
        f'<g font-family="{FONT}">',
        *body,
        "</g>",
        "</g>",
        "</svg>",
    ]) + "\n"


def write(path, render):
    """Write render(theme) to <path>-dark.svg and <path>-light.svg."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for theme in THEMES:
        with open(f"{path}-{theme}.svg", "w") as f:
            f.write(render(theme))


def picture(path, alt, width, href=None):
    """README markup showing the dark or light card depending on the visitor's theme."""
    tag = (
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg" />'
        f'<img alt="{esc(alt)}" src="{path}-light.svg" width="{width}" /></picture>'
    )
    return f'<a href="{href}">{tag}</a>' if href else tag
