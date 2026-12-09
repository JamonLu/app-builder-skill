# 工程目录与文件说明

> **总划分：**
> 整个仓库收拢为 **3 个主目录 + 1 个发布脚本**：
> 1. [skills/app-builder/](../skills/app-builder/) — **唯一对外发布的运行态 Skill 本体**
> 2. [eval/](../eval/) — **评测闭环**（数据集 → 隔离运行与日志采集 → 浏览器自动校验 → 单元测试）
> 3. [docs/](.) — **精简版规划、状态、架构汇报与历轮测试报告**
> 4. [scripts/release_skill.py](../scripts/release_skill.py) — **Skill 校验与确定性发布打包脚本**

---

## 一、顶层目录与文件一览

| 目录 / 文件 | 职责说明 |
|---|---|
| [skills/app-builder/](../skills/app-builder/) | **唯一对外发布的 Skill 本体**。只包含运行必需的 `SKILL.md`、4 份现役参考手册、前端组件/主题/vendor 库及单文件打包脚本 `inline-html.py`。 |
| [eval/](../eval/) | **统一评测工程**（合并原 `tests/` 与 `tools/`）：按题集版本跑一次生成、留存执行日志与 Skill 资源调用轨迹、拉起浏览器核对请求和数值，并汇总报告。 |
| [docs/](.) | **精简版文档与报告区**：含方案总纲 `README.md`、唯一状态机 `state.json`、接口缺口报告、`智造-Skill-V1.0-技术架构-汇报精简版.html` 与 `reports/` 历轮验收报告。 |
| [scripts/release_skill.py](../scripts/release_skill.py) | 发布前校验 `skills/app-builder/` 摘要、许可与安全边界，并输出纯净目录、确定性 ZIP 与清单至 git 忽略的 `dist/`。 |
| [.codex/](../.codex/) | 本机 Codex 隔离运行配置与统一模型策略（`gpt-6.2-sol/high`）。 |
| `.workspace/`（Git 忽略） | 本地生成的测试 HTML 预览、浏览器截图、历史清理备份包及外部受控路径指针。 |
| `dist/`（Git 忽略） | `scripts/release_skill.py` 默认产出的发布包与清单位置。 |
| [README.md](../README.md) · [AGENTS.md](../AGENTS.md) · [HANDOFF.md](../HANDOFF.md) · [CHANGELOG.md](../CHANGELOG.md) | 工程入口索引、协作规范、交接账本与变更历史。 |

---

## 二、核心产品本体：`skills/app-builder/`

按 Agent Skills 标准划分为 4 个组成部分：

- **主入口**：[SKILL.md](../skills/app-builder/SKILL.md)（`1.1-api-lite`）——AI 触发 `app-builder` 时首先读取的总指令。
- **现役参考手册（`references/`）**与索引 [resource-index.json](../skills/app-builder/resource-index.json)：
  - [dynamic-html.md](../skills/app-builder/references/dynamic-html.md)：API 直连认证边界、日期兼容与单文件交付。
  - [visualization.md](../skills/app-builder/references/visualization.md)：ECharts、MapLibre 6.21 + proj4 2.23、组件复用与正文去冗余准则。
  - [openapi.md](../skills/app-builder/references/openapi.md)：大型 OpenAPI 文档按需检索与 `$ref`/`allOf` 展开。
  - [designs/reservoir-profile.md](../skills/app-builder/references/designs/reservoir-profile.md)：水库工程画像页面设计规范。
- **前端素材（`assets/`）**：
  - `themes/enterprise-light.css`、`foundations/{layout.css,breakpoints.json}`、`common/request.js`、`components/{data-table.js,query-panel.js,enterprise.css}`
  - `vendor/`（含 `echarts-6.1.0`、`maplibre-gl-6.21.0`、`proj4-2.23.0` 与摘要清单 [versions.json](../skills/app-builder/assets/vendor/versions.json)）
- **运行辅助脚本（`scripts/`）**：[inline-html.py](../skills/app-builder/scripts/inline-html.py)（内联脚本/样式并自动计算严格 CSP 摘要）。

---

## 三、统一评测闭环：`eval/`

| 子目录 | 职责 | 主要文件 |
|---|---|---|
| [eval/datasets/](../eval/datasets/) | 完整测试集（`hydro/`、`usgs/`、`visual-basic/`、`reservoir-A/` 含 `hydro-databank-v5.openapi.*` 与 `auth.txt`） | [suite.json](../eval/datasets/suite.json) |
| [eval/runner/](../eval/runner/) | 隔离分发 Skill、跑单次生成、记录日志/Skill 调用轨迹及汇总报告 | [generate.py](../eval/runner/generate.py)、[role_session.py](../eval/runner/role_session.py)、[summarize.py](../eval/runner/summarize.py)、[README.md](../eval/runner/README.md) |
| [eval/verifiers/](../eval/verifiers/) | 无头浏览器实测页面请求、投影、CSP、翻页与真实数值对照 | [verify_reservoir.py](../eval/verifiers/verify_reservoir.py)、[reservoir-playwright.mjs](../eval/verifiers/reservoir-playwright.mjs)、[check_reservoir_values.py](../eval/verifiers/check_reservoir_values.py)、[verify_fixed.py](../eval/verifiers/verify_fixed.py)、[verify_visual.py](../eval/verifiers/verify_visual.py) |
| [eval/results/](../eval/results/) | `round-01` ~ `round-07` 历轮生成的单文件 HTML、`selected-api.json` 与浏览器验收截图 | [round-07/](../eval/results/round-07/reservoir-A/index.html) |
| [eval/unit/](../eval/unit/) | 快速确定性单元测试 | [test_visual_resources.py](../eval/unit/test_visual_resources.py)、[test_role_routing.py](../eval/unit/test_role_routing.py)、[test_release_skill.py](../eval/unit/test_release_skill.py) |

---

## 四、历史档案回溯方式

早期 REV03 设计基线、七角色评审记录、M1 研发台账及旧版静态表格脚本未删除历史，均已完整保存在 Git 只读标签中，需要时可随时检出对照：
- `ZZ-V1.0-R01-REV03`：REV03 正式设计基线与评审输入。
- `archive-rev03-m1-20261207-223422`：M1 暂停归档快照。
- `archive/pre-api-lite-cleanup-20261208`：收拢为 `api-lite` 三目录结构前的完整仓库快照。
