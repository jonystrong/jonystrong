#!/usr/bin/env python3
"""Generate GitHub contribution statistics as compact light/dark SVG cards.

Usage:
    python scripts/generate_stats.py

Outputs:
    assets/stats-light.svg
    assets/stats-dark.svg

Data source priority:
    1. GitHub GraphQL API (uses GITHUB_TOKEN / GH_TOKEN when available)
    2. Public contribution API (no token required)
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("STATS_USERNAME", "jonystrong")
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

PUBLIC_API = "https://github-contributions-api.jogruber.de/v4/{user}?y=last"
GRAPHQL_API = "https://api.github.com/graphql"
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "SFMono-Regular,Consolas,Liberation Mono,Menlo,monospace"

# Background artwork: RX-78-2 head + Earth Federation emblem (embedded as data URIs
# so the SVG stays self-contained when GitHub serves it through its image proxy).
def _data_uri(name: str, mime: str = "image/png") -> str:
    path = ASSETS / name
    if not path.exists():
        return ""
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


GUNDAM_HEAD_URI_LIGHT = _data_uri("gundam-head.png")
GUNDAM_HEAD_URI_DARK = _data_uri("gundam-head-dark.png")
EFF_EMBLEM_URI = _data_uri("eff-emblem.png")

# Animations live inside the SVG, so they also run when GitHub serves the file as an <img>.
CSS = """
.curve { stroke-dasharray: 100; stroke-dashoffset: 100; animation: draw 1.7s cubic-bezier(.4,0,.2,1) .15s forwards; }
@keyframes draw { to { stroke-dashoffset: 0; } }
.area { opacity: 0; animation: fade 1.2s ease-out .7s forwards; }
@keyframes fade { to { opacity: 1; } }
.bar { transform-box: fill-box; transform-origin: bottom; animation: grow .75s cubic-bezier(.2,.85,.25,1) both; }
@keyframes grow { from { transform: scaleY(0); } to { transform: scaleY(1); } }
.dot { transform-box: fill-box; transform-origin: center; opacity: 0; animation: pop .5s cubic-bezier(.2,1.4,.4,1) both; }
@keyframes pop { from { transform: scale(0); opacity: 0; } to { transform: scale(1); opacity: 1; } }
.pulse { opacity: 0; transform-box: fill-box; transform-origin: center; animation: pulse 2.4s ease-out 1.7s infinite; }
@keyframes pulse { 0% { transform: scale(.5); opacity: .55; } 100% { transform: scale(2.8); opacity: 0; } }
.beacon { animation: blink 2.4s ease-in-out infinite; }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: .3; } }
.seg-fill { transform-box: fill-box; transform-origin: left center; animation: segLoad 1s cubic-bezier(.2,.85,.25,1) both; }
@keyframes segLoad { from { transform: scaleX(0); } to { transform: scaleX(1); } }
.seg-scan { animation: segScan 4.5s linear infinite; }
@keyframes segScan { 0% { transform: translateX(-640px); opacity: 0; } 12%, 88% { opacity: .5; } 100% { transform: translateX(640px); opacity: 0; } }
.gundam-bg { animation: gundamFloat 9s ease-in-out infinite; }
@keyframes gundamFloat { 0%, 100% { transform: translateY(0) rotate(0deg); } 50% { transform: translateY(-6px) rotate(1.5deg); } }
@media (prefers-reduced-motion: reduce) {
  .curve, .area, .bar, .dot, .pulse, .beacon,
  .gundam-bg, .seg-fill { animation: none !important; }
  .curve { stroke-dashoffset: 0; }
  .area, .dot { opacity: 1; }
  .pulse { opacity: 0; }
}
"""

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#d8dee4",
        "title": "#1f2328",
        "muted": "#656d76",
        "accent": "#0969da",
        "track": "#eaeef2",
        "bar": "#54aeff",
        "streak": "#bc4c00",
        "divider": "#eaeef2",
        "grid": "#d0d7de",
        "chip": "#f6f8fa",
        "bg1": "#f4f9ff",
        "bg2": "#dceaff",
        "panel": "#ffffff",
        "mecha": "#8fb8e8",
        "mecha_strong": "#2f6fbf",
        "seg1": "#2f6fbf",
        "seg2": "#1b8fd6",
        "seg3": "#177f9e",
        "seg_edge": "#0d3f7a",
        "seg_hi": "#d7ecff",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "title": "#e6edf3",
        "muted": "#8b949e",
        "accent": "#58a6ff",
        "track": "#21262d",
        "bar": "#1f6feb",
        "streak": "#f0883e",
        "divider": "#21262d",
        "grid": "#2d333b",
        "chip": "#161b22",
        "bg1": "#0d1c30",
        "bg2": "#0a1424",
        "panel": "#111c2e",
        "mecha": "#3d6ea8",
        "mecha_strong": "#5b9bd5",
        "seg1": "#4f9de8",
        "seg2": "#28b6e8",
        "seg3": "#1fd0b8",
        "seg_edge": "#0a2f5e",
        "seg_hi": "#eaf6ff",
    },
}


def esc(value: object) -> str:
    return html.escape(str(value))


def get_json(url: str, headers: dict | None = None) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "profile-stats-bot", **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def graphql(query: str, variables: dict, token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_API,
        data=payload,
        method="POST",
        headers={
            "User-Agent": "profile-stats-bot",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]


def fetch_contributions() -> list[dict]:
    """Return a list of {'date': 'YYYY-MM-DD', 'count': int} for the last year."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        query = """
        query ($login: String!) {
          user(login: $login) {
            contributionsCollection {
              contributionCalendar {
                weeks { contributionDays { date contributionCount } }
              }
            }
          }
        }
        """
        try:
            data = graphql(query, {"login": USERNAME}, token)
            weeks = data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            days = [
                {"date": day["date"], "count": day["contributionCount"]}
                for week in weeks
                for day in week["contributionDays"]
            ]
            if days:
                print("数据来源: GitHub GraphQL API")
                return days
        except Exception as exc:  # token may lack access; fall through
            print(f"GraphQL 获取失败，使用公开接口: {exc}", file=sys.stderr)

    data = get_json(PUBLIC_API.format(user=USERNAME))
    days = [
        {"date": day["date"], "count": day["count"]}
        for day in data["contributions"]
    ]
    print("数据来源: 公开贡献接口")
    return days


LANG_COLORS = {
    "TypeScript": "#3178c6",
    "Rust": "#dea584",
    "Python": "#3776ab",
    "JavaScript": "#f7df1e",
    "CSS": "#563d7c",
    "Dockerfile": "#2496ed",
    "HTML": "#e34c26",
    "Shell": "#89e051",
    "Go": "#00add8",
}


def fetch_languages() -> list[tuple[str, float]]:
    """Aggregate language byte counts across public repos into percentages."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {"User-Agent": "profile-stats-bot"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    totals: dict[str, int] = {}
    try:
        repos = get_json(
            f"https://api.github.com/users/{USERNAME}/repos?per_page=100", headers
        )
        for repo in repos:
            langs = get_json(repo["languages_url"], headers)
            for name, size in langs.items():
                totals[name] = totals.get(name, 0) + size
    except Exception as exc:
        print(f"语言数据获取失败，使用内置快照: {exc}", file=sys.stderr)

    if not totals:
        totals = {
            "TypeScript": 1259895,
            "Rust": 765609,
            "Python": 88705,
            "JavaScript": 59410,
            "CSS": 8983,
            "Dockerfile": 643,
        }
    grand = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    return [(name, round(size / grand * 100, 1)) for name, size in ranked[:6]]


