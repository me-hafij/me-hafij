#!/usr/bin/env python3
"""Generate Hafij's Singularity-style GitHub telemetry SVGs from live GitHub data."""
from __future__ import annotations

import json
import math
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USERNAME = os.getenv("GITHUB_USERNAME", "me-hafij")
TOKEN = os.getenv("GITHUB_TOKEN")
GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query ProfileTelemetry($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    login
    createdAt
    followers { totalCount }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
    ownedRepos: repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""

DARK = {
    "bg": "#04050a", "panel": "#080b12", "stroke": "#263244",
    "text": "#f4f1ea", "muted": "#8a96a8", "accent": "#7dd3fc",
    "accent2": "#38bdf8", "grid": "#1b2635", "barbg": "#142333",
}
LIGHT = {
    "bg": "#f7fafc", "panel": "#ffffff", "stroke": "#cbd5e1",
    "text": "#172033", "muted": "#64748b", "accent": "#0369a1",
    "accent2": "#0284c7", "grid": "#dbe4ee", "barbg": "#e2e8f0",
}


def request_graphql(payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "hafij-profile-telemetry",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(GRAPHQL_URL, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not connect to GitHub: {exc.reason}") from exc
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + "; ".join(e.get("message", "Unknown error") for e in result["errors"]))
    user = result.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user '{USERNAME}' was not found or is not accessible.")
    return user


def longest_streak(days: list[dict]) -> int:
    best = current = 0
    previous = None
    for item in sorted(days, key=lambda x: x["date"]):
        day = date.fromisoformat(item["date"])
        if item["contributionCount"] > 0:
            current = current + 1 if previous and day == previous + timedelta(days=1) else 1
            best = max(best, current)
        else:
            current = 0
        previous = day
    return best


def collect_stats(user: dict, start: date, end: date) -> dict:
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [d for week in calendar["weeks"] for d in week["contributionDays"]]
    # Keep only dates inside the requested rolling 365-day window.
    days = [d for d in days if start.isoformat() <= d["date"] <= end.isoformat()]
    monthly = defaultdict(int)
    for item in days:
        monthly[item["date"][:7]] += item["contributionCount"]
    month_keys = sorted(monthly)[-12:]
    month_values = [monthly[k] for k in month_keys]
    while len(month_values) < 12:
        month_values.insert(0, 0)
        month_keys.insert(0, "")

    languages = defaultdict(int)
    stars = 0
    repos = user["ownedRepos"]["nodes"]
    for repo in repos:
        stars += repo["stargazerCount"]
        for edge in repo["languages"]["edges"]:
            languages[edge["node"]["name"]] += edge["size"]
    top_languages = sorted(languages.items(), key=lambda x: x[1], reverse=True)[:6]
    total_bytes = sum(value for _, value in top_languages) or 1

    created = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00")).date()
    years = max(0, end.year - created.year - ((end.month, end.day) < (created.month, created.day)))
    return {
        "login": user["login"],
        "years": years,
        "contributions": sum(d["contributionCount"] for d in days),
        "active_days": sum(1 for d in days if d["contributionCount"] > 0),
        "streak": longest_streak(days),
        "stars": stars,
        "followers": user["followers"]["totalCount"],
        "monthly": month_values,
        "month_labels": [datetime.strptime(k, "%Y-%m").strftime("%b").upper() if k else "" for k in month_keys],
        "busiest_month": month_keys[month_values.index(max(month_values))] if month_values and max(month_values) else "—",
        "languages": [(name, size, size / total_bytes) for name, size in top_languages],
        "repo_count": user["ownedRepos"]["totalCount"],
    }


def fmt(value: int) -> str:
    return f"{value:,}"


def svg_for(stats: dict, palette: dict, theme: str) -> str:
    c = palette
    months = stats["monthly"]
    # Twelve-point radial orbit; scale against the largest month while preserving a visible baseline.
    max_month = max(months) if months else 0
    points = []
    cx, cy = 236, 244
    for index, value in enumerate(months):
        angle = -math.pi / 2 + index * 2 * math.pi / 12
        radius = 42 + (value / max_month * 86 if max_month else 0)
        points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    orbit_path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points) + " Z"
    busiest_index = months.index(max_month) if max_month else 0
    peak_x, peak_y = points[busiest_index]
    month_names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    grid = []
    for radius in (44, 88, 132):
        grid.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{c["grid"]}"/>')
    for i, name in enumerate(month_names):
        a = -math.pi / 2 + i * 2 * math.pi / 12
        x2, y2 = cx + math.cos(a) * 132, cy + math.sin(a) * 132
        tx, ty = cx + math.cos(a) * 151, cy + math.sin(a) * 151 + 3
        grid.append(f'<line x1="{cx}" y1="{cy}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c["grid"]}"/>')
        grid.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" class="tiny">{name}</text>')

    stat_cards = [
        (470, 94, "ACCOUNT AGE", str(stats["years"]), "YEARS ON GITHUB"),
        (698, 94, "DISTANCE", fmt(stats["contributions"]), "CONTRIBUTIONS · 12 MO"),
        (926, 94, "TIME IN ORBIT", fmt(stats["active_days"]), "ACTIVE DAYS"),
        (470, 206, "LONGEST BURN", str(stats["streak"]), "DAY STREAK"),
        (698, 206, "PAYLOAD", fmt(stats["stars"]), "STARS · OWNED PUBLIC REPOS"),
        (926, 206, "CREW", fmt(stats["followers"]), "FOLLOWERS"),
    ]
    cards = []
    for x, y, label, value, sub in stat_cards:
        cards.append(f'''<g class="rise">
          <path d="M{x} {y+10}V{y}H{x+10} M{x+202} {y}H{x+212}V{y+10} M{x+212} {y+86}V{y+96}H{x+202} M{x+10} {y+96}H{x}V{y+86}" fill="none" stroke="{c['accent']}" stroke-width="1.5"/>
          <text x="{x+16}" y="{y+26}" class="label">{escape(label)}</text>
          <text x="{x+14}" y="{y+66}" class="number">{escape(value)}</text>
          <text x="{x+16}" y="{y+84}" class="sub">{escape(sub)}</text>
        </g>''')

    language_parts = []
    x = 470
    bar_width = 665
    shown = stats["languages"]
    for index, (name, size, share) in enumerate(shown):
        width = bar_width * share
        opacity = max(0.22, 1 - index * 0.13)
        language_parts.append(f'<rect x="{x:.1f}" y="352" width="{width:.1f}" height="14" fill="{c["accent"]}" fill-opacity="{opacity:.2f}"/>')
        if index < 3:
            label = f'{escape(name.upper()[:14])} {share*100:.0f}%'
            language_parts.append(f'<text x="{x:.1f}" y="390" class="tiny">{label}</text>')
        x += width
    if not shown:
        language_parts.append(f'<text x="470" y="390" class="tiny">NO PUBLIC LANGUAGE DATA YET</text>')
    busy_label = datetime.strptime(stats["busiest_month"], "%Y-%m").strftime("%b %Y").upper() if stats["busiest_month"] != "—" else "NO ACTIVITY"
    latest_label = date.today().strftime("%d %b %Y").upper()
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="440" viewBox="0 0 1200 440" role="img" aria-label="GitHub telemetry for {escape(stats['login'])}: {fmt(stats['contributions'])} contributions, {fmt(stats['active_days'])} active days, {stats['streak']} day longest streak, {fmt(stats['stars'])} stars and {fmt(stats['followers'])} followers.">
<style>
text{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}} .tiny{{font-size:10px;letter-spacing:1px;fill:{c['muted']}}} .label{{font-size:11px;letter-spacing:2px;fill:{c['muted']}}} .sub{{font-size:9px;letter-spacing:1.1px;fill:{c['accent']}}} .number{{font-family:'Helvetica Neue','Segoe UI',Arial,sans-serif;font-size:38px;font-weight:300;fill:{c['text']}}}
.frame{{animation:fade .9s ease-out both}} .orbit{{stroke-dasharray:900;animation:draw 2.4s ease-out .3s both}} .rise{{animation:rise .8s ease-out both}} .pulse{{transform-box:fill-box;transform-origin:center;animation:pulse 2.5s ease-out 2.5s infinite}} .scan{{animation:scan 2.4s ease-in-out .2s both}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}} @keyframes draw{{from{{stroke-dashoffset:900}}to{{stroke-dashoffset:0}}}} @keyframes rise{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:translateY(0)}}}} @keyframes pulse{{0%{{opacity:.9;transform:scale(1)}}100%{{opacity:0;transform:scale(3)}}}} @keyframes scan{{from{{opacity:.8;transform:translateX(0)}}to{{opacity:0;transform:translateX(1160px)}}}} @media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<defs><linearGradient id="scan" x1="0" x2="1"><stop offset="0" stop-color="{c['accent']}" stop-opacity="0"/><stop offset="1" stop-color="{c['accent']}" stop-opacity=".28"/></linearGradient></defs>
<g class="frame"><rect x=".5" y=".5" width="1199" height="439" rx="14" fill="{c['bg']}" stroke="{c['stroke']}"/><path d="M14 36V14H36 M1164 14H1186V36 M1186 404V426H1164 M36 426H14V404" fill="none" stroke="{c['accent']}" stroke-width="1.5"/>
<text x="40" y="52" font-size="12" letter-spacing="3" fill="{c['accent']}">MISSION TELEMETRY</text><text x="1160" y="52" text-anchor="end" font-size="12" letter-spacing="2" fill="{c['muted']}">HORIZON · @{escape(stats['login'].upper())}</text><line x1="40" y1="66" x2="1160" y2="66" stroke="{c['stroke']}"/>
{''.join(grid)}<text x="236" y="418" text-anchor="middle" class="tiny">ORBIT · CONTRIBUTIONS PER MONTH</text></g>
<path d="{orbit_path}" fill="{c['accent']}" fill-opacity=".09"/><path class="orbit" d="{orbit_path}" fill="none" stroke="{c['accent']}" stroke-width="2" stroke-linejoin="round"/><circle class="pulse" cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="5" fill="none" stroke="{c['accent']}" stroke-width="1.5"/><circle cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="4" fill="{c['accent']}"/>
{''.join(cards)}<text x="470" y="340" class="label">SPECTRAL COMPOSITION · PUBLIC REPOSITORIES</text>{''.join(language_parts)}
<g class="scan" opacity="0"><rect x="0" y="14" width="80" height="412" fill="url(#scan)"/></g><text x="1160" y="418" text-anchor="end" class="tiny">UPDATED {latest_label} · {stats['repo_count']} PUBLIC OWNED REPOS SCANNED</text></svg>'''


def main() -> None:
    if not USERNAME:
        raise RuntimeError("Set GITHUB_USERNAME.")
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=364)
    user = request_graphql({"query": QUERY, "variables": {
        "login": USERNAME,
        "from": datetime.combine(start, datetime.min.time(), timezone.utc).isoformat().replace("+00:00", "Z"),
        "to": datetime.combine(end, datetime.max.time(), timezone.utc).isoformat().replace("+00:00", "Z"),
    }})
    stats = collect_stats(user, start, end)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "singularity-telemetry-dark.svg").write_text(svg_for(stats, DARK, "dark"), encoding="utf-8")
    (ASSETS / "singularity-telemetry-light.svg").write_text(svg_for(stats, LIGHT, "light"), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k not in ("monthly", "month_labels", "languages")}, indent=2))
    print("Generated dark and light telemetry SVGs.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
