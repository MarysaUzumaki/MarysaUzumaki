#!/usr/bin/env python3
"""Собирает ассеты профиля и подставляет их в README.

Имена файлов содержат хеш содержимого: GitHub кэширует картинки по URL, и без
смены имени в README он показывает старую версию. Скрипт сам переписывает
ссылки, поэтому ночной workflow никогда не отстаёт от кода.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import render

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"


def _write_versioned(name: str, payload: str) -> str:
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:10]
    versioned = f"{name}-{digest}.svg"
    (ASSETS / versioned).write_text(payload, encoding="utf-8")
    for stale in ASSETS.glob(f"{name}-*.svg"):
        if stale.name != versioned:
            stale.unlink()
    return versioned


def _update_readme(names: dict[str, str]) -> None:
    """Ставит актуальные ссылки и убирает дубли, оставшиеся от слияний."""
    if not README.is_file():
        return

    text = README.read_text(encoding="utf-8")
    for panel, versioned in names.items():
        tag = re.compile(rf'<img[^>]*src="assets/{panel}(?:-[0-9a-f]{{10}})?\.svg"[^>]*>')
        seen: list[bool] = []

        def rewrite(match: re.Match[str], seen: list[bool] = seen) -> str:
            if seen:
                return ""
            seen.append(True)
            return re.sub(r'src="[^"]*"', f'src="assets/{versioned}"', match.group(0), count=1)

        text = tag.sub(rewrite, text)

    README.write_text(text, encoding="utf-8")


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


def fetch(login: str, token: str | None) -> render.Stats:
    stats = render.Stats(login=login)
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
                render.Repo(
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
            stats.streak, stats.best_streak = render.streaks(days)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError):
            pass

    stats.repos.sort(key=lambda repo: (-repo.stars, -repo.size, repo.name))
    return stats


def main() -> int:
    login = os.environ.get("PROFILE_USER", "MarysaUzumaki")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    ASSETS.mkdir(parents=True, exist_ok=True)

    stats = fetch(login, token)
    names = {
        "hero": _write_versioned("hero", render.hero(stats)),
        "stats": _write_versioned("stats", render.stats_card(stats)),
        "stack": _write_versioned("stack", render.stack(stats)),
        "constellation": _write_versioned("constellation", render.constellation(stats)),
    }
    _update_readme(names)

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
                "assets": names,
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "offline": stats.offline,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"assets: {names}")
    print(f"repos: {len(stats.repos)}, offline: {stats.offline}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