def compute_stats(days: list[dict]) -> dict:
    counts = {
        dt.date.fromisoformat(item["date"]): int(item["count"])
        for item in days
    }
    today = dt.datetime.now(dt.timezone.utc).date()

    def streak_from(start: dt.date) -> int:
        streak = 0
        day = start
        while counts.get(day, 0) > 0:
            streak += 1
            day -= dt.timedelta(days=1)
        return streak

    current_streak = streak_from(today)
    if current_streak == 0:
        current_streak = streak_from(today - dt.timedelta(days=1))

    longest = 0
    running = 0
    for day in sorted(counts):
        if counts[day] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    last7_dates = [today - dt.timedelta(days=offset) for offset in range(6, -1, -1)]
    last7 = [
        {
            "date": day,
            "count": counts.get(day, 0),
            "label": "一二三四五六日"[day.weekday()],
        }
        for day in last7_dates
    ]

    months = []
    for offset in range(11, -1, -1):
        year, month = today.year, today.month - offset
        while month <= 0:
            month += 12
            year -= 1
        total = sum(
            value
            for day, value in counts.items()
            if day.year == year and day.month == month
        )
        months.append({"year": year, "month": month, "count": total})

    return {
        "today": counts.get(today, 0),
        "month": sum(
            value
            for day, value in counts.items()
            if day.year == today.year and day.month == today.month
        ),
        "current_streak": current_streak,
        "longest_streak": longest,
        "active_days": sum(1 for value in counts.values() if value > 0),
        "last7": last7,
        "months": months,
        "updated": today.isoformat(),
    }


