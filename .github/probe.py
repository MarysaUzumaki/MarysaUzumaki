import json, os, urllib.request, urllib.error

token = os.environ.get("GITHUB_TOKEN")
print("token present:", bool(token), "len:", len(token or ""))

query = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { weeks { contributionDays { contributionCount } } }
    }
  }
}
"""
req = urllib.request.Request(
    "https://api.github.com/graphql",
    data=json.dumps({"query": query, "variables": {"login": "MarysaUzumaki"}}).encode(),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
    },
)
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.loads(r.read())
    print("status ok")
    print(json.dumps(body)[:400])
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code, exc.read()[:400])
except Exception as exc:
    print("FAILED", type(exc).__name__, str(exc)[:300])
