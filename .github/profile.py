"""
[INPUT]: 读取 GitHub 公开仓库、知识库 RSS 和本地统计图。
[OUTPUT]: 生成语言分布图和代码星图，替换四份 README 中标记的内容。
[POS]: 主页工作流的数据渲染步骤。保留标记外的人工编辑。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from collections import Counter
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from html import escape
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from urllib.request import urlopen
import xml.etree.ElementTree as ET

PROJECTS = {
    "GitGalaxy": ("Explore repositories on an interactive star map", "交互式代码星图与开发时间轴", "互動式程式碼星圖與開發時間軸", "星図と年表でたどる開発の記録"),
    "CodePrism": ("Review local changes with AI and inline notes", "本地 AI 代码评审与行内批注", "本機 AI 程式碼審查與行內註解", "ローカルで使える AI コードレビュー"),
    "Apple-Music-Uploader": ("Upload tracks to your Apple Music library", "将本地歌曲上传到 Apple Music 云端资料库", "將本機歌曲上傳至 Apple Music 雲端資料庫", "Apple Music ライブラリに曲を追加"),
    "TrackFit": ("Track health metrics and everyday habits", "记录身体变化与日常习惯", "記錄身體變化與日常習慣", "体調と日々の習慣を記録"),
    "FocusMask": ("Hide sensitive media while browsing", "浏览网页时遮挡敏感图片和视频", "瀏覽網頁時遮蔽敏感圖片與影片", "ブラウザー上の画像や動画を隠す"),
    "Backflow": ("Organize requests and tasks for small teams", "个人与小团队的需求和待办协作", "個人與小團隊的需求和待辦協作", "小規模チームの要望とタスクを整理"),
}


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
    title = "Languages by repository" if repo else "Languages by commit"
    unit = "repositories" if repo else "commits"
    scope = "Public, non-fork repositories" if repo else "Public contributions by repo language"
    icon = ('M3 18V5Q3 2 6 2H20V17H6Q3 17 3 20T6 22H20V17 M8 6V12'
            if repo else 'M2 12H7M17 12H22M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12')
    for theme, bg, ink, muted, line, accent in [
        ("github", "#ffffff", "#18233b", "#556681", "#e3e8f1", "#6053cb"),
        ("github_dark", "#101720", "#f0f5ff", "#a1b0c6", "#2b3648", "#aea1ff"),
    ]:
        svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="480" height="298" viewBox="0 0 480 298">
<title>{title} · {total:,} {unit} with a primary language</title>
<rect x="1" y="1" width="478" height="296" rx="17" fill="{bg}" stroke="{line}" stroke-width="1.5"/>
<g font-family="Arial, sans-serif" fill="{ink}" style="font-variant-numeric:tabular-nums">
<path d="{icon}" transform="translate(20 17)" stroke="{accent}" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="2"/>
<text x="55" y="36" font-size="21" font-weight="bold">{title}</text>
<text x="458" y="35" text-anchor="end" fill="{accent}" font-size="13" font-weight="bold">ALL TIME</text>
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
<text x="18">{escape(language)}</text>
<text x="172" text-anchor="end" fill="{muted}">{value:,}</text>
<text x="242" text-anchor="end" font-weight="bold">{percent:.1f}%</text>
</g>''')
            offset += percent
        svg.append(f'''<text x="21" y="279" font-size="14" fill="{muted}">{scope}</text>
<text x="458" y="279" text-anchor="end" font-size="14" fill="{accent}" font-weight="bold">{len(counts)} languages</text>
</g></svg>''')
        Path(f"github-metrics/{kind}-{theme}.svg").write_text("\n".join(svg)+"\n")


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


def galaxy(repos):
    languages = {r["language"] for r in repos.values() if r["language"]}
    for suffix, paper, ink, accent, orbit in [
        ("", "#f2f5ff", "#182040", "#504ac9", "#afb9ed"),
        ("-dark", "#12172e", "#f6f7ff", "#b4b2ff", "#465184"),
    ]:
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 900 256" width="900" height="256">
<title>GitGalaxy · 01Petard</title>
<defs>
  <clipPath id="planet"><circle r="89"/></clipPath>
  <clipPath id="frame"><rect width="900" height="256" rx="18"/></clipPath>
  <path id="spark" d="M0-12Q1-1 10 0Q1 1 0 12Q-1 1-10 0Q-1-1 0-12Z"/>
</defs>
<g clip-path="url(#frame)">
  <rect width="900" height="256" fill="{paper}"/>
  <g transform="translate(635 128) rotate(-19)">
    <g fill="none" stroke="{orbit}">
      <ellipse rx="236" ry="94"/>
      <ellipse rx="296" ry="128" stroke-dasharray="3 6"/>
    </g>
    <circle cx="-191" cy="-55" r="17" fill="#53ccbc"/>
    <circle cx="163" cy="68" r="10" fill="#ef7998"/>
    <ellipse rx="178" ry="32" fill="none" stroke="#7471ec" stroke-width="16"/>
    <g clip-path="url(#planet)">
      <circle r="89" fill="#ffca64"/>
      <path fill="#ffe7a5" d="M-90-67Q0-40 90-66V-35Q0-14-90-38Z"/>
      <path fill="#ff9858" d="M-90-16Q0 6 90-16V12Q0 32-90 11Z"/>
      <path fill="#f57558" d="M-90 26Q0 49 90 28V90H-90Z"/>
      <path fill="#ffab6d" d="M-90 48Q0 74 90 49V60Q0 88-90 60Z"/>
    </g>
    <path d="M-178 0A178 32 0 0 0 178 0" fill="none" stroke="#7471ec" stroke-width="16"/>
    <path d="M-184 6C-170 51 170 51 184 6" fill="none" stroke="#b7b5ff" stroke-width="3"/>
  </g>
  <use xlink:href="#spark" x="514" y="49" fill="{ink}"/>
  <use xlink:href="#spark" x="769" y="178" fill="{accent}"/>
  <use xlink:href="#spark" x="408" y="114" fill="#ffad50"/>
  <use xlink:href="#spark" x="843" y="92" fill="#52cbbb"/>
  <circle cx="718" cy="31" r="4" fill="#f67c68"/>
  <circle cx="525" cy="216" r="4" fill="{accent}"/>
  <circle cx="383" cy="64" r="3" fill="{orbit}"/>
  <circle cx="854" cy="205" r="3" fill="{orbit}"/>
</g>
<g font-family="Arial, sans-serif" fill="{ink}">
  <text x="40" y="51" font-size="14" letter-spacing="3" font-weight="bold" fill="{accent}">01PETARD / OPEN SOURCE</text>
  <text x="37" y="115" font-size="58" font-weight="bold" letter-spacing="-2">GitGalaxy</text>
  <text x="40" y="154" font-size="20">{len(repos)} repositories · {len(languages)} languages</text>
  <text x="40" y="210" font-size="18" font-weight="bold" fill="{accent}">Explore the star map ↗</text>
</g>
</svg>
'''
        Path(f"github-metrics/galaxy{suffix}.svg").write_text(svg)


def articles():
    rows = []
    # 订阅源按发布时间倒序，读取前五篇后关闭连接，避免下载全部正文。
    with urlopen("https://doc.bugstack.top/feed.xml", timeout=30) as response:
        for _, item in ET.iterparse(response):
            if item.tag != "item":
                continue
            url = urlsplit(item.findtext("link"))
            if url.hostname not in {"01petard.github.io", "doc.bugstack.top"}:
                continue
            path = url.path.removeprefix("/blog-vue-vitepress")
            date = parsedate_to_datetime(item.findtext("pubDate")).astimezone(ZoneInfo("Asia/Shanghai")).date()
            title = escape(item.findtext("title"))
            rows.append(f'<li><code>{date}</code>　<a href="https://doc.bugstack.top{escape(path)}">{title}</a></li>')
            if len(rows) == 5:
                break
    if not rows:
        raise ValueError("RSS 未提供可展示的文章")
    return "<ul>\n" + "\n".join(rows) + "\n</ul>"


def projects(repos, locale):
    cells = []
    for name, labels in PROJECTS.items():
        if name not in repos:
            continue
        repo = repos[name]
        title = name.replace("-", " ")
        stars = f' · ★ {repo["stargazers_count"]}' if repo["stargazers_count"] else ""
        cells.append(f'<td width="50%"><a href="https://github.com/01Petard/{name}"><strong>{title} ↗</strong></a>'
                     f'<p>{labels[locale]}</p><sub>{escape(repo["language"] or "—")}{stars}'
                     f' · {repo["pushed_at"][:10].replace("-", "‑")}</sub></td>')
    rows = ["<tr>" + "".join(cells[i:i+2]) + "</tr>" for i in range(0, len(cells), 2)]
    return "<table>\n" + "\n".join(rows) + "\n</table>"


def replace(text, key, body):
    start, end = f"<!-- {key} -->", f"<!-- /{key} -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"README 标记缺失或重复：{key}")
    return text.split(start)[0] + start + "\n" + body + "\n" + end + text.split(end)[1]


if __name__ == "__main__":
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", "users/01Petard/repos?type=owner&per_page=100"
    ]))
    repos = {r["name"]: r for page in pages for r in page if not r["private"] and not r["fork"]}
    if not repos:
        raise ValueError("未读取到公开仓库")
    language_card("Repo", Counter(r["language"] for r in repos.values() if r["language"]))
    try:
        language_card("Commit", commit_languages())
    except (subprocess.CalledProcessError, ValueError) as error:
        print(f"::warning::保留上次的提交统计：{error}")
    assets = {name: Path("dist", name) for name in ("snake.svg", "snake-dark.svg")}
    for name, source in assets.items():
        try:
            data = source.read_bytes()
            root = ET.fromstring(data)
            if root.tag != "{http://www.w3.org/2000/svg}svg" or b"There are no" in data:
                raise ValueError("无有效统计数据")
        except (OSError, ET.ParseError, ValueError) as error:
            print(f"::warning::保留上次的 {name}：{error}")
            continue
        Path("github-metrics", name).write_bytes(data)
    galaxy(repos)
    try:
        news = articles()
    except (OSError, ET.ParseError, ValueError, TypeError) as error:
        print(f"::warning::保留上次文章列表：{error}")
        news = None
    for locale, suffix in enumerate(("", ".zh-CN", ".zh-Hant", ".ja")):
        file = Path(f"README{suffix}.md")
        text = replace(file.read_text(), "projects", projects(repos, locale))
        if news:
            text = replace(text, "articles", news)
        if Path("github-metrics/habits.svg").exists():
            text = replace(text, "habits", '<p align="center"><img width="560" src="./github-metrics/habits.svg" alt="Commit habits and achievements" /></p>')
        file.write_text(text)
