"""
[INPUT]: 读取 GitHub 公开仓库、Action 导出的近期更新项目、近 60 天的知识库 RSS 和本地统计图。
[OUTPUT]: 生成四语提交习惯、里程碑、语言分布图、代码星图和近期更新项目表，替换四份 README 中标记的内容。
[POS]: 主页工作流的数据渲染步骤。保留标记外的人工编辑。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from html import escape
import json
from math import cos, sin, tau
from random import Random
from pathlib import Path
import subprocess
import unicodedata
from urllib.parse import urlsplit
from urllib.request import urlopen
import xml.etree.ElementTree as ET

def recent_projects(repos, limit=9):
    """按最近推送时间取公开仓库，排除个人主页仓库本身。"""
    return sorted((r for r in repos.values() if r["name"] != "01Petard"),
                  key=lambda r: (r["pushed_at"], r["name"]), reverse=True)[:limit]


def language_card(kind, counts):
    total = sum(counts.values())
    if not total:
        raise ValueError("没有可分类的语言数据")
    rows = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:6]
    rest = total - sum(value for _, value in rows)
    if rest:
        rows.append(("Other", rest))
    colors = {"Java": "#f29849", "Vue": "#20b694", "HTML": "#f16469",
              "TypeScript": "#488ae8", "JavaScript": "#ebbe36", "Shell": "#92c454",
              "Python": "#56b9d2", "Swift": "#fb8453", "Other": "#98a4bb"}
    repo = kind == "Repo"
    labels = {
        "": (("Languages by repository", "repositories", "Public, non-fork repositories"),
             ("Languages by commit", "commits", "Public contributions by repo language"), "Other", "ALL TIME", " languages"),
        ".zh-CN": (("按仓库统计语言", "个仓库", "公开仓库，不含 Fork"),
                   ("按提交统计语言", "次提交", "按仓库主语言归类公开提交"), "其他", "全部时间", " 种语言"),
        ".zh-Hant": (("依儲存庫統計語言", "個儲存庫", "公開儲存庫，不含 Fork"),
                     ("依提交統計語言", "次提交", "依儲存庫主要語言分類公開提交"), "其他", "全部時間", " 種語言"),
        ".ja": (("リポジトリ別の言語", "リポジトリ", "公開リポジトリ（フォークを除く）"),
                ("コミット別の言語", "コミット", "公開コミットをリポジトリの主言語で分類"), "その他", "全期間", " 言語"),
    }
    icon = ('M3 18V5Q3 2 6 2H20V17H6Q3 17 3 20T6 22H20V17 M8 6V12'
            if repo else 'M2 12H7M17 12H22M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12')
    for theme, bg, ink, muted, line, accent in [
        ("github", "#ffffff", "#18233b", "#556681", "#e3e8f1", "#6053cb"),
        ("github_dark", "#101720", "#f0f5ff", "#a1b0c6", "#2b3648", "#aea1ff"),
    ]:
        for suffix, (by_repo, by_commit, other, period, language_unit) in labels.items():
            title, unit, scope = by_repo if repo else by_commit
            svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="480" height="298" viewBox="0 0 480 298">
<title>{title} · {total:,} {unit}</title>
<rect x="1" y="1" width="478" height="296" rx="17" fill="{bg}" stroke="{line}" stroke-width="1.5"/>
<g font-family="Arial, sans-serif" fill="{ink}" style="font-variant-numeric:tabular-nums">
<path d="{icon}" transform="translate(20 17)" stroke="{accent}" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="2"/>
<text x="55" y="36" font-size="21" font-weight="bold">{title}</text>
<text x="458" y="35" text-anchor="end" fill="{accent}" font-size="13" font-weight="bold">{period}</text>
<path d="M20 54H460M20 252H460" stroke="{line}"/>
<circle cx="108" cy="154" r="87" stroke="{line}" fill="none" stroke-dasharray="1 5"/>
<text x="108" y="154" text-anchor="middle" font-size="30" font-weight="bold">{total:,}</text>
<text x="108" y="175" text-anchor="middle" font-size="14" fill="{muted}">{unit}</text>''']
            offset = 0
            for index, (language, value) in enumerate(rows):
                percent = value * 100 / total
                color = colors.get(language, ["#8976ed", "#cf76c2", "#4aabc3"][index % 3])
                y = 158 + (index - (len(rows)-1)/2)*26
                arc = percent - min(.65, percent/5)
                svg.append(f'''<circle cx="108" cy="154" r="71" fill="none" stroke="{color}" stroke-width="19" pathLength="100" stroke-dasharray="{arc:.5f} 100" stroke-dashoffset="{-offset:.5f}" transform="rotate(-90 108 154)"/>
<g transform="translate(216 {y})" font-size="15">
<rect y="-10" width="10" height="10" rx="3" fill="{color}"/>
<text x="18">{other if language == "Other" else escape(language)}</text>
<text x="172" text-anchor="end" fill="{muted}">{value:,}</text>
<text x="242" text-anchor="end" font-weight="bold">{percent:.1f}%</text>
</g>''')
                offset += percent
            svg.append(f'''<text x="21" y="279" font-size="14" fill="{muted}">{scope}</text>
<text x="458" y="279" text-anchor="end" font-size="14" fill="{accent}" font-weight="bold">{len(counts)}{language_unit}</text>
</g></svg>''')
            Path(f"github-metrics/{kind}-{theme}{suffix}.svg").write_text("\n".join(svg)+"\n")


def commit_languages():
    # GitHub 每次最多查询一年；只汇总公开仓库中有主语言的提交。
    years = json.loads(subprocess.check_output([
        "gh", "api", "graphql", "-f", 'query={user(login:"01Petard"){contributionsCollection{contributionYears}}}',
        "--jq", ".data.user.contributionsCollection.contributionYears"
    ]))
    counts = Counter()
    for year in years:
        query = """query($from:DateTime!, $to:DateTime!) {
          user(login:"01Petard") {
            contributionsCollection(from:$from, to:$to) {
              commitContributionsByRepository(maxRepositories:100) {
                repository {isPrivate primaryLanguage {name}}
                contributions {totalCount}
              }
            }
          }
        }"""
        groups = json.loads(subprocess.check_output([
            "gh", "api", "graphql", "-f", "query="+query, "-f", f"from={year}-01-01T00:00:00Z",
            "-f", f"to={year}-12-31T23:59:59Z", "--jq",
            ".data.user.contributionsCollection.commitContributionsByRepository"
        ]))
        for group in groups:
            repo = group["repository"]
            if repo and not repo["isPrivate"] and repo["primaryLanguage"]:
                counts[repo["primaryLanguage"]["name"]] += group["contributions"]["totalCount"]
    return counts


def habits(repos):
    """按东八区统计近 30 个自然日的公开提交，个人里程碑只使用公开数据。"""
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    start = today - timedelta(days=29)
    hours, weekdays = [0] * 24, [0] * 7
    seen = set()
    # 搜索接口最多返回 1000 条。先按 UTC 扩大一天，再按本地日期过滤。
    query = f"author:01Petard is:public author-date:{start - timedelta(days=1)}..{today}"
    for page in range(1, 11):
        result = json.loads(subprocess.check_output([
            "gh", "api", "--method", "GET", "search/commits", "-f", f"q={query}",
            "-f", "sort=author-date", "-f", "per_page=100", "-f", f"page={page}"
        ], timeout=25))
        if result["incomplete_results"] or result["total_count"] > 1000:
            raise ValueError("提交搜索结果不完整")
        for item in result["items"]:
            date = datetime.fromisoformat(item["commit"]["author"]["date"]).astimezone(zone)
            if start <= date.date() <= today and item["sha"] not in seen:
                seen.add(item["sha"])
                hours[date.hour] += 1
                weekdays[date.weekday()] += 1
        if page * 100 >= result["total_count"]:
            break

    user = json.loads(subprocess.check_output([
        "gh", "api", "graphql", "--jq", ".data.user", "-f",
        'query={user(login:"01Petard"){createdAt contributionsCollection{contributionCalendar{weeks{contributionDays{contributionCount}}}}}}'
    ], timeout=25))
    streak = best = 0
    for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in week["contributionDays"]:
            streak = streak + 1 if day["contributionCount"] else 0
            best = max(streak, best)
    metrics = [user["createdAt"][:4], len(repos), len({r["language"] for r in repos.values() if r["language"]}),
               sum(r["stargazers_count"] for r in repos.values()), best]
    labels = {
        "": ("Public commits", "30 days", "Mon Tue Wed Thu Fri Sat Sun", "Joined|Public repos|Languages|Stars|Best streak · 1y"),
        ".zh-CN": ("公开提交", "近 30 天", "一 二 三 四 五 六 日", "加入年份|公开仓库|编程语言|获得星标|近一年最长连续贡献天数"),
        ".zh-Hant": ("公開提交", "近 30 天", "一 二 三 四 五 六 日", "加入年份|公開儲存庫|程式語言|獲得星標|近一年最長連續貢獻天數"),
        ".ja": ("公開コミット", "直近30日", "月 火 水 木 金 土 日", "参加年|公開リポジトリ|言語|スター|年間最長連続貢献日数"),
    }
    for suffix, (title, period, days, legends) in labels.items():
        svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 244" width="840" height="244">
<style>text{{font:14px Arial,sans-serif;fill:#53647b}}.big{{font-size:20px;font-weight:bold;fill:#17233d}}@media(prefers-color-scheme:dark){{text{{fill:#aebed3}}.big{{fill:#eef5ff}}}}</style>
<rect x="1" y="1" width="838" height="242" rx="15" fill="none" stroke="#8999af" stroke-opacity=".4"/>
<text x="24" y="34" class="big">{title} · {len(seen)}</text>
<text x="815" y="33" text-anchor="end">{period} · UTC+8</text>
<path d="M20 160H820M522 55V142" stroke="#8999af" stroke-opacity=".4"/>''']
        for values, left, step, color in [(hours, 33, 20, "#8274ec"), (weekdays, 555, 40, "#18b59e")]:
            for i, value in enumerate(values):
                x = left + i * step
                height = round(61 * value / (max(values) or 1))
                label = days.split()[i] if values is weekdays else (f"{i:02d}" if i % 3 == 0 else "")
                svg.append(f'<rect x="{x-step*.32}" y="{120-height}" width="{step*.64}" height="{height}" rx="3" fill="{color}"/>')
                if label:
                    svg.append(f'<text x="{x}" y="142" text-anchor="middle">{label}</text>')
                if value:
                    svg.append(f'<text x="{x}" y="{114-height}" text-anchor="middle" style="font-size:11px">{value}</text>')
        for x, number, label in zip([78, 226, 373, 520, 721], metrics, legends.split("|")):
            svg.append(f'<g text-anchor="middle"><text x="{x}" y="195" class="big">{number}</text><text x="{x}" y="220">{label}</text></g>')
        Path(f"github-metrics/habits{suffix}.svg").write_text("\n".join(svg + ["</svg>"]))


def galaxy(repos, featured):
    languages = {r["language"] for r in repos.values() if r["language"]}
    # 固定星尘分布，避免定时任务生成无意义的图片差异。
    rng = Random(17)
    squash = 84 / 220
    dust = [[] for _ in range(4)]
    for i in range(2450):
        r = rng.random() ** 1.45
        a = 4.8*r + (i % 3)*tau/3 + rng.gauss(0, .23)
        x = 220*r*cos(a) + rng.gauss(0, 6)
        # 在圆形坐标系生成，再整体压扁为 84/220 的椭圆，使旋转时轮廓恒定。
        y = 220*r*sin(a) + rng.gauss(0, 6 / squash)
        dust[i % 4].append(f"M{x:.1f} {y:.1f}h.1")
    stars = []
    for i, repo in enumerate(sorted(repos.values(), key=lambda r: r["id"])):
        r = .16 + .84 * (i+.5)/len(repos)
        a = 4.8*r + (i % 3)*tau/3 + rng.gauss(0, .18)
        # 描边宽度用 em（根字号 1vw），粒子随图片等比缩放且不被压扁变形。
        width = (7.2 if repo["name"] in featured else 3.6) / 9
        stars.append(f'<path stroke-width="{width:.4f}em" d="M{220*r*cos(a):.1f} {220*r*sin(a):.1f}h.1">'
                     f'<title>{escape(repo["name"])}</title></path>')
    for suffix, bg, ink, accent, grid in [
        ("", "#f7fafc", "#10243a", "#007d80", "#d6e1ea"),
        ("-dark", "#080f18", "#ecf6ff", "#55e5d0", "#213041"),
    ]:
        arms = "".join(f'<path stroke-width="{width / 9:.4f}em" opacity="{opacity}" d="{"".join(points)}"/>'
                       for points, width, opacity in zip(dust, [1, 1.4, 2, 2.4], [.35, .55, .75, .9]))
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="240" viewBox="0 0 900 240" style="font-size:1vw">
<title>GitGalaxy · 01Petard</title>
<defs>
  <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="{grid}" stroke-width=".8"/></pattern>
  <linearGradient id="fade"><stop offset=".32" stop-color="{bg}"/><stop offset=".78" stop-color="{bg}" stop-opacity="0"/></linearGradient>
</defs>
<style>
  .spin {{ transform-box: view-box; transform-origin: 0 0; animation: galaxy-spin 48s linear infinite; }}
  @keyframes galaxy-spin {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
  @media (prefers-reduced-motion: reduce) {{ .spin {{ animation: none; }} }}
  .dot {{ fill: none; stroke-linecap: round; }}
  .dot path {{ vector-effect: non-scaling-stroke; }}
</style>
<rect width="900" height="240" rx="12" fill="{bg}"/>
<rect width="900" height="240" rx="12" fill="url(#grid)"/>
<rect width="900" height="240" rx="12" fill="url(#fade)"/>
<rect x=".5" y=".5" width="899" height="239" rx="12" stroke="{grid}" fill="none"/>
<g transform="translate(638 120) rotate(-18) scale(1 {squash:.6f})">
  <g class="spin">
    <g class="dot" stroke="{accent}">{arms}</g>
    <g class="dot" stroke="{ink}">{"".join(stars)}</g>
  </g>
</g>
<path d="M616 120h44M638 98v44M423 33V19h14M867 207v14h-14" stroke="{accent}" fill="none"/>
<g font-family="ui-monospace, Menlo, Consolas, monospace" fill="{ink}">
  <text x="38" y="48" font-size="16" fill="{accent}">~/01Petard</text>
  <text x="34" y="112" font-size="58" font-weight="bold" letter-spacing="-3">GitGalaxy</text>
  <text x="38" y="149" font-size="17">{len(repos)} repositories · {len(languages)} languages</text>
  <text x="38" y="202" font-size="17" fill="{accent}">&gt; Explore star map ↗</text>
</g>
</svg>
'''
        Path(f"github-metrics/galaxy{suffix}.svg").write_text(svg)


def articles():
    rows = []
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    # 订阅源按发布时间倒序，读取前八篇后关闭连接，避免下载全部正文。
    with urlopen("https://doc.bugstack.top/feed.xml", timeout=30) as response:
        events = ET.iterparse(response)
        for _, item in events:
            if item.tag != "item":
                continue
            url = urlsplit(item.findtext("link"))
            if url.hostname not in {"01petard.github.io", "doc.bugstack.top"}:
                continue
            path = url.path.removeprefix("/blog-vue-vitepress")
            published = parsedate_to_datetime(item.findtext("pubDate"))
            if not now - timedelta(days=60) <= published <= now:
                continue
            date = published.astimezone(now.tzinfo).date()
            title = " ".join((item.findtext("title") or "").split())
            rows.append((date, f"https://doc.bugstack.top{path}", title))
            if len(rows) == 8:
                break
    if not rows and events.root.find("channel") is None:
        raise ValueError("RSS 缺少 channel")
    return rows


def clip_title(title, limit=32):
    """按显示宽度截断标题，全角字符按 2 列计，省略号占 2 列，英文单词不截半。"""
    width, kept = 0, []
    for char in title:
        char_width = 2 if unicodedata.east_asian_width(char) in "WF" else 1
        if width + char_width > limit - 2:
            # 截断点落在英文单词内部时，回退到单词之前，避免留下半个单词。
            if char.isascii() and char.isalnum() and kept and kept[-1].isascii() and kept[-1].isalnum():
                cut = kept[:]
                while cut and cut[-1].isascii() and cut[-1].isalnum():
                    cut.pop()
                if "".join(cut).strip():
                    kept = cut
            return "".join(kept).rstrip() + "…"
        width += char_width
        kept.append(char)
    return title


def article_section(news, locale):
    if news is None:
        return ("Articles are temporarily unavailable.", "文章列表暂时无法加载。", "文章列表暫時無法載入。", "現在、記事一覧を取得できません。")[locale]
    if not news:
        return ("No articles published in the past 60 days.", "近 60 天暂无新文章。", "近 60 天暫無新文章。", "過去60日間に公開された記事はありません。")[locale]
    cells = []
    for date, url, title in news:
        label = escape(title, quote=True)
        # GitHub 的 code 样式会用 break-spaces 覆盖 td 的 nowrap，改用不换行连字符防止日期折行。
        day = str(date).replace("-", "&#8209;")
        cells.append(f'<td width="50%" nowrap><code>{day}</code>　'
                     f'<a href="{escape(url, quote=True)}" title="{label}">{escape(clip_title(title))}</a></td>')
    rows = []
    for i in range(0, len(cells), 2):
        row = cells[i:i+2]
        # 单数条目补空单元格，保证两栏列宽稳定。
        rows.append("<tr>" + "".join(row + ['<td width="50%"></td>'] * (2 - len(row))) + "</tr>")
    return '<div align="center">\n<table>\n' + "\n".join(rows) + "\n</table>\n</div>"


def projects(recent):
    cells = []
    for repo in recent:
        name = repo["name"]
        title = name.replace("-", " ")
        description = escape(" ".join((repo.get("description") or "—").split()))
        stars = f' · ★ {repo["stargazers_count"]}' if repo["stargazers_count"] else ""
        cells.append(f'<td width="33.33%"><a href="https://github.com/01Petard/{name}"><strong>{title} ↗</strong></a>'
                     f'<p>{description}</p><sub>{escape(repo["language"] or "—")}{stars}'
                     f' · {repo["pushed_at"][:10].replace("-", "‑")}</sub></td>')
    rows = ["<tr>" + "".join(cells[i:i+3]) + "</tr>" for i in range(0, len(cells), 3)]
    return '<div align="center">\n<table>\n' + "\n".join(rows) + "\n</table>\n</div>"


def replace(text, key, body):
    start, end = f"<!-- {key} -->", f"<!-- /{key} -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"README 标记缺失或重复：{key}")
    return text.split(start)[0] + start + "\n" + body + "\n" + end + text.split(end)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects", type=Path, help="Action 导出的近期更新项目 JSON")
    args = parser.parse_args()
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", "users/01Petard/repos?type=owner&per_page=100"
    ]))
    repos = {r["name"]: r for page in pages for r in page if not r["private"] and not r["fork"]}
    if not repos:
        raise ValueError("未读取到公开仓库")
    recent = json.loads(args.projects.read_text()) if args.projects else recent_projects(repos)
    language_card("Repo", Counter(r["language"] for r in repos.values() if r["language"]))
    try:
        language_card("Commit", commit_languages())
    except (subprocess.CalledProcessError, ValueError) as error:
        print(f"::warning::保留上次的提交统计：{error}")
    try:
        habits(repos)
    except (subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        print(f"::warning::保留上次的提交习惯：{error}")
    galaxy(repos, {r["name"] for r in recent})
    try:
        news = articles()
    except (OSError, ET.ParseError, ValueError, TypeError) as error:
        print(f"::warning::文章列表暂时无法加载：{error}")
        news = None
    for locale, suffix in enumerate(("", ".zh-CN", ".zh-Hant", ".ja")):
        file = Path(f"README{suffix}.md")
        text = replace(file.read_text(), "articles", article_section(news, locale))
        text = replace(text, "projects", projects(recent))
        if Path(f"github-metrics/habits{suffix}.svg").exists():
            text = replace(text, "habits", f'<p align="center"><img width="100%" src="./github-metrics/habits{suffix}.svg" alt="Commit habits and achievements" /></p>')
        file.write_text(text)
