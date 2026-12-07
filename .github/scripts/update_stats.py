#!/usr/bin/env python3
"""Render the overview card (assets/cards/overview-*.svg) from the GitHub API.

Counts commits, merged PRs, lines added, repos, and the top languages (weighted by
how many lines you added in each repo). The four numbers sit on the left, the languages
are ranked on the right. Needs a token in GH_TOKEN that can read your private repos,
otherwise only public activity is counted.
"""
import json
import os
import sys
import time
import urllib.request
from collections import Counter

from cards import MUTED, PAD, TABULAR, card, enter, entering, icon, palette, percent, rule, text, write

API = "https://api.github.com"
TOKEN = os.environ["GH_TOKEN"]
WIDTH, HEIGHT = 880, 196
SPLIT = 424  # x of the hairline between the numbers and the languages
LANGUAGE_ROW = 24

def request(path, body=None):
    req = urllib.request.Request(
        path if path.startswith("http") else API + path,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req) as res:
        raw = res.read()
        return res.status, json.loads(raw) if raw else None


def graphql(query, **variables):
    _, data = request("/graphql", {"query": query, "variables": variables})
    if data.get("errors"):
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]


def paginate(query, path, **variables):
    cursor = None
    while True:
        data = graphql(query, cursor=cursor, **variables)
        for key in path:
            data = data[key]
        yield from data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return
        cursor = data["pageInfo"]["endCursor"]


def collect_repos(login):
    """Repos you own, recently contributed to, or merged a PR into (forks skipped to avoid double counting).

    Returns the repo names and the subset you own.
    """
    repos, owned_names = {}, set()
    fields = "nameWithOwner isFork"
    owned = f"""query($cursor: String) {{ viewer {{ repositories(first: 100, after: $cursor, ownerAffiliations: OWNER) {{
        pageInfo {{ hasNextPage endCursor }} nodes {{ {fields} }} }} }} }}"""
    contributed = f"""query($cursor: String) {{ viewer {{ repositoriesContributedTo(first: 100, after: $cursor,
        includeUserRepositories: true, contributionTypes: [COMMIT, PULL_REQUEST]) {{
        pageInfo {{ hasNextPage endCursor }} nodes {{ {fields} }} }} }} }}"""
    merged = f"""query($cursor: String, $q: String!) {{ search(query: $q, type: ISSUE, first: 100, after: $cursor) {{
        pageInfo {{ hasNextPage endCursor }} nodes {{ ... on PullRequest {{ repository {{ {fields} }} }} }} }} }}"""

    for node in paginate(owned, ["viewer", "repositories"]):
        repos[node["nameWithOwner"]] = node["isFork"]
        owned_names.add(node["nameWithOwner"])
    for node in paginate(contributed, ["viewer", "repositoriesContributedTo"]):
        repos[node["nameWithOwner"]] = node["isFork"]
    for node in paginate(merged, ["search"], q=f"author:{login} is:pr is:merged"):
        repos[node["repository"]["nameWithOwner"]] = node["repository"]["isFork"]
    names = sorted(name for name, is_fork in repos.items() if not is_fork)
    return names, [name for name in names if name in owned_names]


def contributor_stats(repo, login):
    """Return (commits, lines added) by login on the repo's default branch."""
    # The stats endpoint answers 202 while GitHub computes it in the background.
    for _ in range(10):
        status, data = request(f"/repos/{repo}/stats/contributors")
        if status == 200:
            for contributor in data or []:
                if (contributor.get("author") or {}).get("login", "").lower() == login.lower():
                    return contributor["total"], sum(week["a"] for week in contributor["weeks"])
            return 0, 0
        if status == 204:
            return 0, 0
        time.sleep(3)
    print(f"warning: stats for {repo} still not ready, skipping", file=sys.stderr)
    return 0, 0


def compact(n):
    for size, suffix in ((1_000_000, "M"), (1_000, "k")):
        if n >= size:
            return f"{n / size:.1f}".rstrip("0").rstrip(".") + suffix
    return str(n)


