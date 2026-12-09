# 智造 Skill · 工程协作纪律

主干分支 `main`、开发分支 `develop` 按 [简版方案](docs/README.md) 与 [新版状态](docs/state.json) 推进，先读 [HANDOFF.md](HANDOFF.md) 与 [目录与文件说明](docs/project-structure.md)。

- **运行态与评测边界**：对外发布的 Skill 本体仅位于 [skills/app-builder/](skills/app-builder/)，须保持 `SKILL.md` 本地链接与 `references/` 严格一致；发布统一走 [scripts/release_skill.py](scripts/release_skill.py) 校验与打包。评测集、运行器与报告保留在 [eval/](eval/) 和 [docs/](docs/)。
- **隔离运行与模型选择**：评测默认沿用 `.codex/` 配置，可通过 `generate.py --model/--effort` 自由指定或覆盖模型（由 `.codex/` 与 [role_session.py](eval/runner/role_session.py) 校验与记录）。完整测试数据集（[eval/datasets/](eval/datasets/)）、评测工具与验收报告完整留存于 Git；对外发布的运行态 Skill 本体（[skills/app-builder/](skills/app-builder/)）仍严禁写入任何账号口令、令牌或原始业务响应（由 [scripts/release_skill.py](scripts/release_skill.py) 校验拦截）。
- **分支管理**：正式基线维护在 `main`，日常开发在 `develop` 推进并合并回 `main`。
- **代码与提交规范**：新增 Java 类、DTO、VO、常量及测试类的作者标记为 `@author JamonLu`，普通修改保留原作者；提交按类别与任务号附清晰中文说明，保留历史提交。
