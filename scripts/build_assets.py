#!/usr/bin/env python3
"""Собирает ассеты профиля: обложку-HUD, телеметрию, карту репозиториев и стек.

Всё рисуется в SVG с нуля, без сторонних сервисов бейджей, чтобы профиль не
зависел от чужих лимитов и не ломался. Скрипт запускается локально и в CI;
токен нужен только для живой статистики, без него рисуется офлайн-версия.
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

CYAN = "#22d3ee"
ICE = "#a5f3fc"
PINK = "#f472b6"
LIME = "#a3e635"
AMBER = "#fbbf24"
GREEN = "#34d399"
INK = "#eaf8fb"
DIM = "#7fa8b4"
MUTED = "#4a7180"
VOID = "#05090c"

MONO = 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace'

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


@dataclass
class Stats:
    login: str = "MarysaUzumaki"
    name: str = "MARYSA UZUMAKI"
    repos: list[Repo] = field(default_factory=list)
    commits_year: int = 0
    contributions_year: int = 0
    calendar: list[int] = field(default_factory=list)
    followers: int = 0
    streak: int = 0
    best_streak: int = 0
    offline: bool = False


def _get(url: str, token: str | None) -> object:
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
    best = current = 0
    for count in days:
        current = current + 1 if count > 0 else 0
        best = max(best, current)
    return current, best


def fetch(login: str, token: str | None) -> Stats:
    stats = Stats(login=login)
    try:
        user = _get(f"https://api.github.com/users/{login}", token)
        assert isinstance(user, dict)
        stats.followers = int(user.get("followers", 0))

        raw = _get(f"https://api.github.com/users/{login}/repos?per_page=100&sort=updated", token)
        assert isinstance(raw, list)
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
                )
            )
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, AssertionError):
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
                        weeks { contributionDays { contributionCount } }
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
            days = [
                int(day["contributionCount"])
                for week in collection["contributionCalendar"]["weeks"]
                for day in week["contributionDays"]
            ]
            stats.calendar = days
            stats.contributions_year = sum(days)
            stats.streak, stats.best_streak = _streaks(days)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError):
            pass

    stats.repos.sort(key=lambda repo: (-repo.stars, -repo.size, repo.name))
    return stats


# ------------------------------------------------------------------------- hero


def _floor(width: int, height: int, horizon: int) -> str:
    """Перспективный пол: сходящиеся к точке схода линии и редкая разметка."""
    cx = width / 2
    parts = []
    for index in range(-16, 17):
        x_far = cx + index * 16
        x_near = cx + index * 150
        opacity = 0.02 + 0.05 * (1 - abs(index) / 18)
        parts.append(
            f'<line x1="{x_far:.0f}" y1="{horizon}" x2="{x_near:.0f}" y2="{height}" '
            f'stroke="{CYAN}" stroke-opacity="{opacity:.3f}" stroke-width="1"/>'
        )
    for step in range(1, 14):
        ratio = (step / 13) ** 2.4
        y = horizon + (height - horizon) * ratio
        opacity = 0.03 + 0.07 * ratio
        parts.append(
            f'<line x1="0" y1="{y:.1f}" x2="{width}" y2="{y:.1f}" '
            f'stroke="{CYAN}" stroke-opacity="{opacity:.3f}" stroke-width="1"/>'
        )
    return "\n".join(parts)


def _equalizer(x: int, y: int, count: int, gap: int, width: int, height: int) -> str:
    parts = []
    for index in range(count):
        rng = random.Random(index * 31 + 7)
        low = height * rng.uniform(0.18, 0.45)
        high = height * rng.uniform(0.62, 1.0)
        dur = 1.6 + rng.random() * 2.2
        begin = rng.random() * 1.5
        bx = x + index * gap
        color = CYAN if index % 7 else PINK
        parts.append(
            f'<rect x="{bx}" y="{y + height - low:.1f}" width="{width}" height="{low:.1f}" '
            f'rx="1.5" fill="{color}" fill-opacity=".55">'
            f'<animate attributeName="height" values="{low:.1f};{high:.1f};{low:.1f}" '
            f'dur="{dur:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="y" values="{y + height - low:.1f};{y + height - high:.1f};'
            f'{y + height - low:.1f}" dur="{dur:.2f}s" begin="{begin:.2f}s" '
            f'repeatCount="indefinite"/></rect>'
        )
    return "\n".join(parts)


def _gauge(cx: int, cy: int, radius: int, share: float, label: str, value: str,
           color: str) -> str:
    circumference = 2 * math.pi * radius
    filled = circumference * max(0.04, min(share, 1.0))
    return f"""<g>
  <circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{color}" stroke-opacity=".12" stroke-width="6"/>
  <circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{color}" stroke-width="6"
          stroke-linecap="round" stroke-dasharray="{filled:.1f} {circumference:.1f}"
          transform="rotate(-90 {cx} {cy})" filter="url(#glow)">
    <animate attributeName="stroke-opacity" values=".55;1;.55" dur="3.4s" repeatCount="indefinite"/>
  </circle>
  <text x="{cx}" y="{cy + 6}" text-anchor="middle" class="mono" font-size="19"
        font-weight="700" fill="{INK}">{value}</text>
  <text x="{cx}" y="{cy + radius + 20}" text-anchor="middle" class="mono" font-size="9"
        fill="{MUTED}" letter-spacing="1.6">{label}</text>
