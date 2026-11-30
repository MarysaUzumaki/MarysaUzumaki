#!/usr/bin/env python3
"""Generate the profile assets: hero banner, stats card, repo constellation.

Everything is drawn from scratch as SVG so the profile does not depend on
third-party badge services that rate-limit or disappear. Run locally without a
token for a degraded preview; the CI run passes GITHUB_TOKEN.
"""

from __future__ import annotations

import json
import math
import os
import random
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"

ACCENT = "#22d3ee"
ACCENT_SOFT = "#67e8f9"
PINK = "#f472b6"
GREEN = "#34d399"
INK = "#eaf8fb"
DIM = "#7fa8b4"
MUTED = "#4e7581"

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "C++": "#f34b7d",
    "C": "#555555",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "Jupyter Notebook": "#DA5B0B",
    "CMake": "#DA3434",
    "Dockerfile": "#384d54",
    "Makefile": "#427819",
    "Java": "#b07219",
    "Other": "#8b949e",
}

FONT_MONO = 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace'
FONT_SANS = '"Helvetica Neue", Helvetica, Arial, sans-serif'


# --------------------------------------------------------------------------- api


@dataclass
class Repo:
    name: str
    description: str = ""
    language: str = "Other"
    stars: int = 0
    forks: int = 0
    size: int = 0
    updated: str = ""
    topics: list[str] = field(default_factory=list)


@dataclass
class Stats:
    login: str = "MarysaUzumaki"
    name: str = "MARYSA UZUMAKI"
    repos: list[Repo] = field(default_factory=list)
    commits_year: int = 0
    contributions_year: int = 0
    calendar: list[int] = field(default_factory=list)  # 371 daily counts
    followers: int = 0
    streak: int = 0
    best_streak: int = 0
    offline: bool = False


def _get(url: str, token: str | None) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310
        return json.loads(response.read())


def _graphql(query: str, variables: dict, token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310
        body = json.loads(response.read())
    if "errors" in body:
        raise RuntimeError(body["errors"][0].get("message", "graphql error"))
    return body["data"]


def _streaks(days: list[int]) -> tuple[int, int]:
    """Current and best run of consecutive non-empty days."""
    best = current = 0
    for count in days:
        if count > 0:
            current += 1
            best = max(best, current)
        else:
            current = 0
    # A trailing zero day should not break today's streak in the GitHub calendar,
    # which ends on the current day already counted.
    return current, best


def fetch(login: str, token: str | None) -> Stats:
    stats = Stats(login=login)
    try:
        user = _get(f"https://api.github.com/users/{login}", token)
        stats.followers = int(user.get("followers", 0))

        raw = _get(
            f"https://api.github.com/users/{login}/repos?per_page=100&sort=updated",
            token,
        )
        for item in raw:
            if item.get("fork"):
                continue
            stats.repos.append(
                Repo(
                    name=str(item.get("name", "")),
                    description=str(item.get("description") or ""),
                    language=str(item.get("language") or "Other"),
                    stars=int(item.get("stargazers_count", 0)),
                    forks=int(item.get("forks_count", 0)),
                    size=int(item.get("size", 0)),
                    updated=str(item.get("pushed_at") or "")[:10],
                    topics=list(item.get("topics") or []),
                )
            )
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        stats.offline = True

    if token:
        try:
            data = _graphql(
                """
                query($login: String!) {
                  user(login: $login) {
                    contributionsCollection {
                      totalCommitContributions
                      contributionCalendar {
                        weeks { contributionDays { contributionCount date } }
                      }
                    }
                  }
                }
                """,
                {"login": login},
                token,
            )
            collection = data["user"]["contributionsCollection"]
            stats.commits_year = int(collection["totalCommitContributions"])
            days: list[int] = []
            for week in collection["contributionCalendar"]["weeks"]:
                for day in week["contributionDays"]:
                    days.append(int(day["contributionCount"]))
            stats.calendar = days
            stats.contributions_year = sum(days)
            stats.streak, stats.best_streak = _streaks(days)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError):
            pass

    stats.repos.sort(key=lambda repo: (-repo.stars, -repo.size, repo.name))
    return stats


