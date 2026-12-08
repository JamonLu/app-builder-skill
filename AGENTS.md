# 智造 Skill · 工程协作纪律

当前分支 `codex/api-lite` 按 [简版方案](docs/README.md) 与 [新版状态](docs/state.json) 推进，先读 [HANDOFF.md](HANDOFF.md) 与 [目录与文件说明](docs/project-structure.md)。

- **运行态与评测边界**：对外发布的 Skill 本体仅位于 [skills/app-builder/](skills/app-builder/)，须保持 `references/` 与 [resource-index.json](skills/app-builder/resource-index.json) 严格一致；发布统一走 [scripts/release_skill.py](scripts/release_skill.py) 校验与打包。评测集、运行器与报告保留在 [eval/](eval/) 和 [docs/](docs/)。
- **隔离运行与统一模型**：隔离生成与新派发任务统一使用 `gpt-6.2-sol/high`（由 `.codex/` 与 [role_session.py](eval/runner/role_session.py) 校验）。完整测试数据集（[eval/datasets/](eval/datasets/)）、评测工具与验收报告完整留存于 Git；对外发布的运行态 Skill 本体（[skills/app-builder/](skills/app-builder/)）仍严禁写入任何账号口令、令牌或原始业务响应（由 [scripts/release_skill.py](scripts/release_skill.py) 校验拦截）。
- **历史基线追溯**：V1.0 原 REV03 设计基线与 M1 归档快照已封存于 Git 标签（`ZZ-V1.0-R01-REV03`、`archive-rev03-m1-20261207-223422`、`archive/pre-api-lite-cleanup-20261208`），可按需切出查阅，不在现役主干复写。
- **代码与提交规范**：新增 Java 类、DTO、VO、常量及测试类的作者标记为 `@author JamonLu`，普通修改保留原作者；提交按类别与任务号附清晰中文说明，保留历史提交。
