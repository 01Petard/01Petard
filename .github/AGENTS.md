# .github/
> L2 | Parent: ../AGENTS.md

- profile.py 读取公开仓库、Action 导出的近 9 个最近推送项目和 RSS，展示近 60 天最新 8 篇文章，区分空列表和加载失败，更新四份 README、深浅色矢量星图和四语语言分布图、提交习惯与里程碑。近期文章按 README 版式在近期项目之前渲染为两栏表格，标题按显示宽度截断（英文不截半词）并保留完整 title 提示，日期用不换行连字符避免折行；近期项目表按仓库简介展示 3×3 卡片；按仓库主语言统计有分类的公开仓库与提交。
- snake.py 使用 GitHub 每日贡献等级绘制固定日历，仅保留 snk 的移动轨迹。
- workflows/metrics.yml 并行生成指标、贡献曲线、贪吃蛇、主页展区和每日名言卡片。publish 统一提交。

[PROTOCOL]: Update this header on change, then check AGENTS.md