def bars(
    x: float,
    y: float,
    values: list[int],
    labels: list[str],
    width: float,
    gap: float,
    height: float,
    theme: dict,
) -> str:
    peak = max(values) or 1
    pieces: list[str] = []
    for index, (value, label) in enumerate(zip(values, labels)):
        bx = x + index * (width + gap)
        pieces.append(
            f'<rect x="{bx:.1f}" y="{y}" width="{width}" height="{height}" '
            f'rx="3" fill="{theme["track"]}"/>'
        )
        if value > 0:
            bar_height = max(5, round(value / peak * height))
            fill = theme["accent"] if index == len(values) - 1 else theme["bar"]
            delay = 180 + index * 70
            pieces.append(
                f'<rect class="bar" style="animation-delay:{delay}ms" '
                f'x="{bx:.1f}" y="{y + height - bar_height}" width="{width}" '
                f'height="{bar_height}" rx="3" fill="{fill}"/>'
            )
        pieces.append(
            f'<text x="{bx + width / 2:.1f}" y="{y + height + 15}" text-anchor="middle" '
            f'font-size="10" fill="{theme["muted"]}" font-family="{FONT}">{esc(label)}</text>'
        )
    return "".join(pieces)


def line_chart(months: list[dict], theme: dict) -> str:
    """Smooth Catmull-Rom curve of the last 12 months' contributions."""
    left, right = 48.0, 656.0
    top, bottom = 232.0, 296.0
    values = [item["count"] for item in months]
    peak = max(values) or 1

    points = [
        (
            left + index * (right - left) / (len(values) - 1),
            bottom - (value / peak) * (bottom - top),
        )
        for index, value in enumerate(values)
    ]

    path = f"M {points[0][0]:.1f} {points[0][1]:.1f}"
    for index in range(len(points) - 1):
        p0 = points[index - 1] if index > 0 else points[index]
        p1 = points[index]
        p2 = points[index + 1]
        p3 = points[index + 2] if index + 2 < len(points) else p2
        c1x = p1[0] + (p2[0] - p0[0]) / 6
        c1y = max(top, min(bottom, p1[1] + (p2[1] - p0[1]) / 6))
        c2x = p2[0] - (p3[0] - p1[0]) / 6
        c2y = max(top, min(bottom, p2[1] - (p3[1] - p1[1]) / 6))
        path += (
            f" C {c1x:.1f} {c1y:.1f}, {c2x:.1f} {c2y:.1f}, {p2[0]:.1f} {p2[1]:.1f}"
        )
    area_path = f"{path} L {right:.1f} {bottom:.1f} L {left:.1f} {bottom:.1f} Z"

    pieces = [
        '<defs><linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{theme["accent"]}" stop-opacity="0.30"/>'
        f'<stop offset="100%" stop-color="{theme["accent"]}" stop-opacity="0"/>'
        "</linearGradient></defs>"
    ]
    for grid_y in (top, (top + bottom) / 2, bottom):
        pieces.append(
            f'<line x1="{left:.1f}" y1="{grid_y:.1f}" x2="{right:.1f}" y2="{grid_y:.1f}" '
            f'stroke="{theme["divider"]}" stroke-width="1" stroke-dasharray="3 4"/>'
        )
    pieces.append(
        f'<text x="40" y="{top + 3:.1f}" text-anchor="end" font-size="9" '
        f'fill="{theme["muted"]}" font-family="{FONT}">{peak}</text>'
    )
    pieces.append(
        f'<text x="40" y="{bottom + 3:.1f}" text-anchor="end" font-size="9" '
        f'fill="{theme["muted"]}" font-family="{FONT}">0</text>'
    )
    pieces.append(
        f'<path class="area" d="{area_path}" fill="url(#areaFill)"/>'
    )
    pieces.append(
        f'<path class="curve" pathLength="100" d="{path}" fill="none" '
        f'stroke="{theme["accent"]}" stroke-width="2.5" stroke-linecap="round" '
        f'stroke-linejoin="round" filter="url(#glow)"/>'
    )

    for index, ((px, py), item) in enumerate(zip(points, months)):
        pieces.append(
            f'<text x="{px:.1f}" y="313" text-anchor="middle" font-size="9" '
            f'fill="{theme["muted"]}" font-family="{FONT}">{item["month"]}</text>'
        )
        if item["count"] > 0:
            delay = 1200 + index * 90
            pieces.append(
                f'<circle class="dot" style="animation-delay:{delay}ms" cx="{px:.1f}" '
                f'cy="{py:.1f}" r="3.5" fill="{theme["accent"]}" '
                f'stroke="{theme["bg"]}" stroke-width="1.5"/>'
            )

    last_x, last_y = points[-1]
    pieces.append(
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3.5" '
        f'fill="{theme["accent"]}" stroke="{theme["bg"]}" stroke-width="1.5" '
        f'filter="url(#glow)"/>'
    )
    pieces.append(
        f'<circle class="pulse" cx="{last_x:.1f}" cy="{last_y:.1f}" r="5" '
        f'fill="none" stroke="{theme["accent"]}" stroke-width="1.5"/>'
    )
    return "".join(pieces)


