#!/usr/bin/env python3
"""Generate compact, executive GitHub stats strip & contribution snake SVGs.

Uses only the Python standard library so it runs inside GitHub Actions with zero installs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import urllib.request
from pathlib import Path

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    createdAt
    followers { totalCount }
    following { totalCount }
    repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        isFork
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_github_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "hariharan-profile-engine",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode())


def format_member_since(iso_date: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso_date.replace("Z", "+00:00")).strftime("%b %Y")
    except Exception:
        return "Jun 2024"


def aggregate_languages(repos: list[dict]) -> list[tuple[str, int]]:
    totals: dict[str, int] = {}
    for repo in repos:
        if repo.get("isFork"):
            continue
        for edge in (repo.get("languages") or {}).get("edges") or []:
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + int(edge["size"])
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


def build_stats_strip_svg(data: dict) -> str:
    user = data["data"]["user"]
    repo_nodes = user["repositories"].get("nodes", [])
    public_repos = int(user["repositories"].get("totalCount", len(repo_nodes)))
    stars = sum(int(r.get("stargazerCount", 0)) for r in repo_nodes)
    cc = user["contributionsCollection"]
    total_contribs = int(cc["contributionCalendar"].get("totalContributions", 0))
    commits = int(cc.get("totalCommitContributions", 0))
    member_since = format_member_since(user.get("createdAt", ""))

    langs = aggregate_languages(repo_nodes)[:4]
    total_bytes = sum(s for _, s in langs) or 1
    lang_colors = {
        "JavaScript": "#38bdf8",
        "CSS": "#818cf8",
        "HTML": "#34d399",
        "Python": "#2dd4bf",
        "TypeScript": "#60a5fa",
        "Java": "#f59e0b",
    }

    # Horizontal stacked language bar (width 1136)
    bar_x = 32
    bar_w = 1136
    cur_x = float(bar_x)
    segments = []
    legend = []
    for idx, (name, size) in enumerate(langs):
        pct = (size / total_bytes) * 100
        seg_w = max(8.0, (size / total_bytes) * bar_w)
        if idx == len(langs) - 1:
            seg_w = max(8.0, (bar_x + bar_w) - cur_x)
        color = lang_colors.get(name, "#64748b")
        segments.append(
            f'<rect x="{cur_x:.1f}" y="102" width="{seg_w:.1f}" height="8" rx="0" fill="{color}"/>'
        )
        lx = bar_x + idx * 175
        legend.append(
            f'<g transform="translate({lx}, 126)">'
            f'<circle cx="4" cy="-3.5" r="3.5" fill="{color}"/>'
            f'<text x="14" y="0" class="mono" font-size="11.5" fill="#cbd5e1">{html.escape(name)} '
            f'<tspan fill="#94a3b8">{pct:.1f}%</tspan></text></g>'
        )
        cur_x += seg_w

    updated_label = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 144" width="1200" height="144" role="img" aria-label="GitHub Stats Strip">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="50%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>
    <clipPath id="bar-clip"><rect x="{bar_x}" y="102" width="{bar_w}" height="8" rx="4"/></clipPath>
  </defs>
  <style>
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Inter', sans-serif; }}
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace; }}
  </style>

  <rect x="1" y="1" width="1198" height="142" rx="12" fill="url(#bg)" stroke="#334155" stroke-opacity="0.7" stroke-width="1"/>

  <!-- 5-column minimal stat row -->
  <g transform="translate(32, 26)">
    <text x="0" y="12" class="mono" font-size="10.5" letter-spacing="1.2" fill="#94a3b8">REPOSITORIES</text>
    <text x="0" y="48" class="sans" font-size="30" font-weight="800" fill="#f8fafc">{public_repos}</text>
  </g>
  <line x1="252" y1="28" x2="252" y2="76" stroke="#1e293b"/>

  <g transform="translate(284, 26)">
    <text x="0" y="12" class="mono" font-size="10.5" letter-spacing="1.2" fill="#94a3b8">CONTRIBUTIONS (1Y)</text>
    <text x="0" y="48" class="sans" font-size="30" font-weight="800" fill="#38bdf8">{total_contribs}</text>
  </g>
  <line x1="516" y1="28" x2="516" y2="76" stroke="#1e293b"/>

  <g transform="translate(548, 26)">
    <text x="0" y="12" class="mono" font-size="10.5" letter-spacing="1.2" fill="#94a3b8">COMMITS (1Y)</text>
    <text x="0" y="48" class="sans" font-size="30" font-weight="800" fill="#34d399">{commits}</text>
  </g>
  <line x1="744" y1="28" x2="744" y2="76" stroke="#1e293b"/>

  <g transform="translate(776, 26)">
    <text x="0" y="12" class="mono" font-size="10.5" letter-spacing="1.2" fill="#94a3b8">STARS EARNED</text>
    <text x="0" y="48" class="sans" font-size="30" font-weight="800" fill="#f8fafc">{stars}</text>
  </g>
  <line x1="966" y1="28" x2="966" y2="76" stroke="#1e293b"/>

  <g transform="translate(998, 26)">
    <text x="0" y="12" class="mono" font-size="10.5" letter-spacing="1.2" fill="#94a3b8">MEMBER SINCE</text>
    <text x="0" y="48" class="sans" font-size="26" font-weight="800" fill="#e2e8f0">{html.escape(member_since)}</text>
  </g>

  <!-- Compact stacked language bar -->
  <rect x="{bar_x}" y="102" width="{bar_w}" height="8" rx="4" fill="#1e293b"/>
  <g clip-path="url(#bar-clip)">{''.join(segments)}</g>

  {''.join(legend)}
  <text x="1168" y="126" text-anchor="end" class="mono" font-size="10" fill="#64748b">UPDATED {html.escape(updated_label.upper())}</text>
</svg>
"""