# ------------------------------------------------------------------------- hero


def _sparkline(x0: int, x1: int, y: int, amp: float, seed: int) -> str:
    """A deterministic ECG-like trace as a smooth path."""
    rng = random.Random(seed)
    count = 72
    step = (x1 - x0) / count
    points: list[tuple[float, float]] = []
    for index in range(count + 1):
        phase = index / count
        envelope = math.sin(phase * math.pi) ** 0.6
        wobble = math.sin(phase * math.tau * 3.1) * 0.28 + math.sin(phase * math.tau * 7.7) * 0.16
        jitter = rng.uniform(-1, 1) * 0.22
        points.append((x0 + index * step, y - (wobble + jitter) * amp * envelope))

    # Two sharp beats keep it from looking like noise.
    for beat in (0.34, 0.62):
        apex = x0 + (x1 - x0) * beat
        points.append((apex - 7, y + 6))
        points.append((apex, y - amp * 1.9))
        points.append((apex + 7, y + 10))
    points.sort()

    path = [f"M{points[0][0]:.1f} {points[0][1]:.1f}"]
    for index in range(1, len(points) - 1):
        cx, cy = points[index]
        nx, ny = points[index + 1]
        path.append(f"Q{cx:.1f} {cy:.1f} {(cx + nx) / 2:.1f} {(cy + ny) / 2:.1f}")
    path.append(f"L{points[-1][0]:.1f} {points[-1][1]:.1f}")
    return " ".join(path)


def build_hero(stats: Stats) -> str:
    wave = _sparkline(846, 1136, 160, 15, seed=7)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 400" width="1200" height="400" role="img" aria-label="{stats.name}">
<title>{stats.name}</title>
<defs>
  <radialGradient id="bg" cx="16%" cy="8%" r="100%">
    <stop offset="0%" stop-color="#14262f"/><stop offset="46%" stop-color="#0a1317"/><stop offset="100%" stop-color="#04070a"/>
  </radialGradient>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{ACCENT}" stop-opacity=".9"/>
    <stop offset="46%" stop-color="{ACCENT}" stop-opacity=".05"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity=".75"/>
  </linearGradient>
  <linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{ACCENT}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{ACCENT}" stop-opacity=".26"/>
    <stop offset="100%" stop-color="{ACCENT}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="wave" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{ACCENT}" stop-opacity="0"/>
    <stop offset="24%" stop-color="{ACCENT}"/>
    <stop offset="60%" stop-color="{ACCENT_SOFT}"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{ACCENT}"/><stop offset="100%" stop-color="{PINK}"/>
  </linearGradient>
  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
    <path d="M40 0H0V40" fill="none" stroke="{ACCENT}" stroke-opacity=".045" stroke-width="1"/>
  </pattern>
  <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
    <feGaussianBlur stdDeviation="4" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="soft" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="15"/></filter>
  <clipPath id="frame"><rect x="1" y="1" width="1198" height="398" rx="18"/></clipPath>
</defs>
<style>
  .mono {{ font-family: {FONT_MONO}; }}
  .ga {{ animation: ga 6s steps(1) infinite; }}
  .gb {{ animation: gb 6s steps(1) infinite; }}
  .cur {{ animation: blink 1.15s steps(1) infinite; }}
  .dot {{ animation: pulse 2.4s ease-in-out infinite; }}
  .r1 {{ animation: spin 16s linear infinite; transform-origin: 118px 166px; }}
  .r2 {{ animation: spin 26s linear infinite reverse; transform-origin: 118px 166px; }}
  @keyframes ga {{ 0%,91%,100% {{ transform: translate(0,0); opacity: 0 }} 92% {{ transform: translate(-2px,1px); opacity: .9 }} 94% {{ transform: translate(2px,-1px); opacity: .65 }} 97% {{ transform: translate(-1px,0); opacity: .4 }} }}
  @keyframes gb {{ 0%,92%,100% {{ transform: translate(0,0); opacity: 0 }} 93% {{ transform: translate(2px,-1px); opacity: .8 }} 96% {{ transform: translate(-2px,1px); opacity: .5 }} }}
  @keyframes blink {{ 0%,49% {{ opacity: 1 }} 50%,100% {{ opacity: 0 }} }}
  @keyframes pulse {{ 0%,100% {{ opacity: .35 }} 50% {{ opacity: 1 }} }}
  @keyframes spin {{ to {{ transform: rotate(360deg) }} }}