TECHS = [
    ("TypeScript", "#3178C6"),
    ("Rust", "#DEA584"),
    ("Python", "#3776AB"),
    ("JavaScript", "#F7DF1E"),
    ("Next.js", "#8b949e"),
    ("Tailwind", "#06B6D4"),
    ("Docker", "#2496ED"),
    ("CesiumJS", "#66a3d2"),
]


def tech_stack(theme: dict, languages: list[tuple[str, float]]) -> str:
    """Render mecha-style armored proportion bar plus labelled chips."""
    pieces: list[str] = []
    bar_x, bar_y, bar_w, bar_h = 24.0, 356.0, 632.0, 26.0

    # Gradients + scan beam (kept local to this group).
    pieces.append("<defs>")
    for index, key in enumerate(("seg1", "seg2", "seg3")):
        pieces.append(
            f'<linearGradient id="segGrad{index}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{theme["seg_hi"]}" stop-opacity="0.9"/>'
            f'<stop offset="18%" stop-color="{theme[key]}"/>'
            f'<stop offset="100%" stop-color="{theme["seg_edge"]}"/>'
            "</linearGradient>"
        )
    pieces.append(
        '<linearGradient id="segBeam" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>'
        '<stop offset="50%" stop-color="#ffffff" stop-opacity="0.75"/>'
        '<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>'
        "</linearGradient>"
    )
    pieces.append(
        f'<clipPath id="segClip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}"/></clipPath>'
    )
    pieces.append("</defs>")

    # Armored outer frame with chamfered corners + measurement ticks.
    pieces.append(
        f'<path d="M {bar_x} {bar_y} L {bar_x + bar_w} {bar_y} '
        f'L {bar_x + bar_w} {bar_y + bar_h - 7} L {bar_x + bar_w - 7} {bar_y + bar_h} '
        f'L {bar_x} {bar_y + bar_h} Z" fill="{theme["track"]}" '
        f'stroke="{theme["seg_edge"]}" stroke-width="1"/>'
    )
    for tick in range(1, 10):
        tx = bar_x + bar_w * tick / 10
        pieces.append(
            f'<line x1="{tx:.1f}" y1="{bar_y + bar_h}" x2="{tx:.1f}" y2="{bar_y + bar_h + 4}" '
            f'stroke="{theme["mecha_strong"]}" stroke-width="1" opacity="0.7"/>'
        )

    cursor = bar_x
    for index, (name, pct) in enumerate(languages):
        seg = bar_w * pct / 100
        if seg <= 0:
            cursor += seg
            continue
        sw = seg - 2 if seg > 2 else seg
        x0 = cursor
        y0 = bar_y + 2
        hh = bar_h - 4
        cut = min(5.0, sw * 0.32)
        delay = 180 + index * 130
        # Chamfered armor plate with brushed-metal gradient and dark edge.
        shape = (
            f"M {x0:.1f} {y0:.1f} L {x0 + sw - cut:.1f} {y0:.1f} "
            f"L {x0 + sw:.1f} {y0 + cut:.1f} L {x0 + sw:.1f} {y0 + hh:.1f} "
            f"L {x0:.1f} {y0 + hh:.1f} Z"
        )
        pieces.append(
            f'<path class="seg-fill" style="animation-delay:{delay}ms" d="{shape}" '
            f'fill="url(#segGrad{index % 3})" stroke="{theme["seg_edge"]}" '
            f'stroke-width="0.8"><title>{esc(name)} {pct}%</title></path>'
        )
        # Top highlight strip + rivet dots for mechanical detail.
        pieces.append(
            f'<line x1="{x0 + 2:.1f}" y1="{y0 + 1.5:.1f}" x2="{x0 + sw - cut - 1:.1f}" '
            f'y2="{y0 + 1.5:.1f}" stroke="{theme["seg_hi"]}" stroke-width="1" opacity="0.6"/>'
        )
        if sw > 18:
            pieces.append(
                f'<circle cx="{x0 + 4:.1f}" cy="{y0 + hh - 3:.1f}" r="1.1" '
                f'fill="{theme["seg_edge"]}" opacity="0.65"/>'
            )
        if seg > 48:
            pieces.append(
                f'<text x="{cursor + seg / 2:.1f}" y="{bar_y + 18}" text-anchor="middle" '
                f'font-size="10" font-weight="700" fill="{theme["seg_hi"]}" '
                f'font-family="{MONO}">{pct:g}%</text>'
            )
        cursor += seg

    # Energy scan beam sweeping across the bar.
    pieces.append(
        f'<g clip-path="url(#segClip)"><rect class="seg-scan" x="0" y="{bar_y}" '
        f'width="90" height="{bar_h}" fill="url(#segBeam)"/></g>'
    )

    # Chamfered labels.
    x = 24.0
    y = 396.0
    height = 24.0
    gap = 10.0
    for name, pct in languages:
        label = f"{name} {pct:g}%"
        width = 22 + 6.0 * len(label)
        color = LANG_COLORS.get(name, theme["mecha_strong"])
        pieces.append(
            f'<path d="M {x:.1f} {y} L {x + width - 9:.1f} {y} L {x + width:.1f} {y + 9} '
            f'L {x + width:.1f} {y + height} L {x:.1f} {y + height} Z" '
            f'fill="{theme["chip"]}" stroke="{theme["seg_edge"]}" stroke-width="0.8"/>'
        )
        pieces.append(
            f'<rect x="{x + 7:.1f}" y="{y + height / 2 - 3:.1f}" width="7" height="7" rx="1" '
            f'fill="{color}" stroke="{theme["seg_edge"]}" stroke-width="0.5"/>'
        )
        pieces.append(
            f'<text x="{x + 19:.1f}" y="{y + 16}" font-size="10" fill="{theme["title"]}" '
            f'font-family="{MONO}">{esc(label)}</text>'
        )
        x += width + gap
    return "".join(pieces)


