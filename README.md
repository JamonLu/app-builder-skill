# 智造 Skill · app-builder

智造 Skill 根据用户需求、静态数据或接口文档生成可独立运行的单文件 HTML。**V1.0 正式设计基线为 ZZ-V1.0-R01-REV03，当前阶段为 M1 正式研发。** 项目负责人已授权 M1，任务状态与证据按卡登记。[M1 启动记录](docs/development/m1/authorization.md)。[初始化报告与实测证据](docs/development/preflight/report.md)。[研发协作规范](docs/development/workflow.md) · [研发台账](docs/development/state.json)。[正式冻结登记及权威资产入口](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) · [35 项实施待验承接](docs/05-review/decisions/2026-12-07/implementation-handover.md) · [HANDOFF.md](HANDOFF.md)

M1 当前已完成 6 张任务卡。**T08.03 第五候选的集成回归未通过。** 第五候选 `e51b62a2fcbc`。候选独立测试13 项 PASS，独立 Eval 13 项 PASS。代码审查 PASS，独立验收 PASS。合入提交 `6fd7d3af4f1d` 的 T08.03 回归13 项 PASS，受影响的 T01.02 入口回归5 项 PASS、1 项 FAIL。已安全回退至 `77c8904473aa`。唯一失败项为 T01.02 / TC-080。受测会话实测了权限允许和拒绝，并已清理文件，但在恢复权限后核对合成内容之前删除了文件。文件长度变化不能证明内容完整。建议下一次由独立测试角色先核清该项的执行职责，将恢复权限、回读并比对预期字节、再清理固定为可复现步骤，保留受测执行证据，再按原门槛复验。[验收摘要](docs/development/m1/T08.03-attempt-05.json)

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
