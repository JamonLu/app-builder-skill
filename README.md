# 智造 Skill · app-builder

当前分支 `codex/api-lite` 根据用户需求和 API 文档生成可交互、可独立打开的动态 HTML。仓库目录与文件分工见[目录与文件说明](docs/development/project-structure.md)，阶段产物与打开方式见[首阶段交付](docs/development/api-lite/delivery.md)，浏览器实测及独立验收见[成品证据](docs/development/api-lite/acceptance.json)。[精简版方案](docs/development/api-lite/README.md) · [新版状态](docs/development/api-lite/state.json)

[公共可视化与水库画像验证](docs/development/api-lite/visual-validation.md) 提供固定版本图表与地图资源、合成演练和真实水库画像交付。

[六轮去冗余文案验收与接口缺口报告](docs/development/api-lite/stability-round-06.md)、[水库画像接口与数据缺口梳理](docs/development/api-lite/reservoir-profile-api-gap-analysis.md)、[五轮水库实时影像底图与稳定性报告](docs/development/api-lite/stability-round-05.md)、[四轮 MapLibre 6.21 与稳定性报告](docs/development/api-lite/stability-round-04.md)、[三轮水库设计规范与稳定性报告](docs/development/api-lite/stability-round-03.md)、[二轮水库稳定性报告](docs/development/api-lite/stability-round-02.md)与[首轮稳定性报告](docs/development/api-lite/stability-round-01.md)分别记录真实 `EPSG:4547` 卫星影像底图直连与全量验收、MapLibre 6.21 升级与点框落地验证、设计规范与 Playwright 验证、水库翻页/日期边界测试及既有基线验证。

## REV03 完整架构归档

智造 Skill 根据用户需求、静态数据或接口文档生成可独立运行的单文件 HTML。**V1.0 正式设计基线为 ZZ-V1.0-R01-REV03，完整架构的 M1 研发已暂停。** 现有成果和未合入候选见[归档登记](docs/development/m1/rev03-archive.md)，任务和取证义务见[研发台账](docs/development/state.json)。[正式冻结登记](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) · [35 项实施待验承接](docs/05-review/decisions/2026-12-07/implementation-handover.md) · [HANDOFF.md](HANDOFF.md)

T08.03 的 TC-080 独立正式复验、第五候选重新合入及原 13＋6 例集成回归均已通过。历次运行及失败记录仍可追溯。[正式复验与回归](docs/development/m1/TC-080-handoff-formal.json) · [历史重新集成记录](docs/development/m1/TC-080-reintegration.md)

## 工程入口

完整分目录与文件职责见[详细目录与文件说明](docs/development/project-structure.md)。

| 资产 | 职责 |
|---|---|
| [skills/app-builder/](skills/app-builder/) | 当前主线运行态 Skill 本体（入口 `SKILL.md`、参考手册、主题/组件/第三方库与打包脚本） |
| [docs/development/api-lite/](docs/development/api-lite/) | API 精简版方案、当前状态 `state.json`、交付验收与稳定性测试报告 |
| [tests/](tests/) | 稳定性测试集 `suite.json`、公开用例与单元测试 |
| [tools/evaluation/api_lite/](tools/evaluation/api_lite/) | 隔离生成、Chromium 浏览器验证与结果汇总工具 |
| `.workspace/`（Git 忽略） | 本地临时运行区，存放生成的 HTML、浏览器截图与外部受控目录定位文件 |
| [.codex](.codex) | 本机已核验的统一配置为 `gpt-6.2-sol/high`，历史评审和 Eval 按原配置留存 |
| [冻结方案和研发资产](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) | 历史 REV03 基线归档（DOC-01 至 DOC-04、86 项需求追溯、39 张任务卡、90 条用例、三项 1.1 契约及八组 ADR） |
| [既有评审工具](tools)与[执行手册](docs/05-review/execution-guide.md) | 历史评审的预检、备料、收件与汇聚机制 |
| `.workspace/review/round-01/` | 历史评审各角色各次尝试的临时输入、输出与运行空间，按需创建，排除于 Git 与发布包 |
| [AGENTS.md](AGENTS.md)、[HANDOFF.md](HANDOFF.md)、[CHANGELOG.md](CHANGELOG.md) | 分别记录协作规范、接续状态和变更历史 |

送审原件与各轮审查记录见[历史版本索引](docs/05-review/VERSION_LOG.md)。冻结决议见[历史评审台账](docs/05-review/round-01/state.json)，当前阶段及授权见[独立研发台账](docs/development/state.json)。

## 后续研发与发布

研发获准后，以任务卡领取工作，以实际测试和 Eval 记录验收。涉及冻结设计的变更按[冻结登记中的变更审批规则](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md)留存差异与负责人决定。

长期目录约定为 `skills/app-builder/` 承载运行态 Skill，`tests/` 承载测试集和回归用例，`tools/{evaluation,benchmark,packaging}/` 承载辅助工具，`reports/` 保存正式测试与能力评估报告，`dist/` 保存发布产物。`.workspace/{development,evaluation}/` 留给后续临时任务。本次预检使用 .workspace/development/ 保存协调记录，reports/preflight/ 保存脱敏演练报告。

最终打包从 `skills/app-builder/` 中选取运行必需的 SKILL.md、references、assets、scripts 等资源。方案、Codex 配置、评审记录、研发测试集和临时工作区留在研发工程。