def render(theme_name: str, stats: dict, languages: list[tuple[str, float]]) -> str:
    theme = THEMES[theme_name]
    gundam_uri = GUNDAM_HEAD_URI_LIGHT if theme_name == "light" else GUNDAM_HEAD_URI_DARK
    day_values = [item["count"] for item in stats["last7"]]
    day_labels = [item["label"] for item in stats["last7"]]
    month_values = [item["count"] for item in stats["months"]]
    month_labels = [str(item["month"]) for item in stats["months"]]
    peak = max(month_values) or 1

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="680" height="448" viewBox="0 0 680 448" role="img" aria-label="GitHub contribution statistics for {esc(USERNAME)}">
  <title>@{esc(USERNAME)} 的贡献统计</title>
  <style type="text/css">{CSS}</style>
  <defs>
    <clipPath id="cardClip"><rect x="1" y="1" width="678" height="446" rx="16"/></clipPath>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="0.9" y2="1">
      <stop offset="0%" stop-color="{theme["bg1"]}"/>
      <stop offset="100%" stop-color="{theme["bg2"]}"/>
    </linearGradient>
    <pattern id="techGrid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="{theme["grid"]}" stroke-width="0.7" opacity="0.65"/>
    </pattern>
    <filter id="glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="3.2" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <linearGradient id="titleGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{theme["accent"]}"/>
      <stop offset="100%" stop-color="{theme["streak"]}"/>
    </linearGradient>
    <radialGradient id="chartGlow">
      <stop offset="0%" stop-color="{theme["accent"]}" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="{theme["accent"]}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="1" y="1" width="678" height="446" rx="16" fill="url(#bgGrad)" stroke="{theme["mecha_strong"]}" stroke-width="1.5"/>
  <g clip-path="url(#cardClip)">
    <rect x="1" y="1" width="678" height="446" fill="url(#techGrid)"/>
    <ellipse cx="352" cy="264" rx="310" ry="86" fill="url(#chartGlow)"/>
    <path d="M 1 1 L 92 1 L 1 92 Z" fill="{theme["mecha"]}" opacity="0.35"/>
    <path d="M 679 447 L 588 447 L 679 356 Z" fill="{theme["mecha"]}" opacity="0.35"/>
    <path d="M 679 1 L 610 1 L 679 70 Z" fill="{theme["mecha_strong"]}" opacity="0.22"/>
    <path d="M 1 447 L 70 447 L 1 378 Z" fill="{theme["mecha_strong"]}" opacity="0.22"/>
    {f'<image class="gundam-bg" href="{gundam_uri}" x="474" y="128" width="190" height="152" preserveAspectRatio="xMidYMid meet" opacity="{0.22 if theme_name == "light" else 0.26}"/>' if gundam_uri else ''}
    {f'<image href="{EFF_EMBLEM_URI}" x="62" y="218" width="78" height="87" preserveAspectRatio="xMidYMid meet" opacity="{0.22 if theme_name == "light" else 0.18}"/>' if EFF_EMBLEM_URI else ''}
  </g>
  <g stroke="{theme["mecha_strong"]}" fill="none" stroke-width="1.1" opacity="0.55">
    <path d="M 1 96 L 1 1 L 96 1"/>
    <path d="M 679 352 L 679 447 L 584 447"/>
    <path d="M 12 108 L 12 340"/>
    <path d="M 668 108 L 668 340"/>
    <path d="M 1 200 L 8 200 M 1 224 L 8 224 M 1 248 L 8 248 M 1 272 L 8 272"/>
    <path d="M 672 200 L 679 200 M 672 224 L 679 224 M 672 248 L 679 248 M 672 272 L 679 272"/>
  </g>
  <g fill="{theme["mecha_strong"]}" opacity="0.6">
    <path d="M 322 1 L 340 16 L 358 1 L 350 1 L 340 10 L 330 1 Z"/>
    <circle cx="340" cy="5" r="2.2"/>
  </g>
  <g stroke="{theme["accent"]}" stroke-width="1.4" opacity="0.6" fill="none">
    <path d="M 10 24 L 10 10 L 24 10"/>
    <path d="M 656 10 L 670 10 L 670 24"/>
    <path d="M 10 332 L 10 346 L 24 346"/>
    <path d="M 670 332 L 670 346 L 656 346"/>
  </g>
  <rect class="beacon" x="24" y="28" width="9" height="9" rx="2.5" fill="{theme["accent"]}" filter="url(#glow)"/>
  <text x="41" y="37" font-size="13" font-weight="700" letter-spacing="1.2" fill="url(#titleGrad)" font-family="{MONO}">CONTRIBUTION PULSE</text>
  <text x="656" y="37" text-anchor="end" font-size="11" fill="{theme["muted"]}" font-family="{MONO}">@{esc(USERNAME)} · LAST 12M</text>
  <line x1="24" y1="54" x2="656" y2="54" stroke="{theme["divider"]}"/>

  <text x="24" y="78" font-size="12" fill="{theme["muted"]}" font-family="{FONT}">今日提交</text>
  <text x="24" y="120" font-size="38" font-weight="700" fill="{theme["title"]}" font-family="{FONT}">{stats["today"]}<tspan font-size="14" font-weight="500" fill="{theme["muted"]}" dx="5">次</tspan></text>
  {bars(24, 136, day_values, day_labels, 16, 8, 24, theme)}

  <text x="240" y="78" font-size="12" fill="{theme["muted"]}" font-family="{FONT}">本月提交</text>
  <text x="240" y="120" font-size="38" font-weight="700" fill="{theme["title"]}" font-family="{FONT}">{stats["month"]}<tspan font-size="14" font-weight="500" fill="{theme["muted"]}" dx="5">次</tspan></text>
  {bars(240, 136, month_values, month_labels, 10, 5, 24, theme)}

  <text x="456" y="78" font-size="12" fill="{theme["muted"]}" font-family="{FONT}">连续提交</text>
  <text x="456" y="120" font-size="38" font-weight="700" fill="{theme["streak"]}" font-family="{FONT}">{stats["current_streak"]}<tspan font-size="14" font-weight="500" fill="{theme["muted"]}" dx="5">天</tspan></text>
  <text x="456" y="158" font-size="12" fill="{theme["muted"]}" font-family="{FONT}">最长连续 {stats["longest_streak"]} 天</text>
  <text x="456" y="180" font-size="12" fill="{theme["muted"]}" font-family="{FONT}">近一年活跃 {stats["active_days"]} 天</text>

  <line x1="24" y1="194" x2="656" y2="194" stroke="{theme["divider"]}"/>
  <text x="24" y="216" font-size="12" font-weight="600" fill="{theme["title"]}" font-family="{FONT}">近 12 个月提交趋势</text>
  <text x="656" y="216" text-anchor="end" font-size="10" fill="{theme["muted"]}" font-family="{FONT}">峰值 {peak} 次 / 月</text>
  {line_chart(stats["months"], theme)}

  <line x1="24" y1="328" x2="656" y2="328" stroke="{theme["mecha_strong"]}" opacity="0.5"/>
  <text x="24" y="346" font-size="11" font-weight="600" fill="{theme["title"]}" font-family="{MONO}">TECH STACK / 仓库技术栈占比</text>
  <text x="656" y="346" text-anchor="end" font-size="10" fill="{theme["muted"]}" font-family="{MONO}">{len(languages)} LANGS · AUTO SCANNED</text>
  {tech_stack(theme, languages)}
  <line x1="24" y1="424" x2="656" y2="424" stroke="{theme["mecha_strong"]}" opacity="0.5"/>
  <text x="24" y="442" font-size="10" fill="{theme["muted"]}" font-family="{FONT}">GitHub Actions 每日自动更新 · 数据截至 {stats["updated"]}</text>
  <circle class="beacon" cx="538" cy="438" r="2.5" fill="#2da44e"/>
  <text x="656" y="442" text-anchor="end" font-size="10" fill="{theme["muted"]}" font-family="{MONO}">DATA://PUBLIC · LIVE</text>
</svg>
'''
    return svg


def main() -> None:
    days = fetch_contributions()
    stats = compute_stats(days)
    languages = fetch_languages()
    for theme_name in ("light", "dark"):
        target = ASSETS / f"stats-{theme_name}.svg"
        target.write_text(render(theme_name, stats, languages), encoding="utf-8")
        print(f"已生成: {target}")
    print("技术栈占比: " + " · ".join(f"{name} {pct:g}%" for name, pct in languages))
    print(
        "统计: 今日 {today} 次 · 本月 {month} 次 · 当前连续 {current_streak} 天 · 最长 {longest_streak} 天".format(
            **stats
        )
    )


if __name__ == "__main__":
    main()
