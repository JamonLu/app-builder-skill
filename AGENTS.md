# 智造 Skill（app-builder）· 工程协作指南

本仓库用于研发、评测与发布 **智造 Skill（`app-builder`）**——根据用户需求和业务 API 文档生成可独立打开的单文件交互式 HTML 应用。目录详见 [工程目录说明](docs/project-structure.md)。

## 1. 仓库边界

- **对外发布本体**：仅位于 [skills/app-builder/](skills/app-builder/)（含 `SKILL.md`、`references/`、`assets/` 与 `scripts/inline-html.py`）。
- **评测与文档**：核心测试集（[eval/datasets/](eval/datasets/)：`reservoir-A` 水库画像、`river-lake` 河湖全景画像）、浏览器校验器（[eval/verifiers/](eval/verifiers/)）、历轮结果（[eval/results/](eval/results/)）、单元测试（[eval/unit/](eval/unit/)）与技术文档/报告（[docs/](docs/)）仅保留在主仓库 Git，不随 Skill 包对外分发。
- **本地临时产物**：调试阶段的预览 HTML、草稿与临时截图统一放到 `.workspace/`（Git 忽略），不写入仓库根目录；打包产物输出至 `dist/`（Git 忽略）。

## 2. Skill 质量与发布规范

- **文档一致性**：`SKILL.md` 中的本地链接必须与 `references/` 文件严格一致，不得残留失效链接、未引用手册或 `[TODO:...]` 占位符。
- **安全红线**：[skills/app-builder/](skills/app-builder/) 内严禁写入任何账号口令、密钥、Token 或原始业务响应，由 [scripts/release_skill.py](scripts/release_skill.py) 在发布前统一校验拦截。
- **提交前数据集测试与归档**：修改 [skills/app-builder/](skills/app-builder/) 后，在代码提交前须重新执行核心测试集（`eval/datasets/` 下的 `reservoir-A`、`river-lake`）验证，并将正式测试产物（实测提示词快照 `prompt.txt`、单文件 HTML、接口清单与验收截图）按 Skill 版本号归档至 [eval/results/](eval/results/) 对应版本目录（如 `eval/results/v1.1.1-api-lite/`，并在 `meta.json` 登记所用 `dataset` 输入文件路径与 SHA-256 绑定），同步在 [docs/reports/](docs/reports/) 沉淀版本验收报告（如 `docs/reports/v1.1.1-api-lite.md`）随代码一并提交，不可仅留在 `.workspace/`。
- **常用校验与发布命令**：
  - 单元测试：`python3 -m unittest discover -s eval/unit -v`
  - 仅校验 Skill：`python3 scripts/release_skill.py --check-only --json`
  - 打包发布至 `dist/`：`python3 scripts/release_skill.py --json`
  - 同步独立 Skill 仓库：`python3 scripts/release_skill.py --publish-gitlab --json`
  - 若更新了 `skills/app-builder/`，本地调试时同步刷新本机 Skill 安装目录（如 `~/.agents/skills/app-builder`）。

## 3. 分支、作者与提交规范

- **分支管理**：正式基线维护在 `main`，日常开发在 `develop` 推进并合并回 `main`。
- **作者署名**：项目作者为 `JamonLu`（新增代码或文档如需标注作者统一写 `JamonLu`，修改既有他人内容保留原作者）。
- **提交信息**：采用无 scope 的小写约定式格式 `<type>: <简明中文说明>`（`type` 使用 `feat` / `fix` / `docs` / `test` / `refactor` / `chore`，如 `feat: 优化地图越界瓦片处理`、`test: 归档 v1.2.0-api-lite 验收结果`、`docs: 更新工程协作指南`），保留历史提交。