def build_snake_svg(data: dict) -> str:
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = cal.get("weeks", [])
    num_weeks = len(weeks)
    num_rows = 7

    grid_x = 42
    grid_y = 30
    cell = 16.8
    gap = 4.5
    step = cell + gap

    def cell_color(count: int) -> tuple[str, bool]:
        if count <= 0:
            return "#161b22", False
        if count == 1:
            return "#0c4a6e", True
        if count == 2:
            return "#0284c7", True
        if count <= 4:
            return "#38bdf8", True
        return "#34d399", True

    cells_svg = []
    month_labels = []
    last_month = ""
    for w_idx, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        if days:
            try:
                m_name = dt.datetime.strptime(days[0]["date"], "%Y-%m-%d").strftime("%b")
            except Exception:
                m_name = ""
            if m_name and m_name != last_month and w_idx < num_weeks - 1:
                month_labels.append(
                    f'<text x="{grid_x + w_idx * step:.1f}" y="18" class="mono" font-size="10" fill="#64748b">{m_name}</text>'
                )
                last_month = m_name
        for r_idx, day in enumerate(days):
            cnt = int(day.get("contributionCount", 0))
            col, active = cell_color(cnt)
            x = grid_x + w_idx * step
            y = grid_y + r_idx * step
            stroke = "" if active else ' stroke="#21262d" stroke-width="0.6"'
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="3.5" fill="{col}"{stroke}/>'
            )

    pts = []
    for r_idx in range(num_rows):
        y = grid_y + r_idx * step + cell / 2
        if r_idx % 2 == 0:
            pts.append((grid_x + cell / 2, y))
            pts.append((grid_x + (num_weeks - 1) * step + cell / 2, y))
        else:
            pts.append((grid_x + (num_weeks - 1) * step + cell / 2, y))
            pts.append((grid_x + cell / 2, y))
    path_d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f} " + " ".join(f"L {x:.1f} {y:.1f}" for x, y in pts[1:])

    seg_colors = [
        ("#ffffff", 7.4, 1.0),
        ("#bae6fd", 6.8, 0.92),
        ("#38bdf8", 6.2, 0.84),
        ("#0ea5e9", 5.6, 0.72),
        ("#34d399", 5.0, 0.56),
        ("#10b981", 4.2, 0.36),
        ("#059669", 3.4, 0.20),
    ]
    snake_segments = []
    for i, (color, radius, op) in enumerate(seg_colors):
        snake_segments.append(
            f'<circle r="{radius:.1f}" fill="{color}" opacity="{op:.2f}" filter="url(#sg)">'
            f'<animateMotion dur="26s" begin="-{i * 0.085:.3f}s" repeatCount="indefinite" path="{path_d}"/>'
            f'</circle>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 190" width="1200" height="190" role="img" aria-label="Animated Contribution Grid">
  <defs>
    <filter id="sg" x="-80%" y="-80%" width="260%" height="260%">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace; }}
  </style>
  <rect x="1" y="1" width="1198" height="188" rx="12" fill="#0d1117" stroke="#334155" stroke-opacity="0.7" stroke-width="1"/>
  {''.join(month_labels)}
  <text x="32" y="{grid_y + 1*step + 12:.1f}" text-anchor="end" class="mono" font-size="9.5" fill="#64748b">M</text>
  <text x="32" y="{grid_y + 3*step + 12:.1f}" text-anchor="end" class="mono" font-size="9.5" fill="#64748b">W</text>
  <text x="32" y="{grid_y + 5*step + 12:.1f}" text-anchor="end" class="mono" font-size="9.5" fill="#64748b">F</text>
  {''.join(cells_svg)}
  {''.join(reversed(snake_segments))}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", default=os.environ.get("GH_USERNAME", "Hariharan1882"))
    parser.add_argument("--input", help="Optional path to pre-fetched GraphQL JSON")
    parser.add_argument("--outdir", default="assets")
    args = parser.parse_args()

    if args.input:
        data = json.loads(Path(args.input).read_text())
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN or --input is required")
        data = fetch_github_data(args.username, token)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "stats-strip.svg").write_text(build_stats_strip_svg(data), encoding="utf-8")
    (outdir / "contribution-snake.svg").write_text(build_snake_svg(data), encoding="utf-8")
    print(f"Generated stats-strip.svg and contribution-snake.svg in {outdir}")


if __name__ == "__main__":
    main()
