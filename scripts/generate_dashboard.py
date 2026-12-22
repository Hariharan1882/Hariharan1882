#!/usr/bin/env python3
"""Generate animated Obsidian Crimson GitHub dashboard & contribution snake SVGs.

Uses only the Python standard library so it runs anywhere (including GitHub Actions)
with zero pip installs required.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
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
        pushedAt
        isFork
        defaultBranchRef {
          target {
            ... on Commit {
              history { totalCount }
            }
          }
        }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            color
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
        parsed = dt.datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        return parsed.strftime("%b %Y")
    except Exception:
        return "2024"


def aggregate_languages(repos: list[dict]) -> list[tuple[str, int, str]]:
    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    fallback_palette = ["#ff1e42", "#dc2626", "#ff1e42", "#ef4444", "#ea580c"]
    for repo in repos:
        if repo.get("isFork"):
            continue
        edges = (repo.get("languages") or {}).get("edges") or []
        for edge in edges:
            name = edge["node"]["name"]
            size = int(edge["size"])
            color = edge["node"].get("color") or fallback_palette[len(colors) % len(fallback_palette)]
            totals[name] = totals.get(name, 0) + size
            colors.setdefault(name, color)
    ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    return [(name, size, colors[name]) for name, size in ranked]


def aggregate_monthly(weeks: list[dict]) -> list[tuple[str, int]]:
    monthly: dict[str, int] = {}
    month_order: list[str] = []
    for week in weeks:
        for day in week.get("contributionDays", []):
            d = day.get("date", "")
            if len(d) < 7:
                continue
            ym = d[:7]
            if ym not in monthly:
                monthly[ym] = 0
                month_order.append(ym)
            monthly[ym] += int(day.get("contributionCount", 0))
    recent = month_order[-12:]
    out = []
    for ym in recent:
        try:
            label = dt.datetime.strptime(ym, "%Y-%m").strftime("%b")
        except Exception:
            label = ym[5:7]
        out.append((label, monthly[ym]))
    return out


def build_stats_svg(data: dict) -> str:
    user = data["data"]["user"]
    repos_info = user["repositories"]
    repo_nodes = repos_info.get("nodes", [])
    public_repos = int(repos_info.get("totalCount", len(repo_nodes)))
    stars = sum(int(r.get("stargazerCount", 0)) for r in repo_nodes)
    forks = sum(int(r.get("forkCount", 0)) for r in repo_nodes)
    followers = int((user.get("followers") or {}).get("totalCount", 0))
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    total_contribs = int(cal.get("totalContributions", 0))
    commits = int(cc.get("totalCommitContributions", 0))
    prs = int(cc.get("totalPullRequestContributions", 0))
    issues = int(cc.get("totalIssueContributions", 0))
    member_since = format_member_since(user.get("createdAt", ""))
    updated_label = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y")

    # Languages (top 5)
    langs = aggregate_languages(repo_nodes)
    total_bytes = sum(s for _, s, _ in langs) or 1
    top_langs = langs[:5]
    lang_palette_override = {
        "JavaScript": "#ff1e42",
        "TypeScript": "#ff4d6d",
        "CSS": "#b91c1c",
        "HTML": "#e5e7eb",
        "Python": "#dc2626",
        "Java": "#991b1b",
    }

    # Donut ring segments (r = 46, C = 289.03)
    radius = 46
    circumference = 2 * math.pi * radius
    donut_svg = []
    offset = 0.0
    for idx, (name, size, color) in enumerate(top_langs):
        c = lang_palette_override.get(name, color)
        frac = size / total_bytes
        dash = max(frac * circumference - 3, 2)
        donut_svg.append(
            f'<circle cx="106" cy="276" r="{radius}" fill="none" stroke="{html.escape(c)}" '
            f'stroke-width="13" stroke-dasharray="{dash:.2f} {circumference:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" stroke-linecap="round" '
            f'transform="rotate(-90 106 276)" opacity="0.95">'
            f'<animate attributeName="stroke-opacity" values="0.82;1;0.82" dur="{3.2 + idx * 0.4:.1f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )
        offset += frac * circumference

    lang_bars_svg = []
    for idx, (name, size, color) in enumerate(top_langs):
        c = lang_palette_override.get(name, color)
        pct = (size / total_bytes) * 100
        y = 236 + idx * 36
        bar_max = 265
        fill_w = max(8.0, (pct / 100.0) * bar_max)
        lang_bars_svg.append(
            f'<g transform="translate(205, {y})">'
            f'<circle cx="6" cy="0" r="4.5" fill="{html.escape(c)}"/>'
            f'<text x="18" y="4" class="sans" font-size="13.5" font-weight="600" fill="#e2e8f0">{html.escape(name)}</text>'
            f'<text x="332" y="4" text-anchor="end" class="mono" font-size="12.5" font-weight="700" fill="{html.escape(c)}">{pct:.1f}%</text>'
            f'<rect x="18" y="12" width="314" height="6" rx="3" fill="#2c1318"/>'
            f'<rect x="18" y="12" width="{fill_w * 314 / bar_max:.1f}" height="6" rx="3" fill="{html.escape(c)}">'
            f'<animate attributeName="opacity" values="0.85;1;0.85" dur="{2.8 + idx * 0.3:.1f}s" repeatCount="indefinite"/>'
            f'</rect></g>'
        )

    # Monthly activity bars
    monthly = aggregate_monthly(cal.get("weeks", []))
    max_m = max((v for _, v in monthly), default=1) or 1
    bars_svg = []
    chart_x = 642
    chart_y = 316
    chart_h = 74
    bar_w = 28
    gap = 15
    for idx, (label, val) in enumerate(monthly):
        x = chart_x + idx * (bar_w + gap)
        h = max(8.0, (val / max_m) * chart_h) if val > 0 else 6.0
        fill = "url(#bar-peak)" if val == max_m and val > 0 else ("url(#bar-active)" if val > 0 else "#2c1318")
        glow_attr = ' filter="url(#gf)"' if val > 0 else ""
        bars_svg.append(
            f'<g>'
            f'<rect x="{x}" y="{chart_y - h:.1f}" width="{bar_w}" height="{h:.1f}" rx="6" fill="{fill}"{glow_attr}>'
            f'<animate attributeName="opacity" values="0.84;1;0.84" dur="{2.4 + (idx % 4) * 0.35:.2f}s" repeatCount="indefinite"/>'
            f'</rect>'
            + (f'<text x="{x + bar_w/2:.1f}" y="{chart_y - h - 8:.1f}" text-anchor="middle" class="mono" font-size="11" font-weight="700" fill="#fecdd3">{val}</text>' if val > 0 else "")
            + f'<text x="{x + bar_w/2:.1f}" y="{chart_y + 19}" text-anchor="middle" class="mono" font-size="10.5" fill="#9f7279">{html.escape(label)}</text>'
            f'</g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 384" width="1200" height="384" role="img" aria-label="Live GitHub Analytics Dashboard">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070406"/>
      <stop offset="50%" stop-color="#13070a"/>
      <stop offset="100%" stop-color="#090406"/>
    </linearGradient>
    <linearGradient id="tile" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1a0b0f"/>
      <stop offset="100%" stop-color="#0e0609"/>
    </linearGradient>
    <linearGradient id="border-g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="#e11d48" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#ff1e42" stop-opacity="0.55"/>
    </linearGradient>
    <linearGradient id="bar-active" x1="0%" y1="100%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="#991b1b"/>
      <stop offset="100%" stop-color="#ff1e42"/>
    </linearGradient>
    <linearGradient id="bar-peak" x1="0%" y1="100%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="#e11d48"/>
      <stop offset="100%" stop-color="#ff4d6d"/>
    </linearGradient>
    <filter id="gf" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="2.4" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .sans {{ font-family: 'Segoe UI', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; }}
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace; }}
    @keyframes pulse {{ 0%,100%{{opacity:1;transform:scale(1)}} 50%{{opacity:0.45;transform:scale(1.4)}} }}
    .lp {{ animation: pulse 2s ease-in-out infinite; transform-origin: 968px 34px; }}
  </style>

  <rect x="1" y="1" width="1198" height="382" rx="20" fill="url(#bg)" stroke="url(#border-g)" stroke-width="1.3"/>

  <!-- Header Bar -->
  <text x="28" y="39" class="mono" font-size="13" font-weight="700" letter-spacing="1.8" fill="#ff3b5c">LIVE GITHUB ANALYTICS DASHBOARD</text>
  <text x="342" y="39" class="mono" font-size="11.5" fill="#9f7279">•  UPDATED {html.escape(updated_label.upper())}</text>
  <rect x="952" y="21" width="220" height="26" rx="13" fill="#3b0a12" fill-opacity="0.34" stroke="#ef4444" stroke-opacity="0.5"/>
  <circle class="lp" cx="968" cy="34" r="3.6" fill="#ff4d6d" filter="url(#gf)"/>
  <text x="980" y="38" class="mono" font-size="10.5" font-weight="700" letter-spacing="0.9" fill="#fda4af">AUTO-UPDATED DAILY</text>

  <!-- KPI Row (4 tiles) -->
  <g transform="translate(28, 62)">
    <!-- Tile 1 -->
    <rect x="0" y="0" width="272" height="84" rx="14" fill="url(#tile)" stroke="#ff1e42" stroke-opacity="0.34"/>
    <rect x="18" y="0" width="76" height="3" rx="1.5" fill="#ff1e42"/>
    <text x="18" y="28" class="mono" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#bda3a7">PUBLIC REPOS</text>
    <text x="18" y="64" class="sans" font-size="34" font-weight="800" fill="#ffffff">{public_repos}</text>
    <text x="254" y="63" text-anchor="end" class="mono" font-size="12" font-weight="600" fill="#ff3b5c">★ {stars}  •  ⑂ {forks}</text>

    <!-- Tile 2 -->
    <g transform="translate(290, 0)">
      <rect x="0" y="0" width="272" height="84" rx="14" fill="url(#tile)" stroke="#dc2626" stroke-opacity="0.34"/>
      <rect x="18" y="0" width="76" height="3" rx="1.5" fill="#dc2626"/>
      <text x="18" y="28" class="mono" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#bda3a7">CONTRIBUTIONS (1Y)</text>
      <text x="18" y="64" class="sans" font-size="34" font-weight="800" fill="#fff1f2">{total_contribs}</text>
      <text x="254" y="63" text-anchor="end" class="mono" font-size="12" font-weight="600" fill="#fecdd3">Active Grid</text>
    </g>

    <!-- Tile 3 -->
    <g transform="translate(580, 0)">
      <rect x="0" y="0" width="272" height="84" rx="14" fill="url(#tile)" stroke="#ef4444" stroke-opacity="0.34"/>
      <rect x="18" y="0" width="76" height="3" rx="1.5" fill="#ef4444"/>
      <text x="18" y="28" class="mono" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#bda3a7">COMMITS / PRs / ISSUES</text>
      <text x="18" y="64" class="sans" font-size="34" font-weight="800" fill="#fff1f2">{commits} <tspan font-size="20" fill="#9f7279">/</tspan> {prs} <tspan font-size="20" fill="#9f7279">/</tspan> {issues}</text>
    </g>

    <!-- Tile 4 -->
    <g transform="translate(870, 0)">
      <rect x="0" y="0" width="272" height="84" rx="14" fill="url(#tile)" stroke="#ff4d6d" stroke-opacity="0.34"/>
      <rect x="18" y="0" width="76" height="3" rx="1.5" fill="#ff4d6d"/>
      <text x="18" y="28" class="mono" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#bda3a7">MEMBER SINCE</text>
      <text x="18" y="64" class="sans" font-size="30" font-weight="800" fill="#fff1f2">{html.escape(member_since)}</text>
      <text x="254" y="63" text-anchor="end" class="mono" font-size="12" font-weight="600" fill="#fda4af">{followers} followers</text>
    </g>
  </g>

  <!-- Bottom Left: Language Distribution -->
  <rect x="28" y="164" width="560" height="196" rx="16" fill="url(#tile)" stroke="#471c25" stroke-opacity="0.6"/>
  <text x="50" y="194" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#bda3a7">LANGUAGE DISTRIBUTION</text>
  <line x1="50" y1="206" x2="564" y2="206" stroke="#2c1318" stroke-width="1"/>
  <circle cx="106" cy="276" r="{radius}" fill="none" stroke="#2c1318" stroke-width="13"/>
  {''.join(donut_svg)}
  <text x="106" y="274" text-anchor="middle" class="sans" font-size="19" font-weight="800" fill="#f8fafc">{len(langs)}</text>
  <text x="106" y="290" text-anchor="middle" class="mono" font-size="9.5" fill="#bda3a7">LANGS</text>
  {''.join(lang_bars_svg)}

  <!-- Bottom Right: Monthly Activity Pulse -->
  <rect x="612" y="164" width="560" height="196" rx="16" fill="url(#tile)" stroke="#471c25" stroke-opacity="0.6"/>
  <text x="636" y="194" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#bda3a7">MONTHLY CONTRIBUTION PULSE</text>
  <text x="1148" y="194" text-anchor="end" class="mono" font-size="10.5" font-weight="600" fill="#ff3b5c">LAST 12 MONTHS</text>
  <line x1="636" y1="206" x2="1148" y2="206" stroke="#2c1318" stroke-width="1"/>
  <line x1="636" y1="316" x2="1148" y2="316" stroke="#471c25" stroke-opacity="0.6" stroke-width="1"/>
  {''.join(bars_svg)}
</svg>
"""