</g>"""


def _terminal_lines() -> str:
    rows = [
        (0.35, CYAN, "$ python -m testpilot --git-range origin/main...HEAD"),
        (0.85, DIM, "  graph: 41 modules, 63 edges, 0 cycles"),
        (1.30, GREEN, "  selected 8/11 tests, uncovered 0"),
        (1.75, CYAN, "$ pytest -q @impact.matrix"),
        (2.15, DIM, "  shard 1 PASS  shard 2 PASS  shard 3 PASS"),
    ]
    out = []
    for index, (begin, color, text) in enumerate(rows):
        x = 300
        y = 366 + index * 24
        out.append(
            f'<text x="{x}" y="{y}" class="mono" font-size="12.5" fill="{color}">'
            + text
            + f'<animate attributeName="opacity" values=".35;1;.35" dur="4.2s" '
            f'begin="{begin}s" repeatCount="indefinite"/></text>'
        )
    return "\n".join(out)



def _pipeline(x: int, y: int) -> str:
    """Схема пайплайна: diff -> граф -> отбор -> шарды."""
    nodes = [
        ("DIFF", "origin/main...HEAD", CYAN),
        ("GRAPH", "41 modules / 63 edges", ICE),
        ("SELECT", "8 of 11 tests", PINK),
        ("RUN", "3 shards / pass", GREEN),
    ]
    gap, box_w, box_h = 214, 176, 62
    parts = []
    for index, (title, note, color) in enumerate(nodes):
        bx = x + index * gap
        parts.append(
            f'<rect x="{bx}" y="{y}" width="{box_w}" height="{box_h}" rx="8" '
            f'fill="{color}" fill-opacity=".05" stroke="{color}" stroke-opacity=".35"/>'
            f'<text x="{bx + 14}" y="{y + 24}" class="mono" font-size="10.5" '
            f'fill="{color}" letter-spacing="1.6">{title}</text>'
            f'<text x="{bx + 14}" y="{y + 46}" class="mono" font-size="10" '
            f'fill="{DIM}">{note}</text>'
        )
        if index < len(nodes) - 1:
            ax = bx + box_w
            parts.append(
                f'<line x1="{ax}" y1="{y + box_h / 2}" x2="{ax + gap - box_w - 10}" '
                f'y2="{y + box_h / 2}" stroke="{CYAN}" stroke-opacity=".35" '
                f'stroke-dasharray="4 4">'
                f'<animate attributeName="stroke-dashoffset" from="0" to="-16" '
                f'dur="1.4s" repeatCount="indefinite"/></line>'
                f'<path d="M{ax + gap - box_w - 10} {y + box_h / 2} l-6 -4 v8 z" fill="{CYAN}" fill-opacity=".5"/>'
            )
    return "\n".join(parts)


def _status_strip(y: int, stats: Stats, width: int) -> str:
    items = [
        ("PYTHON", "3.12"),
        ("TESTS", "104"),
        ("COVERAGE", "97%"),
        ("CYCLE TIME", "32s"),
        ("REPOS", str(len(stats.repos))),
        ("UPTIME", "2026"),
    ]
    parts = []
    step = (width - 80) / len(items)
    for index, (label, value) in enumerate(items):
        x = 40 + index * step
        parts.append(
            f'<text x="{x}" y="{y}" class="mono" font-size="9" fill="{MUTED}" letter-spacing="1.8">{label}</text>'
            f'<text x="{x}" y="{y + 20}" class="mono" font-size="15" font-weight="700" fill="{INK}">{value}</text>'
        )
        if index:
            parts.append(
                f'<line x1="{x - 18}" y1="{y - 12}" x2="{x - 18}" y2="{y + 22}" '
                f'stroke="{CYAN}" stroke-opacity=".12"/>'
            )
    return "\n".join(parts)


def build_hero(stats: Stats) -> str:
    width, height = 1200, 820
    floor = _floor(width, height, 560)
    bars = _equalizer(944, 360, 22, 10, 5, 150)
    gauges = "".join(
        [
            _gauge(996, 176, 54, 0.92, "COVERAGE", "92%", CYAN),
            _gauge(1108, 214, 38, 0.97, "TESTS", "97%", PINK),
        ]
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{stats.name}">
<title>{stats.name}</title>
<defs>
  <radialGradient id="sky" cx="50%" cy="4%" r="82%">
    <stop offset="0%" stop-color="#16303a"/>
    <stop offset="38%" stop-color="#0b191f"/>
    <stop offset="100%" stop-color="{VOID}"/>
  </radialGradient>
  <linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#ffffff"/>
    <stop offset="52%" stop-color="#d6eef4"/>
    <stop offset="54%" stop-color="#7fb3c2"/>
    <stop offset="100%" stop-color="#e9f9fc"/>
  </linearGradient>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{CYAN}" stop-opacity=".95"/>
    <stop offset="42%" stop-color="{CYAN}" stop-opacity=".06"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity=".8"/>
  </linearGradient>
  <linearGradient id="beam" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{CYAN}" stop-opacity="0"/>
    <stop offset="50%" stop-color="{CYAN}" stop-opacity=".22"/>
    <stop offset="100%" stop-color="{CYAN}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="ticker" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{CYAN}" stop-opacity="0"/>
    <stop offset="18%" stop-color="{CYAN}" stop-opacity=".7"/>
    <stop offset="82%" stop-color="{PINK}" stop-opacity=".7"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="ringgrad" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{CYAN}"/><stop offset="100%" stop-color="{PINK}"/>
  </linearGradient>

  <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
    <rect width="4" height="1.2" fill="{CYAN}" fill-opacity=".045"/>
  </pattern>
  <pattern id="micro" width="26" height="26" patternUnits="userSpaceOnUse">
    <path d="M26 0H0V26" fill="none" stroke="{CYAN}" stroke-opacity=".035"/>
    <circle cx="0" cy="0" r="1" fill="{CYAN}" fill-opacity=".12"/>
  </pattern>

  <radialGradient id="vignette" cx="50%" cy="50%" r="72%">
    <stop offset="55%" stop-color="#000" stop-opacity="0"/>
    <stop offset="100%" stop-color="#000" stop-opacity=".55"/>
  </radialGradient>

  <filter id="glow" x="-60%" y="-60%" width="220%" height="220%">
    <feGaussianBlur stdDeviation="3.4" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="soft" x="-40%" y="-40%" width="180%" height="180%">
    <feGaussianBlur stdDeviation="18"/>
  </filter>
  <filter id="tight" x="-20%" y="-20%" width="140%" height="140%">
    <feGaussianBlur stdDeviation="1.4"/>
  </filter>

  <clipPath id="frame"><rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="20"/></clipPath>
</defs>

<style>
  .mono {{ font-family: {MONO}; }}
  .ga {{ animation: ga 7s steps(1) infinite; }}
  .gb {{ animation: gb 7s steps(1) infinite; }}
  .pulse {{ animation: pulse 3.2s ease-in-out infinite; }}
  .spin-slow {{ animation: spin 26s linear infinite; transform-origin: 158px 208px; }}
  .spin-rev {{ animation: spin 40s linear infinite reverse; transform-origin: 158px 208px; }}
  .spin-fast {{ animation: spin 12s linear infinite; transform-origin: 158px 208px; }}
  .flicker {{ animation: flicker 4.6s steps(1) infinite; }}
  @keyframes ga {{
    0%, 88%, 100% {{ transform: translate(0,0); opacity: 0 }}
    89% {{ transform: translate(-3px,2px); opacity: .95 }}
    91% {{ transform: translate(3px,-2px); opacity: .8 }}
    93% {{ transform: translate(-2px,0); opacity: .55 }}
    95% {{ transform: translate(2px,1px); opacity: .35 }}
  }}
  @keyframes gb {{
    0%, 90%, 100% {{ transform: translate(0,0); opacity: 0 }}
    91% {{ transform: translate(3px,-2px); opacity: .9 }}
    94% {{ transform: translate(-3px,2px); opacity: .6 }}
    96% {{ transform: translate(2px,1px); opacity: .4 }}
  }}
  @keyframes pulse {{ 0%,100% {{ opacity: .3 }} 50% {{ opacity: 1 }} }}
  @keyframes spin {{ to {{ transform: rotate(360deg) }} }}
  @keyframes flicker {{
    0%,100% {{ opacity: 1 }} 43% {{ opacity: 1 }} 44% {{ opacity: .35 }}
    45% {{ opacity: 1 }} 71% {{ opacity: 1 }} 72% {{ opacity: .6 }} 73% {{ opacity: 1 }}
  }}
</style>

<g clip-path="url(#frame)">
  <rect width="{width}" height="{height}" fill="url(#sky)"/>
  <rect width="{width}" height="{height}" fill="url(#micro)"/>

  <circle cx="230" cy="120" r="240" fill="{CYAN}" opacity=".10" filter="url(#soft)"/>
  <circle cx="1010" cy="470" r="260" fill="{PINK}" opacity=".08" filter="url(#soft)"/>
  <circle cx="600" cy="520" r="300" fill="{CYAN}" opacity=".05" filter="url(#soft)"/>

  <g opacity=".9">{floor}</g>

  <rect x="-360" y="0" width="360" height="{height}" fill="url(#beam)">
    <animate attributeName="x" from="-360" to="{width}" dur="9s" repeatCount="indefinite"/>
  </rect>

  <!-- HUD углы -->
  <g stroke="{CYAN}" stroke-opacity=".5" fill="none" stroke-width="1.4">
    <path d="M40 86 V44 H82"/><path d="M{width - 82} 44 H{width - 40} V86"/>
    <path d="M40 {height - 112} V{height - 78} H82"/>
    <path d="M{width - 82} {height - 78} H{width - 40} V{height - 112}"/>
  </g>
  <g class="mono" font-size="10" fill="{MUTED}" letter-spacing="2.4">
    <text x="96" y="56">SYS / PROFILE</text>
    <text x="{width - 96}" y="56" text-anchor="end">56.83N 60.60E</text>
    <text x="96" y="{height - 78}">BUILD 2026.11 / REV {stats.commits_year or 0}</text>
    <text x="{width - 96}" y="{height - 78}" text-anchor="end">CHANNEL / MAIN</text>
  </g>

  <!-- монограмма -->
  <g>
    <circle cx="158" cy="208" r="86" fill="none" stroke="{CYAN}" stroke-opacity=".10"/>
    <circle class="spin-rev" cx="158" cy="208" r="72" fill="none" stroke="{CYAN}"
            stroke-opacity=".30" stroke-width="1" stroke-dasharray="42 18"/>
    <circle class="spin-slow" cx="158" cy="208" r="60" fill="none" stroke="url(#ringgrad)"
            stroke-width="2" stroke-dasharray="4 14" stroke-linecap="round"/>
    <circle class="spin-fast" cx="158" cy="208" r="46" fill="none" stroke="{ICE}"
            stroke-opacity=".45" stroke-width="1" stroke-dasharray="2 9"/>
    <circle cx="158" cy="208" r="34" fill="#07131a" stroke="{CYAN}" stroke-opacity=".45"/>
    <g class="pulse" filter="url(#glow)">
      <path d="M158 186 L178 208 L158 230 L138 208 Z" fill="none" stroke="{ICE}" stroke-width="1.6"/>
      <circle cx="158" cy="208" r="5" fill="{ICE}"/>
    </g>
    <g class="mono" font-size="8.5" fill="{MUTED}" letter-spacing="1.2">
      <text x="158" y="132" text-anchor="middle">N</text>
      <text x="158" y="288" text-anchor="middle">S</text>
      <text x="82" y="211" text-anchor="middle">W</text>
      <text x="234" y="211" text-anchor="middle">E</text>
    </g>
    <circle cx="158" cy="122" r="3" fill="{PINK}" filter="url(#glow)">
      <animate attributeName="opacity" values="1;.25;1" dur="2.6s" repeatCount="indefinite"/>
    </circle>
  </g>

  <!-- имя -->
  <g class="flicker">
    <text x="300" y="164" class="mono gb" font-size="66" font-weight="700" letter-spacing="-2.4" fill="{PINK}" opacity="0">MARYSA</text>
    <text x="300" y="164" class="mono ga" font-size="66" font-weight="700" letter-spacing="-2.4" fill="{CYAN}" opacity="0">MARYSA</text>
    <text x="300" y="164" class="mono" font-size="66" font-weight="700" letter-spacing="-2.4" fill="url(#chrome)">MARYSA</text>

    <text x="300" y="240" class="mono gb" font-size="66" font-weight="700" letter-spacing="-2.4" fill="{PINK}" opacity="0">UZUMAKI</text>
    <text x="300" y="240" class="mono ga" font-size="66" font-weight="700" letter-spacing="-2.4" fill="{CYAN}" opacity="0">UZUMAKI</text>
    <text x="300" y="240" class="mono" font-size="66" font-weight="700" letter-spacing="-2.4"
          fill="none" stroke="url(#chrome)" stroke-width="1.1" opacity=".55">UZUMAKI</text>
    <text x="300" y="240" class="mono" font-size="66" font-weight="700" letter-spacing="-2.4"
          fill="{VOID}" stroke="{ICE}" stroke-opacity=".9" stroke-width="1.3">UZUMAKI</text>
  </g>

  <text x="302" y="272" class="mono" font-size="13.5" fill="{DIM}" letter-spacing=".4">
    automation engineer &#183; python &#183; ros/px4
  </text>

  <!-- чипы -->
  <g class="mono" font-size="10.5" letter-spacing="1.2">
    <rect x="300" y="290" width="104" height="22" rx="4" fill="{CYAN}" fill-opacity=".08" stroke="{CYAN}" stroke-opacity=".35"/>
    <text x="352" y="305" text-anchor="middle" fill="{ICE}">PYTHON</text>
    <rect x="414" y="290" width="92" height="22" rx="4" fill="{PINK}" fill-opacity=".08" stroke="{PINK}" stroke-opacity=".35"/>
    <text x="460" y="305" text-anchor="middle" fill="{PINK}">CI / CD</text>
    <rect x="516" y="290" width="86" height="22" rx="4" fill="{LIME}" fill-opacity=".07" stroke="{LIME}" stroke-opacity=".3"/>
    <text x="559" y="305" text-anchor="middle" fill="{LIME}">ROS</text>
    <rect x="612" y="290" width="118" height="22" rx="4" fill="{AMBER}" fill-opacity=".07" stroke="{AMBER}" stroke-opacity=".3"/>
    <text x="671" y="305" text-anchor="middle" fill="{AMBER}">TEST IMPACT</text>
  </g>

  <!-- терминал -->
  <g>
    <rect x="300" y="330" width="612" height="150" rx="10" fill="#04121a" fill-opacity=".72"
          stroke="{CYAN}" stroke-opacity=".22"/>
    <line x1="300" y1="356" x2="912" y2="356" stroke="{CYAN}" stroke-opacity=".14"/>
    <circle cx="318" cy="343" r="3.4" fill="{PINK}" fill-opacity=".8"/>
    <circle cx="332" cy="343" r="3.4" fill="{AMBER}" fill-opacity=".8"/>
    <circle cx="346" cy="343" r="3.4" fill="{GREEN}" fill-opacity=".8"/>
    <text x="600" y="347" text-anchor="middle" class="mono" font-size="9.5" fill="{MUTED}"
          letter-spacing="2">zsh / testpilot</text>
    {_pipeline(300, 512)}
    {_terminal_lines()}
    <rect x="614" y="456" width="8" height="13" fill="{CYAN}" opacity=".9">
      <animate attributeName="opacity" values="1;1;0;0" dur="1.1s" repeatCount="indefinite"/>
    </rect>
  </g>

  <!-- приборы -->
  {gauges}
  {bars}
  <text x="944" y="318" class="mono" font-size="9" fill="{MUTED}" letter-spacing="1.6">LOAD</text>
  <g class="mono" font-size="9" fill="{MUTED}" letter-spacing="1.6">
    <line x1="944" y1="466" x2="1156" y2="466" stroke="{CYAN}" stroke-opacity=".14"/>
    <text x="944" y="482">I/O</text>
    <text x="1156" y="482" text-anchor="end">{stats.contributions_year or 0} EVENTS</text>
  </g>

  <!-- бегущая строка -->
  <g>
    <rect x="0" y="754" width="{width}" height="66" fill="#03101a" fill-opacity=".82"/>
    <line x1="0" y1="754" x2="{width}" y2="754" stroke="url(#ticker)" stroke-width="1.2"/>
    <line x1="0" y1="820" x2="{width}" y2="820" stroke="url(#ticker)" stroke-width="1.2"/>
    <text x="0" y="794" class="mono" font-size="13" fill="{ICE}" letter-spacing="3" opacity=".85">
      TESTPILOT &#9670; PYTHON &#9670; ASYNCIO &#9670; ROS/PX4 &#9670; CI/CD &#9670;
      TEST IMPACT &#9670; AUTOMATION &#9670; PLAYWRIGHT &#9670; SQLITE &#9670;
      TESTPILOT &#9670; PYTHON &#9670; ASYNCIO &#9670; ROS/PX4 &#9670; CI/CD &#9670;
      TEST IMPACT &#9670; AUTOMATION &#9670; PLAYWRIGHT &#9670; SQLITE &#9670;
      <animateTransform attributeName="transform" type="translate" values="1200 0; -1260 0"
                        dur="26s" repeatCount="indefinite"/>
    </text>
  </g>

  {_status_strip(688, stats, width)}
  <line x1="40" y1="662" x2="{width - 40}" y2="662" stroke="{CYAN}" stroke-opacity=".12"/>
  <rect width="{width}" height="{height}" fill="url(#scan)"/>
  <rect width="{width}" height="{height}" fill="url(#vignette)"/>
</g>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="20" fill="none"
      stroke="url(#edge)" stroke-width="1.6"/>
</svg>
"""