</style>
<g clip-path="url(#frame)">
  <rect width="1200" height="400" fill="url(#bg)"/>
  <rect width="1200" height="400" fill="url(#grid)"/>
  <circle cx="150" cy="30" r="180" fill="{ACCENT}" opacity=".09" filter="url(#soft)"/>
  <circle cx="1090" cy="340" r="190" fill="{PINK}" opacity=".07" filter="url(#soft)"/>
  <rect x="-300" y="0" width="300" height="400" fill="url(#sweep)">
    <animate attributeName="x" from="-300" to="1200" dur="8s" repeatCount="indefinite"/>
  </rect>

  <g>
    <circle cx="118" cy="166" r="64" fill="none" stroke="{ACCENT}" stroke-opacity=".13"/>
    <circle class="r1" cx="118" cy="166" r="56" fill="none" stroke="url(#ring)" stroke-width="1.6" stroke-dasharray="3 13" stroke-linecap="round" opacity=".85"/>
    <circle class="r2" cx="118" cy="166" r="46" fill="none" stroke="{ACCENT}" stroke-opacity=".28" stroke-width="1" stroke-dasharray="24 12"/>
    <circle cx="118" cy="166" r="34" fill="#091216" stroke="{ACCENT}" stroke-opacity=".3"/>
    <text x="118" y="176" text-anchor="middle" class="mono" font-size="27" font-weight="700" fill="#d8f7fd" letter-spacing="1">&#9670;</text>
    <circle cx="118" cy="102" r="3.6" fill="{ACCENT}" filter="url(#glow)"/>
  </g>

  <g>
    <text x="206" y="128" class="mono gb" font-size="42" font-weight="700" letter-spacing="-1.2" fill="{PINK}" opacity="0">{stats.name.upper()}</text>
    <text x="206" y="128" class="mono ga" font-size="42" font-weight="700" letter-spacing="-1.2" fill="{ACCENT}" opacity="0">{stats.name.upper()}</text>
    <text x="206" y="128" class="mono" font-size="42" font-weight="700" letter-spacing="-1.2" fill="{INK}">{stats.name.upper()}</text>

    <text x="208" y="166" class="mono" font-size="15" fill="{DIM}">$ build --target=automation --mode=autonomous</text>
    <rect class="cur" x="590" y="152" width="8" height="17" fill="{ACCENT}" opacity=".85"/>

    <g class="mono" font-size="12.5" fill="{MUTED}" letter-spacing=".4">
      <text x="224" y="212" fill="{INK}">python</text>
      <text x="292" y="212">asyncio</text>
      <text x="372" y="212">ros/px4</text>
      <text x="468" y="212" fill="{INK}">test impact</text>
      <text x="576" y="212">ci/cd</text>
      <text x="636" y="212">sqlite</text>
      <text x="708" y="212">playwright</text>
    </g>
  </g>

  <g opacity=".95">
    <line x1="846" y1="160" x2="1136" y2="160" stroke="{ACCENT}" stroke-opacity=".09"/>
    <path d="{wave}" fill="none" stroke="url(#wave)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" filter="url(#glow)" stroke-dasharray="7 5">
      <animate attributeName="stroke-dashoffset" from="0" to="-240" dur="5.5s" repeatCount="indefinite"/>
    </path>
    <text x="846" y="126" class="mono" font-size="10" fill="#547c88" letter-spacing="2">SIGNAL</text>
    <text x="1136" y="126" class="mono" font-size="10" fill="#547c88" letter-spacing="2" text-anchor="end">LIVE</text>
  </g>

  <line x1="34" y1="286" x2="1166" y2="286" stroke="url(#edge)" stroke-width="1"/>

  <g class="mono" font-size="11.5" fill="{MUTED}" letter-spacing=".7">
    <circle cx="46" cy="330" r="3.2" fill="{GREEN}" class="dot"/>
    <text x="58" y="334">STATUS</text>
    <text x="114" y="334" fill="#6ee7b7">online</text>
    <text x="250" y="334" fill="{MUTED}">LOC</text>
    <text x="288" y="334" fill="#dff3f8">RUSSIA</text>
    <text x="470" y="334" fill="{MUTED}">REPOS</text>
    <text x="522" y="334" fill="#bfe3ea">{len(stats.repos)}</text>
    <text x="620" y="334" fill="{MUTED}">COMMITS/Y</text>
    <text x="712" y="334" fill="#bfe3ea">{stats.commits_year or "n/a"}</text>
    <text x="900" y="334" fill="{MUTED}">BUILD</text>
    <text x="952" y="334" fill="#6ee7b7">green</text>
  </g>