def render(theme, metrics, langs):
    _, ink = palette(theme)
    out = []

    # Left: the four numbers in a two-by-two grid, each large with its label underneath.
    column = (SPLIT - PAD) / 2
    for i, (name, label, value) in enumerate(metrics):
        x, y = PAD + (i % 2) * column, 62 + (i // 2) * 80
        out += enter([
            text(x - 1, y, value, ink, 36, 800, extra=' letter-spacing="-1"' + TABULAR),
            icon(name, x, y + 14, ink, 14, MUTED),
            text(x + 21, y + 26, label, ink, 13, opacity=MUTED),
        ], i * 0.07)

    out.append(rule(SPLIT, PAD, SPLIT, HEIGHT - PAD, ink))

    # Right: one row per language, its bar scaled against the largest share and growing in from the left.
    name_x, bar_x, right = SPLIT + PAD, SPLIT + PAD + 104, WIDTH - PAD
    bar_width = right - 48 - bar_x
    top = (HEIGHT - len(langs) * LANGUAGE_ROW) / 2
    largest = max((share for _, share in langs), default=1)
    for i, (name, share) in enumerate(langs):
        y = top + i * LANGUAGE_ROW + LANGUAGE_ROW / 2
        other = name == "Other"
        wait = 0.15 + i * 0.06
        out += enter([
            text(name_x, y + 4.5, name, ink, 13, 400 if other else 600, MUTED if other else 1),
            text(right, y + 4.5, percent(share), ink, 13, opacity=MUTED, anchor="end", extra=TABULAR),
        ], wait, "fade")
        out.append(f'<rect{entering("grow", wait)} x="{bar_x}" y="{y - 4:g}" width="{max(share / largest * bar_width, 2):.1f}" '
                   f'height="8" rx="1" fill="{ink}" fill-opacity="{MUTED if other else 1:g}"/>')

    label = ", ".join(f"{value} {label.lower()}" for _, label, value in metrics)
    languages = ", ".join(f"{name} {percent(share)}" for name, share in langs)
    return card(WIDTH, HEIGHT, theme, out, f"Overview: {label}. Top languages: {languages}")


def main():
    login = graphql("{ viewer { login } }")["viewer"]["login"]
    repos, owned_repos = collect_repos(login)

    merged_prs = graphql(
        "query($q: String!) { search(query: $q, type: ISSUE, first: 1) { issueCount } }",
        q=f"author:{login} is:pr is:merged",
    )["search"]["issueCount"]

    total_commits = 0
    total_lines = 0
    languages = Counter()
    for repo in repos:
        commits, added = contributor_stats(repo, login)
        total_commits += commits
        if not added:
            continue
        total_lines += added
        _, bytes_by_language = request(f"/repos/{repo}/languages")
        repo_total = sum(bytes_by_language.values())
        for language, size in bytes_by_language.items():
            languages[language] += added * size / repo_total
        print(f"{repo}: {commits} commits, +{added}", file=sys.stderr)

    # Top five languages, with the rest grouped into "Other".
    language_total = sum(languages.values()) or 1
    langs = [(name, weight / language_total) for name, weight in languages.most_common(5)]
    rest = 1 - sum(share for _, share in langs)
    if rest >= 0.005:
        langs.append(("Other", rest))

    metrics = [
        ("commit", "Commits", compact(total_commits)),
        ("merge", "PRs merged", compact(merged_prs)),
        ("code", "Lines pushed", compact(total_lines)),
        # Only your own repos, to match the count on your GitHub profile.
        ("repo", "Repositories", str(len(owned_repos))),
    ]
    write("assets/cards/overview", lambda theme: render(theme, metrics, langs))
    print(f"{total_commits} commits, {merged_prs} merged PRs, {total_lines} lines, {len(owned_repos)} repos, "
          f"top: {languages.most_common(5)}", file=sys.stderr)


if __name__ == "__main__":
    main()
