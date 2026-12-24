# [INPUT]: GitHub 贡献日历与 Platane/snk 的移动轨迹。
# [OUTPUT]: 深浅色 SVG，贡献格固定，蛇以空心轮廓移动。
# [POS]: snake 任务上传前重绘日历，保留原蛇的路径。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
query = '{user(login:"01Petard"){contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionLevel}}}}}}'
weeks = json.loads(subprocess.check_output([
    "gh", "api", "graphql", "-f", "query=" + query,
    "--jq", ".data.user.contributionsCollection.contributionCalendar.weeks"
]))
cells = []
labels = []
last_label = -4
for x, week in enumerate(weeks):
    for day in week["contributionDays"]:
        d = date.fromisoformat(day["date"])
        y = d.isoweekday() % 7
        level = levels.index(day["contributionLevel"])
        cells.append(f'<rect x="{16*x+2}" y="{16*y+2}" rx="2" width="12" height="12" fill="var(--c{level})"/>')
        if d.day == 1 and x - last_label >= 3:
            labels.append(f'<text x="{16*x}" y="-21">{d:%b}</text>')
            last_label = x
for y, name in enumerate(["Mon", "Wed", "Fri"]):
    labels.append(f'<text x="-7" y="{28+32*y}" text-anchor="end">{name}</text>')

for suffix, ink, snake, palette in [
    ("", "#59636e", "#7044cf", "#eff2f5 #aceebb #4ac26b #2da44e #116329"),
    ("-dark", "#9198a1", "#ba9dff", "#151b23 #033a16 #196c2e #2ea043 #56d364"),
]:
    path = Path(sys.argv[1]) / f"snake{suffix}.svg"
    source = path.read_text()
    # 仅复用固定版本 snk 的蛇身和位移动画，去掉消色动画与进度条。
    motion = source[source.index("@keyframes s0"):source.index("</style>")]
    body = re.findall(r'<rect class="s s\d+"[^>]*/>', source)
    if not body or len(cells) < 365 or source.count('<rect class="c') != len(cells):
        raise ValueError("蛇身或日历范围异常，保留旧图")
    colors = ";".join(f"--c{i}:{v}" for i, v in enumerate(palette.split()))
    width = 16 * len(weeks) + 68
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-44 -38 {width} 170" width="{width}" height="170">
<desc>GitHub contributions · snake path by Platane/snk</desc>
<style>
:root{{{colors}}}
.s{{fill:none;stroke:{snake};stroke-width:2.4;animation:36s linear infinite}}
{motion}
@media (prefers-reduced-motion:reduce){{.s{{display:none}}}}
</style>
<g font-family="Arial,sans-serif" font-size="12" fill="{ink}">{''.join(labels)}</g>
{''.join(cells)}
{''.join(body)}
</svg>
''')