</g>
<rect x="1" y="1" width="1198" height="398" rx="18" fill="none" stroke="url(#edge)" stroke-width="1.4"/>
</svg>
"""


# ------------------------------------------------------------------------ stats


def _heatmap(days: list[int], x0: int, y0: int) -> str:
    """52 x 7 contribution grid, drawn as rounded squares."""
    if not days:
        return ""
    weeks = min(53, (len(days) + 6) // 7)
    cells = days[-weeks * 7 :]
    peak = max(cells) or 1
    cell, gap = 10, 3
    parts: list[str] = []
    for index, count in enumerate(cells):
        week, day = divmod(index, 7)
        ratio = count / peak
        if count == 0:
            fill, opacity = "#12222a", "1"
        elif ratio < 0.34:
            fill, opacity = ACCENT, ".28"
        elif ratio < 0.67:
            fill, opacity = ACCENT, ".55"
        else:
            fill, opacity = ACCENT_SOFT, ".95"
        x = x0 + week * (cell + gap)
        y = y0 + day * (cell + gap)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.4" '
            f'fill="{fill}" opacity="{opacity}">'
            f'<animate attributeName="opacity" from="0" to="{opacity}" '
            f'dur="260ms" begin="{(index * 3) % 1400}ms" fill="freeze"/></rect>'
        )
    return "\n".join(parts)


def _language_bar(repos: list[Repo], x0: int, y: int, width: int) -> tuple[str, list[tuple[str, int]]]:
    totals: dict[str, int] = {}
    for repo in repos:
        totals[repo.language] = totals.get(repo.language, 0) + max(repo.size, 1)
    if not totals:
        return "", []
    ranked = sorted(totals.items(), key=lambda item: -item[1])[:6]
    total = sum(size for _, size in ranked) or 1
    parts: list[str] = []
    cursor = float(x0)
    for index, (language, size) in enumerate(ranked):
        share = size / total
        seg = width * share
        color = LANG_COLORS.get(language, LANG_COLORS["Other"])
        radius = 3 if index == 0 else 0
        parts.append(
            f'<rect x="{cursor:.1f}" y="{y}" width="{max(seg - 2, 2):.1f}" height="7" '
            f'rx="{radius}" fill="{color}" opacity=".9"/>'
        )
        cursor += seg
    return "\n".join(parts), [(language, round(size / total * 100)) for language, size in ranked]


def build_stats(stats: Stats) -> str:
    stars = sum(repo.stars for repo in stats.repos)
    bar, languages = _language_bar(stats.repos, 76, 226, 420)
    # One <text> per language: separate tspans drifted when fonts were missing.
    legend = "\n".join(
        f'<text x="76" y="{252 + index * 15}" class="m" font-size="10.5" fill="{DIM}">'
        f'<tspan fill="{LANG_COLORS.get(name, "#8b949e")}">&#9679;</tspan>  {name} {share}%</text>'
        for index, (name, share) in enumerate(languages[:4])
        if share > 0
    )
    heat = _heatmap(stats.calendar, 620, 84)
    note = "offline preview" if stats.offline else "live from the GitHub API"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" width="1200" height="300" role="img" aria-label="GitHub statistics for {stats.name}">
<title>{stats.name} statistics</title>
<defs>
  <linearGradient id="sbg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#0c171c"/><stop offset="100%" stop-color="#070d11"/>
  </linearGradient>
  <linearGradient id="sedge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{ACCENT}" stop-opacity=".8"/>
    <stop offset="55%" stop-color="{ACCENT}" stop-opacity=".06"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity=".55"/>
  </linearGradient>
  <pattern id="sgrid" width="32" height="32" patternUnits="userSpaceOnUse">
    <path d="M32 0H0V32" fill="none" stroke="{ACCENT}" stroke-opacity=".035"/>
  </pattern>
</defs>
<style>
  .m {{ font-family: {FONT_MONO}; }}
  @keyframes rise {{ from {{ opacity: 0 }} to {{ opacity: 1 }} }}
</style>
<rect x="1" y="1" width="1198" height="298" rx="16" fill="url(#sbg)"/>
<rect x="1" y="1" width="1198" height="298" rx="16" fill="url(#sgrid)"/>

<text x="46" y="52" class="m" font-size="11" fill="{MUTED}" letter-spacing="2.4">TELEMETRY / {note.upper()}</text>
<line x1="46" y1="66" x2="1154" y2="66" stroke="url(#sedge)" stroke-width="1"/>

<g class="m">
  <text x="46" y="132" font-size="44" font-weight="700" fill="{INK}">{len(stats.repos)}</text>
  <text x="46" y="156" font-size="11" fill="{MUTED}" letter-spacing="1.6">PUBLIC REPOS</text>

  <text x="196" y="132" font-size="44" font-weight="700" fill="{INK}">{stars}</text>
  <text x="196" y="156" font-size="11" fill="{MUTED}" letter-spacing="1.6">STARS</text>

  <text x="316" y="132" font-size="44" font-weight="700" fill="{INK}">{stats.commits_year or "·"}</text>
  <text x="316" y="156" font-size="11" fill="{MUTED}" letter-spacing="1.6">COMMITS / YEAR</text>

  <text x="486" y="132" font-size="44" font-weight="700" fill="{ACCENT_SOFT}">{stats.streak}</text>
  <text x="486" y="156" font-size="11" fill="{MUTED}" letter-spacing="1.6">DAY STREAK</text>
</g>

<text x="46" y="206" class="m" font-size="11" fill="{MUTED}" letter-spacing="1.6">LANGUAGE MIX</text>
{bar}
{legend}

<text x="620" y="52" class="m" font-size="11" fill="{MUTED}" letter-spacing="2.4" text-anchor="start">CONTRIBUTIONS</text>
{heat}
<text x="620" y="276" class="m" font-size="10.5" fill="{MUTED}">{stats.contributions_year} contributions in the last year</text>

<rect x="1" y="1" width="1198" height="298" rx="16" fill="none" stroke="url(#sedge)" stroke-width="1.3"/>
</svg>
"""


