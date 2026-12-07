#!/usr/bin/env python3
"""Render a card for every public repo you own and list them in README.md, biggest first.

Repos are sorted by their lines of code. The ones with at least SHOWN_MIN_LINES are listed openly,
the smaller ones sit in a collapsed section. Every card shows the repo's size, the last six months
of commits as a bar per week rising from the baseline, and its languages. Needs cloc installed to count lines.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime

from cards import (FONT, FULL, HALF, MARGIN, MUTED, PAD, RULE, STYLE, card, ellipsize, enter, entering, icon, legend,
                   num, palette, picture, share_bar, text, text_width, wrap, write)

API = "https://api.github.com/graphql"
TOKEN = os.environ["GH_TOKEN"]
README = os.environ.get("README", "README.md")
CARDS_DIR = "assets/projects"
HALF_WIDTH, FULL_WIDTH, HEIGHT = 440, 880, 268
WEEKS = 26  # weeks of commit activity, one bar each
BARS_TOP, BARS_BOTTOM, BAR_GAP = 142, 174, 3
SHOWN_MIN_LINES = 2_500  # repos smaller than this go in the collapsed section

# Left out of the line count: dependencies, build output and data or prose rather than code.
EXCLUDE_DIRS = "node_modules,vendor,dist,build,.next,target"
EXCLUDE_LANGS = "JSON,YAML,Markdown,SVG,XML,CSV,Text,TOML,INI,diff"

QUERY = """query($cursor: String) { viewer { login repositories(first: 100, after: $cursor, privacy: PUBLIC,
    ownerAffiliations: OWNER, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
    pageInfo { hasNextPage endCursor }
    nodes {
      name description url homepageUrl stargazerCount forkCount pushedAt isArchived
      defaultBranchRef { target { ... on Commit { history { totalCount } } } }
      languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { totalSize edges { size node { name } } }
    } } } }"""


def graphql(query, **variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    with urllib.request.urlopen(req) as res:
        data = json.load(res)
    if data.get("errors"):
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]


def fetch_repos():
    repos, cursor = [], None
    while True:
        viewer = graphql(QUERY, cursor=cursor)["viewer"]
        page = viewer["repositories"]
        # Skip the profile repo itself.
        repos += [r for r in page["nodes"] if r["name"].lower() != viewer["login"].lower()]
        if not page["pageInfo"]["hasNextPage"]:
            return repos
        cursor = page["pageInfo"]["endCursor"]


def commit_activity(repo):
    """Commits per week over the last WEEKS weeks, or None when GitHub hasn't computed them yet."""
    owner_name = repo["url"].split("github.com/", 1)[1]
    req = urllib.request.Request(f"https://api.github.com/repos/{owner_name}/stats/commit_activity",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json"})
    # The stats endpoint answers 202 while GitHub computes them in the background.
    for _ in range(10):
        try:
            with urllib.request.urlopen(req) as res:
                if res.status == 200:
                    return [week["total"] for week in json.load(res)][-WEEKS:]
                if res.status == 204:
                    return [0] * WEEKS
        except urllib.error.HTTPError as error:
            print(f"warning: commit activity for {repo['name']}: {error}", file=sys.stderr)
            return None
        time.sleep(3)
    print(f"warning: commit activity for {repo['name']} still not ready, skipping", file=sys.stderr)
    return None


def count_lines(clone_url):
    """Lines of code in the repo's default branch, counted with cloc on a shallow clone."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", clone_url, folder], check=True)
        result = subprocess.run(
            ["cloc", "--vcs=git", "--quiet", "--json", f"--exclude-dir={EXCLUDE_DIRS}", f"--exclude-lang={EXCLUDE_LANGS}", "."],
            cwd=folder, capture_output=True, text=True, check=True,
        )
    return json.loads(result.stdout).get("SUM", {}).get("code", 0) if result.stdout.strip() else 0


def plural(count, noun):
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def activity_bars(weeks, width, ink):
    """Commits per week as one bar each, the busiest week the tallest. Weeks without commits leave a faint stub."""
    span = (width - 2 * PAD + BAR_GAP) / len(weeks)
    peak = max(weeks) or 1
    out = []
    for i, count in enumerate(weeks):
        height = max(count / peak * (BARS_BOTTOM - BARS_TOP), 2)
        out.append(f'<rect{entering("rise", 0.15 + i * 0.015)} x="{num(PAD + i * span)}" y="{num(BARS_BOTTOM - height)}" width="{num(span - BAR_GAP)}" '
                   f'height="{num(height)}" rx="1" fill="{ink}" fill-opacity="{1 if count else RULE:g}"/>')
    return out


def languages(repo):
    """Top three languages plus an 'Other' bucket, as (name, share)."""
    total = repo["languages"]["totalSize"]
    if not total:
        return []
    parts = [(e["node"]["name"], e["size"] / total) for e in repo["languages"]["edges"]]
    top, rest = parts[:3], sum(share for _, share in parts[3:])
    return top + ([("Other", rest)] if rest >= 0.005 else [])


def render(repo, theme, weeks, wide):
    _, ink = palette(theme)
    width = FULL_WIDTH if wide else HALF_WIDTH
    right = width - PAD
    lines = repo["lines"]

    # Name, with a note on the right when the repo is archived.
    note = "Archived" if repo["isArchived"] else ""
    name = ellipsize(repo["name"], 18, width - 2 * PAD - (text_width(note, 12) + 12 if note else 0))
    head = [text(PAD, 46, name, ink, 18, 700)]
    if note:
        head.append(text(right, 46, note, ink, 12, opacity=MUTED, anchor="end"))

    # Description, at most two lines (one is plenty on a wide card).
    description = repo["description"] or "No description"
    for i, line in enumerate(wrap(description, 13, width - 2 * PAD, 1 if wide else 2)):
        head.append(text(PAD, 72 + i * 19, line, ink, 13, opacity=MUTED))
    out = enter(head)

    # Size on the left, recent activity on the right, then a bar per week when GitHub has them.
    if lines:
        size = [text(PAD, 128, f"{lines:,}", ink, 16, 700, tail=" lines", tail_size=12)]
    else:
        size = [text(PAD, 128, "No code yet", ink, 12, opacity=MUTED)]
    if weeks:
        recent = sum(weeks)
        caption = f"{plural(recent, 'commit')} in 6 months" if recent else "No commits in 6 months"
        size.append(text(right, 128, caption, ink, 12, opacity=MUTED, anchor="end"))
        out += activity_bars(weeks, width, ink)
    out += enter(size, 0.08)

    langs = languages(repo)
    out += share_bar(langs, PAD, 192, width - 2 * PAD, ink, wait=0.3)
    foot = legend(langs, PAD, 220, ink, right)

    # Footer: stars and forks only when there are any, commits, last update, homepage.
    commits = ((repo["defaultBranchRef"] or {}).get("target") or {}).get("history", {}).get("totalCount", 0)
    updated = datetime.fromisoformat(repo["pushedAt"].replace("Z", "+00:00")).strftime("%b %Y")
    items = []
    if repo["stargazerCount"]:
        items.append(("star", str(repo["stargazerCount"])))
    if repo["forkCount"]:
        items.append(("fork", str(repo["forkCount"])))
    items.append(("commit", plural(commits, "commit")))
    items.append(("history", updated))
    x = PAD
    for name, label in items:
        foot.append(icon(name, x, 235, ink, 14, MUTED))
        foot.append(text(x + 19, 246, label, ink, 12, opacity=MUTED))
        x += 19 + text_width(label, 12) + 14
    if repo["homepageUrl"]:
        domain = re.sub(r"^https?://(www\.)?", "", repo["homepageUrl"]).rstrip("/")
        foot.append(text(right, 246, domain, ink, 12, anchor="end"))
        # text_width errs wide, by about a tenth in most fonts: assume half of that so the icon never touches the text.
        foot.append(icon("link", right - text_width(domain, 12) / 1.05 - 20, 235, ink))
    out += enter(foot, 0.35)

    label = repo["name"] + (f", {lines:,} lines of code" if lines else "")
    return card(width, HEIGHT, theme, out, label)


def heading(theme, count):
    """Full-width title above the cards, lined up with their edges: the section name and how many repos follow."""
    _, ink = palette(theme)
    width, height = FULL_WIDTH + 2 * MARGIN, 52
    detail = f"{count} public repositor{'y' if count == 1 else 'ies'}, biggest first"
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="Projects"><title>Projects</title>',
        STYLE,
        f'<g font-family="{FONT}">',
        *enter(text(MARGIN, 36, "Projects", ink, 26, 800, extra=' letter-spacing="-0.5"')),
        *enter(text(width - MARGIN, 36, detail, ink, 13, opacity=MUTED, anchor="end"), 0.1),
        "</g></svg>",
    ]) + "\n"


def rows(repos):
    """README lines for these repos: two half-width cards per line, the first one full-width when their number is odd."""
    cells = []
    for i, repo in enumerate(repos):
        wide = i == 0 and len(repos) % 2 == 1
        path = f"{CARDS_DIR}/{repo['name']}"
        weeks = commit_activity(repo)
        write(path, lambda theme: render(repo, theme, weeks, wide))
        alt = repo["name"] + (f": {repo['description']}" if repo["description"] else "")
        cells.append((wide, picture(path, alt, FULL if wide else HALF, repo["url"])))
    lead = [cell for wide, cell in cells if wide]
    halves = [cell for wide, cell in cells if not wide]
    # No whitespace between the two cards of a line, so they fill the row exactly.
    return ["  " + cell for cell in lead] + ["  " + "".join(halves[i:i + 2]) for i in range(0, len(halves), 2)]


def main():
    if not shutil.which("cloc"):
        sys.exit("cloc is needed to count lines of code: install it with `apt install cloc` or `brew install cloc`")
    repos = fetch_repos()
    for repo in repos:
        repo["lines"] = count_lines(repo["url"] + ".git") if repo["languages"]["totalSize"] else 0
        print(f"{repo['name']}: {repo['lines']:,} lines", file=sys.stderr)
    repos.sort(key=lambda repo: -repo["lines"])
    shown = [repo for repo in repos if repo["lines"] >= SHOWN_MIN_LINES]
    hidden = [repo for repo in repos if repo["lines"] < SHOWN_MIN_LINES]

    # Start from an empty folder so cards of deleted or now-private repos disappear.
    shutil.rmtree(CARDS_DIR, ignore_errors=True)
    write(f"{CARDS_DIR}/heading", lambda theme: heading(theme, len(repos)))
    block = ["<!-- PROJECTS:START -->", f'<h3 align="center">{picture(f"{CARDS_DIR}/heading", "Projects", FULL)}</h3>', ""]
    if shown:
        block += ['<p align="center">', *rows(shown), "</p>"]
    if hidden:
        summary = plural(len(hidden), "smaller project" if shown else "project")
        block += ["<details>", f"<summary>{summary}</summary>", "", '<p align="center">', *rows(hidden), "</p>", "</details>"]
    block.append("<!-- PROJECTS:END -->")

    with open(README) as f:
        readme = f.read()
    updated = re.sub(r"<!-- PROJECTS:START -->.*?<!-- PROJECTS:END -->", lambda _: "\n".join(block), readme, flags=re.S)
    with open(README, "w") as f:
        f.write(updated)
    print(f"shown: {', '.join(r['name'] for r in shown)} / collapsed: {', '.join(r['name'] for r in hidden)}", file=sys.stderr)


if __name__ == "__main__":
    main()
