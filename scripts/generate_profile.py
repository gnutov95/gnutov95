#!/usr/bin/env python3
"""Generate public profile statistics without third-party image services."""
import collections
import datetime as dt
import html
import json
import os
from pathlib import Path
import urllib.request
import urllib.error

USER = os.environ.get("PROFILE_USER", "gnutov95")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT = Path("assets/generated")
OUT.mkdir(parents=True, exist_ok=True)
API = "https://api.github.com"
TODAY = dt.datetime.now(dt.timezone.utc).date()

def api(path, payload=None):
    url = API + path
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-svg-generator"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    data = json.dumps(payload).encode() if payload is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if payload is not None or not TOKEN or e.code not in (401, 403, 404):
            raise
        headers.pop("Authorization", None)
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            return json.load(r)

def txt(x, y, value, size=16, color="#e6edf3", weight="normal"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{html.escape(str(value))}</text>'

def save(name, w, h, content):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" rx="14" fill="#0d1117"/><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="13" fill="none" stroke="#264253"/><g font-family="Arial,sans-serif">{content}</g></svg>'
    (OUT / name).write_text(svg, encoding="utf-8")

def repositories():
    result = []
    for page in range(1, 101):
        batch = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        result.extend(batch)
        if len(batch) < 100:
            break
    return result

def render_stats(repos):
    profile = api(f"/users/{USER}")
    numbers = [(len(repos), "Репозитории"), (sum(r["stargazers_count"] for r in repos), "Звёзды"), (profile["followers"], "Подписчики"), (sum(r["forks_count"] for r in repos), "Форки")]
    content = txt(24, 36, "Статистика GitHub", 20, "#22d3ee", "bold")
    for i, (n, label) in enumerate(numbers):
        x, y = 24 + (i % 2)*216, 79 + (i//2)*68
        content += txt(x, y, n, 29, "#67e8f9", "bold") + txt(x, y+23, label, 14)
    content += txt(24, 204, "Публичные данные · " + TODAY.isoformat(), 12, "#9bb6c9")
    save("stats.svg", 460, 220, content)

def render_languages(repos):
    totals = collections.Counter()
    for repo in repos:
        if not repo["fork"] and repo["size"] > 0:
            totals.update(api(f"/repos/{USER}/{repo['name']}/languages"))
    content = txt(24, 36, "Языки программирования", 20, "#22d3ee", "bold")
    if not totals:
        save("languages.svg", 460, 220, content + txt(24, 90, "Нет данных о языках"))
        return
    total = sum(totals.values())
    top = totals.most_common(5)
    rest = total - sum(n for _, n in top)
    if rest:
        top.append(("Другие", rest))
    colors = ["#22d3ee", "#a78bfa", "#fbbf24", "#34d399", "#fb923c", "#94a3b8"]
    x = 24
    for i, (lang, amount) in enumerate(top):
        width = 412*amount/total
        content += f'<rect x="{x:.2f}" y="57" width="{width:.2f}" height="12" fill="{colors[i]}"/>'
        x += width
        lx, ly = 24 + (i%2)*216, 100 + (i//2)*32
        content += f'<circle cx="{lx+5}" cy="{ly-5}" r="5" fill="{colors[i]}"/>' + txt(lx+16, ly, f"{lang} {100*amount/total:.1f}%", 13)
    content += txt(24, 204, "Доля байтов кода · без форков", 12, "#9bb6c9")
    save("languages.svg", 460, 220, content)

def render_activity():
    start = TODAY - dt.timedelta(days=29)
    query = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){contributionsCollection(from:$from,to:$to){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    source = "Вклады по дням"
    try:
        result = api("/graphql", {"query":query,"variables":{"login":USER,"from":start.isoformat()+"T00:00:00Z","to":TODAY.isoformat()+"T23:59:59Z"}})
        if result.get("errors"):
            raise RuntimeError("GraphQL returned errors")
        weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        counts = {d["date"]:d["contributionCount"] for w in weeks for d in w["contributionDays"]}
    except Exception as exc:
        print("Contribution calendar unavailable:", exc)
        source = "Публичные события GitHub по дням (не все вклады)"
        counts = collections.Counter()
        for page in range(1,4):
            events = api(f"/users/{USER}/events/public?per_page=100&page={page}")
            for event in events:
                counts[event["created_at"][:10]] += 1
            if len(events)<100 or events[-1]["created_at"][:10]<start.isoformat():
                break
        else:
            if events and events[-1]["created_at"][:10]>=start.isoformat():
                source += " · до 300 последних событий"
    days = [(start+dt.timedelta(days=i)).isoformat() for i in range(30)]
    vals = [counts.get(d,0) for d in days]
    peak = max(1,max(vals))
    content = txt(26,35,"Активность за 30 дней",22,"#22d3ee","bold") + txt(26,60,source,13,"#9bb6c9")
    for i, value in enumerate(vals):
        x = 28+i*30
        height = 150*value/peak
        content += f'<rect x="{x}" y="{223-height:.1f}" width="20" height="{max(2,height):.1f}" rx="3" fill="{ "#22d3ee" if value else "#263645"}"><title>{days[i]}: {value}</title></rect>'
    content += txt(28,248,days[0],13,"#9bb6c9") + txt(827,248,days[-1],13,"#9bb6c9") + txt(26,273,f"Всего: {sum(vals)} · максимум за день: {max(vals)}",14)
    save("activity.svg",960,290,content)

failed = []
try:
    repos = repositories()
    for task in (render_stats, render_languages):
        try:
            task(repos)
        except Exception as exc:
            failed.append(str(exc))
            print(task.__name__, exc)
except Exception as exc:
    failed.append(str(exc))
    print("repositories", exc)
try:
    render_activity()
except Exception as exc:
    failed.append(str(exc))
    print("activity", exc)
if failed:
    raise SystemExit(1)
