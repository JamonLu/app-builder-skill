# 智造 Skill · app-builder

智造 Skill 根据用户需求、静态数据或接口文档生成可独立运行的单文件 HTML。**V1.0 正式设计基线为 ZZ-V1.0-R01-REV03，当前阶段为 M1 正式研发。** 项目负责人已授权 M1，任务状态与证据按卡登记。[M1 启动记录](docs/development/m1/authorization.md)。[初始化报告与实测证据](docs/development/preflight/report.md)。[研发协作规范](docs/development/workflow.md) · [研发台账](docs/development/state.json)。[正式冻结登记及权威资产入口](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) · [35 项实施待验承接](docs/05-review/decisions/2026-12-07/implementation-handover.md) · [HANDOFF.md](HANDOFF.md)

第五候选 `e51b62a2fcbc` 的 TC-080 定向复验为 FAIL。原先缺失的同文件恢复、38 字节逐字节比对和清理均已取得证据。受测进程漏记本次机器架构，两次 EACCES 仅记录在复合读写动作上，未区分具体系统调用。建议保持第五候选及原断言，授权一次仅补充取证记录的复验：在同一受测进程记录架构、UID、时间，分别记录打开、读取和追加的返回值或 errno，再交原门槛独立判定。本轮未重新合入，13+6 集成回归均为 NOT_RUN。 [重新集成证据](docs/development/m1/TC-080-reintegration.md)

## 工程入口

| 资产 | 职责 |
|---|---|
| [.codex](.codex) | 总协调与干净父线程使用 Astra / xhigh；历史评审和本轮研发、测试、Eval、Review、验收等岗位使用 Astra / high |
| [冻结方案和研发资产](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) | DOC-01 至 DOC-04、86 项需求追溯、39 张任务卡、90 条用例、三项 1.1 契约及八组 ADR |
| [既有评审工具](tools)与[执行手册](docs/05-review/execution-guide.md) | 历史评审的预检、备料、收件与汇聚机制 |
| `.workspace/review/round-01/` | 各角色各次尝试的临时输入、输出与运行空间，按需创建，排除于 Git 与发布包 |
| [AGENTS.md](AGENTS.md)、[HANDOFF.md](HANDOFF.md)、[CHANGELOG.md](CHANGELOG.md) | 分别记录协作规范、接续状态和变更历史 |

送审原件与各轮审查记录见[历史版本索引](docs/05-review/VERSION_LOG.md)。冻结决议见[历史评审台账](docs/05-review/round-01/state.json)，当前阶段及授权见[独立研发台账](docs/development/state.json)。

## 后续研发与发布

研发获准后，以任务卡领取工作，以实际测试和 Eval 记录验收。涉及冻结设计的变更按[冻结登记中的变更审批规则](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md)留存差异与负责人决定。

长期目录约定为 `skills/app-builder/` 承载运行态 Skill，`tests/` 承载测试集和回归用例，`tools/{evaluation,benchmark,packaging}/` 承载辅助工具，`reports/` 保存正式测试与能力评估报告，`dist/` 保存发布产物。`.workspace/{development,evaluation}/` 留给后续临时任务。本次预检使用 .workspace/development/ 保存协调记录，reports/preflight/ 保存脱敏演练报告。

最终打包从 `skills/app-builder/` 中选取运行必需的 SKILL.md、references、assets、scripts 等资源。方案、Codex 配置、评审记录、研发测试集和临时工作区留在研发工程。