def build_snake_svg(data: dict) -> str:
    user = data["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal.get("weeks", [])
    total_contribs = int(cal.get("totalContributions", 0))

    # Layout constants for 53x7 grid inside 1200x246
    grid_x = 58
    grid_y = 66
    cell = 16.5
    gap = 4.2
    step = cell + gap
    num_weeks = len(weeks)
    num_rows = 7

    # Color scale: Jet Black -> Blood Maroon -> Deep Ruby -> Crimson -> Blazing Scarlet
    def cell_color(count: int) -> tuple[str, bool]:
        if count <= 0:
            return "#140b0e", False
        if count == 1:
            return "#7f1d1d", True
        if count == 2:
            return "#dc2626", True
        if count <= 4:
            return "#ff1e42", True
        return "#ff6b81", True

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
                    f'<text x="{grid_x + w_idx * step:.1f}" y="{grid_y - 12}" class="mono" font-size="10.5" fill="#9f7279">{m_name}</text>'
                )
                last_month = m_name
        for r_idx, day in enumerate(days):
            cnt = int(day.get("contributionCount", 0))
            col, active = cell_color(cnt)
            x = grid_x + w_idx * step
            y = grid_y + r_idx * step
            if active:
                cells_svg.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="4" '
                    f'fill="{col}" filter="url(#cglow)">'
                    f'<animate attributeName="opacity" values="0.76;1;0.76" dur="{2.2 + ((w_idx + r_idx) % 5) * 0.4:.2f}s" repeatCount="indefinite"/>'
                    f'</rect>'
                )
            else:
                cells_svg.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="4" '
                    f'fill="{col}" stroke="#2b1218" stroke-opacity="0.65" stroke-width="0.7"/>'
                )

    # Smooth serpentine path across the grid for our animated glowing cyber-snake!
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

    # Multi-segment neon trail snake: White-hot head -> Scarlet -> Crimson -> Blood Ruby -> Ember
    snake_segments = []
    seg_colors = [
        ("#ffffff", 8.0, 1.0),
        ("#fda4af", 7.4, 0.96),
        ("#ff4d6d", 6.8, 0.90),
        ("#ff1e42", 6.2, 0.82),
        ("#ef4444", 5.6, 0.72),
        ("#dc2626", 5.0, 0.60),
        ("#b91c1c", 4.4, 0.48),
        ("#991b1b", 3.8, 0.34),
        ("#7f1d1d", 3.2, 0.22),
    ]
    dur_s = 28.0
    for i, (color, radius, op) in enumerate(seg_colors):
        delay = i * 0.085
        snake_segments.append(
            f'<circle r="{radius:.1f}" fill="{color}" opacity="{op:.2f}" filter="url(#sglow)">'
            f'<animateMotion dur="{dur_s:.1f}s" begin="-{delay:.3f}s" repeatCount="indefinite" path="{path_d}"/>'
            f'</circle>'
        )

    day_labels = [
        (1, "Mon"),
        (3, "Wed"),
        (5, "Fri"),
    ]
    days_svg = "".join(
        f'<text x="{grid_x - 10}" y="{grid_y + r * step + 12:.1f}" text-anchor="end" class="mono" font-size="10" fill="#9f7279">{lbl}</text>'
        for r, lbl in day_labels
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 246" width="1200" height="246" role="img" aria-label="Animated Contribution Grid &amp; Cyber Snake">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070406"/>
      <stop offset="100%" stop-color="#0c0508"/>
    </linearGradient>
    <linearGradient id="border-g" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="#dc2626" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#ff1e42" stop-opacity="0.55"/>
    </linearGradient>
    <filter id="cglow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.0" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <filter id="sglow" x="-80%" y="-80%" width="260%" height="260%">
      <feGaussianBlur stdDeviation="3.2" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace; }}
    .sans {{ font-family: 'Segoe UI', 'Inter', -apple-system, sans-serif; }}
  </style>

  <rect x="1" y="1" width="1198" height="244" rx="20" fill="url(#bg)" stroke="url(#border-g)" stroke-width="1.3"/>

  <!-- Header -->
  <text x="28" y="34" class="mono" font-size="12.5" font-weight="700" letter-spacing="1.6" fill="#fda4af">CONTRIBUTION SNAKE  //  52-WEEK ACTIVITY GRID</text>
  <rect x="960" y="18" width="212" height="24" rx="12" fill="#260a10" stroke="#e11d48" stroke-opacity="0.45"/>
  <text x="1066" y="34" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="#fff1f2">{total_contribs} CONTRIBUTIONS (1Y)</text>

  <!-- Grid -->
  {''.join(month_labels)}
  {days_svg}
  {''.join(cells_svg)}

  <!-- Subtle glowing snake track -->
  <path d="{path_d}" fill="none" stroke="#ff1e42" stroke-opacity="0.06" stroke-width="1.5"/>

  <!-- Animated Cyber Snake -->
  {''.join(reversed(snake_segments))}

  <!-- Legend -->
  <g transform="translate(972, 222)">
    <text x="0" y="9" class="mono" font-size="10" fill="#9f7279">LESS</text>
    <rect x="34" y="0" width="12" height="12" rx="3" fill="#140b0e" stroke="#2b1218"/>
    <rect x="51" y="0" width="12" height="12" rx="3" fill="#7f1d1d"/>
    <rect x="68" y="0" width="12" height="12" rx="3" fill="#dc2626"/>
    <rect x="85" y="0" width="12" height="12" rx="3" fill="#ff1e42"/>
    <rect x="102" y="0" width="12" height="12" rx="3" fill="#ff6b81"/>
    <text x="122" y="9" class="mono" font-size="10" fill="#9f7279">MORE</text>
  </g>
  <text x="28" y="231" class="mono" font-size="10.5" fill="#9f7279">POWERED BY GITHUB GRAPHQL API  •  OBSIDIAN CRIMSON EDITION</text>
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
    (outdir / "stats-dashboard.svg").write_text(build_stats_svg(data), encoding="utf-8")
    (outdir / "contribution-snake.svg").write_text(build_snake_svg(data), encoding="utf-8")
    print(f"Generated stats-dashboard.svg and contribution-snake.svg in {outdir}")


if __name__ == "__main__":
    main()