# ------------------------------------------------------------------------ stats


def _heatmap(days: list[int], x0: int, y0: int, cell: int = 9, gap: int = 3) -> str:
    if not days:
        return ""
    weeks = min(53, (len(days) + 6) // 7)
    cells = days[-weeks * 7 :]
    peak = max(cells) or 1
    parts = []
    for index, count in enumerate(cells):
        week, day = divmod(index, 7)
        ratio = count / peak
        if count == 0:
            fill, opacity = "#101f27", "1"
        elif ratio < 0.34:
            fill, opacity = CYAN, ".3"
        elif ratio < 0.67:
            fill, opacity = CYAN, ".6"
        else:
            fill, opacity = ICE, ".95"
        parts.append(
            f'<rect x="{x0 + week * (cell + gap)}" y="{y0 + day * (cell + gap)}" '
            f'width="{cell}" height="{cell}" rx="2" fill="{fill}" opacity="0">'
            f'<animate attributeName="opacity" from="0" to="{opacity}" dur="240ms" '
            f'begin="{((index * 7) % 1600)}ms" fill="freeze"/></rect>'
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
    parts = []
    cursor = float(x0)
    for index, (language, size) in enumerate(ranked):
        seg = width * size / total
        color = LANG_COLORS.get(language, LANG_COLORS["Other"])
        parts.append(
            f'<rect x="{cursor:.1f}" y="{y}" width="{max(seg - 2, 2):.1f}" height="9" '
            f'rx="{3 if index == 0 else 0}" fill="{color}" opacity=".9"/>'
        )
        cursor += seg
    return "\n".join(parts), [(name, round(size / total * 100)) for name, size in ranked]


def build_stats(stats: Stats) -> str:
    stars = sum(repo.stars for repo in stats.repos)
    bar, languages = _language_bar(stats.repos, 78, 236, 420)
    legend = "\n".join(
        f'<text x="78" y="{262 + index * 16}" class="mono" font-size="10.5" fill="{DIM}">'
        f'<tspan fill="{LANG_COLORS.get(name, "#8b949e")}">&#9632;</tspan>  {name} {share}%</text>'
        for index, (name, share) in enumerate(languages[:4])
        if share > 0
    )
    heat = _heatmap(stats.calendar, 626, 92)
    note = "offline preview" if stats.offline else "live feed"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-label="Telemetry">
<title>{stats.name} telemetry</title>
<defs>
  <linearGradient id="sbg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#0a161c"/><stop offset="100%" stop-color="#050b0f"/>
  </linearGradient>
  <linearGradient id="sedge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{CYAN}" stop-opacity=".85"/>
    <stop offset="55%" stop-color="{CYAN}" stop-opacity=".05"/>
    <stop offset="100%" stop-color="{PINK}" stop-opacity=".6"/>
  </linearGradient>
  <pattern id="sgrid" width="30" height="30" patternUnits="userSpaceOnUse">
    <path d="M30 0H0V30" fill="none" stroke="{CYAN}" stroke-opacity=".03"/>
  </pattern>
</defs>
<style>.mono {{ font-family: {MONO}; }}</style>
<rect x="1" y="1" width="1198" height="318" rx="14" fill="url(#sbg)"/>
<rect x="1" y="1" width="1198" height="318" rx="14" fill="url(#sgrid)"/>

<g class="mono" font-size="10" fill="{MUTED}" letter-spacing="2.2">
  <text x="42" y="42">TELEMETRY / {note.upper()}</text>
  <text x="1158" y="42" text-anchor="end">GENERATED {datetime.now(UTC).strftime('%Y-%m-%d')}</text>
</g>
<line x1="42" y1="56" x2="1158" y2="56" stroke="url(#sedge)"/>

<g class="mono">
  <text x="42" y="126" font-size="46" font-weight="700" fill="{INK}">{len(stats.repos)}</text>
  <text x="42" y="150" font-size="9.5" fill="{MUTED}" letter-spacing="1.8">REPOS</text>

  <text x="180" y="126" font-size="46" font-weight="700" fill="{INK}">{stars}</text>
  <text x="180" y="150" font-size="9.5" fill="{MUTED}" letter-spacing="1.8">STARS</text>

  <text x="300" y="126" font-size="46" font-weight="700" fill="{INK}">{stats.commits_year or "&#183;"}</text>
  <text x="300" y="150" font-size="9.5" fill="{MUTED}" letter-spacing="1.8">COMMITS/Y</text>

  <text x="470" y="126" font-size="46" font-weight="700" fill="{ICE}">{stats.streak}</text>
  <text x="470" y="150" font-size="9.5" fill="{MUTED}" letter-spacing="1.8">STREAK</text>

  <text x="600" y="126" font-size="46" font-weight="700" fill="{PINK}">{stats.contributions_year}</text>
  <text x="600" y="150" font-size="9.5" fill="{MUTED}" letter-spacing="1.8">YEAR TOTAL</text>
</g>

<text x="42" y="204" class="mono" font-size="10" fill="{MUTED}" letter-spacing="1.8">LANGUAGE MIX</text>
{bar}
{legend}

<text x="626" y="72" class="mono" font-size="10" fill="{MUTED}" letter-spacing="2.2">CONTRIBUTION MAP / 52 WEEKS</text>
{heat}
<line x1="626" y1="272" x2="1158" y2="272" stroke="{CYAN}" stroke-opacity=".12"/>
<text x="626" y="292" class="mono" font-size="10" fill="{MUTED}">BEST STREAK {stats.best_streak} DAYS</text>
<text x="1158" y="292" class="mono" font-size="10" fill="{MUTED}" text-anchor="end">FOLLOWERS {stats.followers}</text>

<rect x="1" y="1" width="1198" height="318" rx="14" fill="none" stroke="url(#sedge)" stroke-width="1.3"/>
</svg>
"""


# ----------------------------------------------------------------- constellation


def build_constellation(stats: Stats) -> str:
    width, height = 1200, 460
    cx, cy = width / 2, 268
    repos = [repo for repo in stats.repos if repo.name]
    if not repos:
        repos = [Repo("testpilot", language="Python", size=120)]

    groups: dict[str, list[Repo]] = {}
    for repo in repos:
        groups.setdefault(repo.language, []).append(repo)

    languages = sorted(groups, key=lambda name: -sum(repo.size for repo in groups[name]))[:8]
    sector = math.tau / max(len(languages), 1)
    nodes: list[tuple[Repo, float, float, float]] = []
    for index, language in enumerate(languages):
        members = groups[language][:5]
        base = index * sector - math.pi / 2
        for slot, repo in enumerate(members):
            theta = base + (slot - (len(members) - 1) / 2) * 0.36
            band = 0.8 + 0.32 * (slot % 3)
            x = cx + math.cos(theta) * 250 * band * 1.75
            y = cy + math.sin(theta) * 250 * band * 0.62
            radius = 5 + min(math.log1p(repo.stars) * 2.6 + math.log1p(repo.size) * 0.8, 11)
            nodes.append((repo, min(max(x, 120), width - 120), min(max(y, 110), height - 60), radius))

    edges = []
    for index, (left, x1, y1, _) in enumerate(nodes):
        for right, x2, y2, _ in nodes[index + 1 :]:
            if left.language != right.language:
                continue
            distance = math.dist((x1, y1), (x2, y2))
            if distance > 200:
                continue
            opacity = max(0.05, 0.28 - distance / 900)
            edges.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{CYAN}" stroke-opacity="{opacity:.2f}" stroke-width="1"/>'
            )

    dots, labels = [], []
    for index, (repo, x, y, radius) in enumerate(nodes[:26]):
        color = LANG_COLORS.get(repo.language, LANG_COLORS["Other"])
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius * 2.4:.1f}" fill="{color}" '
            f'fill-opacity=".08"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" '
            f'fill-opacity=".3" stroke="{color}" stroke-width="1.3">'
            f'<animate attributeName="r" values="{radius:.1f};{radius * 1.14:.1f};{radius:.1f}" '
            f'dur="{3 + (index % 5) * 0.55:.1f}s" repeatCount="indefinite"/></circle>'
        )
        labels.append(
            f'<text x="{x:.1f}" y="{y + (-radius - 9 if index % 2 == 0 else radius + 16):.1f}" '
            f'class="mono" font-size="9.5" fill="{DIM}" '
            f'text-anchor="{"end" if x > width - 300 else "middle"}">{repo.name[:18]}</text>'
        )

    orbits = "".join(
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}"/>'
        for rx, ry in ((430, 150), (300, 104), (170, 58))
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Repository map">
<title>Repository map</title>
<defs>
  <radialGradient id="cbg" cx="50%" cy="48%" r="72%">
    <stop offset="0%" stop-color="#0d1c24"/><stop offset="100%" stop-color="#050a0d"/>
  </radialGradient>
  <pattern id="cgrid" width="40" height="40" patternUnits="userSpaceOnUse">
    <path d="M40 0H0V40" fill="none" stroke="{CYAN}" stroke-opacity=".025"/>
  </pattern>
</defs>
<style>.mono {{ font-family: {MONO}; }}</style>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="url(#cbg)"/>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="url(#cgrid)"/>

<g class="mono" font-size="10" fill="{MUTED}" letter-spacing="2.2">
  <text x="42" y="40">REPOSITORY MAP / ORBITAL VIEW</text>
  <text x="{width - 42}" y="40" text-anchor="end">{len(nodes)} NODES</text>
</g>
<line x1="42" y1="54" x2="{width - 42}" y2="54" stroke="{CYAN}" stroke-opacity=".12"/>

<g fill="none" stroke="{CYAN}" stroke-opacity=".09">{orbits}</g>
<circle cx="{cx}" cy="{cy}" r="3" fill="{CYAN}" fill-opacity=".6">
  <animate attributeName="r" values="3;5;3" dur="3.6s" repeatCount="indefinite"/>
</circle>
{chr(10).join(edges)}
{chr(10).join(dots)}
{chr(10).join(labels)}

<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="none" stroke="{CYAN}" stroke-opacity=".2" stroke-width="1.2"/>
</svg>
"""


# ----------------------------------------------------------------------- stack


def build_stack(stats: Stats) -> str:
    width, height = 1200, 300
    groups = [
        ("LANGUAGES", [("Python", .92), ("JavaScript", .55), ("C++", .34), ("Shell", .28)], CYAN),
        ("BOTS / DATA", [("aiogram", .8), ("curl_cffi", .58), ("Playwright", .46), ("SQLite", .4)], PINK),
        ("ROBOTICS", [("ROS", .62), ("PX4", .5), ("Raspberry Pi", .44)], LIME),
        ("DELIVERY", [("Git", .9), ("GitHub Actions", .78), ("pytest", .66), ("mypy", .52)], AMBER),
    ]
    columns = []
    for index, (title, items, color) in enumerate(groups):
        x = 42 + index * 290
        rows = []
        for row, (name, share) in enumerate(items):
            y = 128 + row * 34
            rows.append(
                f'<text x="{x}" y="{y}" class="mono" font-size="11.5" fill="{DIM}">{name}</text>'
                f'<rect x="{x}" y="{y + 8}" width="238" height="4" rx="2" fill="{color}" fill-opacity=".12"/>'
                f'<rect x="{x}" y="{y + 8}" width="{238 * share:.0f}" height="4" rx="2" fill="{color}" fill-opacity=".8">'
                f'<animate attributeName="width" from="0" to="{238 * share:.0f}" dur="900ms" '
                f'begin="{0.1 + row * 0.08 + index * 0.1:.2f}s" fill="freeze"/></rect>'
            )
        columns.append(
            f'<text x="{x}" y="96" class="mono" font-size="9.5" fill="{color}" letter-spacing="1.8">{title}</text>'
            + "".join(rows)
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Stack">
<title>Stack</title>
<defs>
  <linearGradient id="kbg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#0a161c"/><stop offset="100%" stop-color="#050b0f"/>
  </linearGradient>
  <pattern id="kgrid" width="30" height="30" patternUnits="userSpaceOnUse">
    <path d="M30 0H0V30" fill="none" stroke="{CYAN}" stroke-opacity=".03"/>
  </pattern>
</defs>
<style>.mono {{ font-family: {MONO}; }}</style>
<rect x="1" y="1" width="1198" height="298" rx="14" fill="url(#kbg)"/>
<rect x="1" y="1" width="1198" height="298" rx="14" fill="url(#kgrid)"/>
<g class="mono" font-size="10" fill="{MUTED}" letter-spacing="2.2">
  <text x="42" y="42">STACK / WORKING SET</text>
  <text x="1158" y="42" text-anchor="end">SELF-REPORTED</text>
</g>
<line x1="42" y1="54" x2="1158" y2="54" stroke="{CYAN}" stroke-opacity=".12"/>
{chr(10).join(columns)}
<line x1="42" y1="272" x2="1158" y2="272" stroke="{CYAN}" stroke-opacity=".1"/>
<text x="42" y="290" class="mono" font-size="9.5" fill="{MUTED}">BAR LENGTH IS RELATIVE CONFIDENCE, NOT YEARS</text>
<rect x="1" y="1" width="1198" height="298" rx="14" fill="none" stroke="{CYAN}" stroke-opacity=".18" stroke-width="1.2"/>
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
    (ASSETS / "stack.svg").write_text(build_stack(stats), encoding="utf-8")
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
