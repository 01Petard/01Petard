# workflows/
> L2 | Parent: ../AGENTS.md

- metrics.yml 在定时、手动或 main 更新时并行生成主页资源。showcase 先获取最近推送的 9 个公开仓库交给 profile.py 渲染，再从 github-readme-quotes 接口刷新名言卡片并同步四语 README 的 alt；接口不可用时保留旧卡片。仅 publish 可写 main。METRICS_TOKEN 来自 production。

[PROTOCOL]: Update this header on change, then check AGENTS.md