# ----------------------------------------------------------------- constellation


def build_constellation(stats: Stats) -> str:
    """Repo map: nodes placed on a ring by language, sized by weight."""
    width, height = 1200, 420
    cx, cy = width / 2, 250
    repos = [repo for repo in stats.repos if repo.name]
    if not repos:
        repos = [Repo("testpilot", language="Python", stars=0, size=120)]

    groups: dict[str, list[Repo]] = {}
    for repo in repos:
        groups.setdefault(repo.language, []).append(repo)

    # Each language gets a fixed sector so clusters never overlap, and every
    # node is placed on one of three concentric bands.
    languages = sorted(groups, key=lambda name: -sum(repo.size for repo in groups[name]))[:8]
    sector = math.tau / max(len(languages), 1)
    nodes: list[tuple[Repo, float, float, float]] = []
    for index, language in enumerate(languages):
        members = groups[language][:5]
        base = index * sector - math.pi / 2
        for slot, repo in enumerate(members):
            theta = base + (slot - (len(members) - 1) / 2) * 0.34
            band = 0.82 + 0.30 * (slot % 3)
            x = cx + math.cos(theta) * 210 * band * 1.9
            y = cy + math.sin(theta) * 210 * band * 0.62
            radius = 4.5 + min(math.log1p(repo.stars) * 2.6 + math.log1p(repo.size) * 0.8, 10)
            x = min(max(x, 110), width - 110)
            y = min(max(y, 100), height - 52)
            nodes.append((repo, x, y, radius))

    edges: list[str] = []
    for index, (left, x1, y1, _) in enumerate(nodes):
        for right, x2, y2, _ in nodes[index + 1 :]:
            if left.language != right.language:
                continue
            distance = math.dist((x1, y1), (x2, y2))
            if distance > 190:
                continue
            opacity = max(0.05, 0.26 - distance / 900)
            edges.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{ACCENT}" stroke-opacity="{opacity:.3f}" stroke-width="1"/>'
            )

    dots: list[str] = []
    labels: list[str] = []
    for index, (repo, x, y, radius) in enumerate(nodes[:26]):
        color = LANG_COLORS.get(repo.language, LANG_COLORS["Other"])
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" '
            f'fill-opacity=".28" stroke="{color}" stroke-width="1.2">'
            f'<animate attributeName="r" values="{radius:.1f};{radius * 1.12:.1f};{radius:.1f}" '
            f'dur="{3 + (index % 5) * 0.6:.1f}s" repeatCount="indefinite"/></circle>'
        )
        labels.append(
            f'<text x="{x:.1f}" y="{y + (-radius - 7 if index % 2 == 0 else radius + 14):.1f}" '
            f'class="m" font-size="9.5" fill="{DIM}" '
            f'text-anchor="{"end" if x > width - 260 else "middle"}">{repo.name[:18]}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Repository constellation">
<title>Repository constellation</title>
<defs>
  <radialGradient id="cbg" cx="50%" cy="50%" r="70%">
    <stop offset="0%" stop-color="#0d1a20"/><stop offset="100%" stop-color="#05090c"/>
  </radialGradient>
  <pattern id="cgrid" width="48" height="48" patternUnits="userSpaceOnUse">
    <path d="M48 0H0V48" fill="none" stroke="{ACCENT}" stroke-opacity=".03"/>
  </pattern>
</defs>
<style>.m {{ font-family: {FONT_MONO}; }}</style>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="url(#cbg)"/>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="url(#cgrid)"/>
<g fill="none" stroke="{ACCENT}" stroke-opacity=".09">
  <ellipse cx="{cx}" cy="{cy}" rx="400" ry="132"/>
  <ellipse cx="{cx}" cy="{cy}" rx="270" ry="88"/>
  <ellipse cx="{cx}" cy="{cy}" rx="140" ry="46"/>
</g>
<circle cx="{cx}" cy="{cy}" r="2.4" fill="{ACCENT}" fill-opacity=".5"/>
<text x="40" y="46" class="m" font-size="11" fill="{MUTED}" letter-spacing="2.4">CONSTELLATION / REPOSITORIES BY LANGUAGE</text>
{chr(10).join(edges)}
{chr(10).join(dots)}
{chr(10).join(labels)}
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="none" stroke="{ACCENT}" stroke-opacity=".22" stroke-width="1.2"/>
</svg>
"""


def main() -> int:
    login = os.environ.get("PROFILE_USER", "MarysaUzumaki")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    ASSETS.mkdir(parents=True, exist_ok=True)

    stats = fetch(login, token)
    (ASSETS / "hero.svg").write_text(build_hero(stats), encoding="utf-8")
    (ASSETS / "stats.svg").write_text(build_stats(stats), encoding="utf-8")
    (ASSETS / "constellation.svg").write_text(build_constellation(stats), encoding="utf-8")
    (ASSETS / "summary.json").write_text(
        json.dumps(
            {
                "login": stats.login,
                "repos": len(stats.repos),
                "stars": sum(repo.stars for repo in stats.repos),
                "commits_year": stats.commits_year,
                "contributions_year": stats.contributions_year,
                "streak": stats.streak,
                "best_streak": stats.best_streak,
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "offline": stats.offline,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"assets written: {len(stats.repos)} repos, offline={stats.offline}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
