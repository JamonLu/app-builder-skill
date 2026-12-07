# 智造 Skill V1.0 工程协作

正式设计基线 ZZ-V1.0-R01-REV03。[冻结登记](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md)保存摘要与变更审批规则。先读 [HANDOFF.md](HANDOFF.md)和[新版状态](docs/development/api-lite/state.json)。API 精简版的阶段范围和验收标准待负责人确认，确认后按新版计划派单。原 M1 研发已暂停，归档见 [REV03 记录](docs/development/m1/rev03-archive.md)。

- 总协调维护台账、证据和集成分支。派单注明原协调聊天及直接授权。接手者在完成、阻塞或切换前回报状态、交付、验证和待办；跨聊天不可用时由协调者收取执行回执。
- 总协调与新派发的所有岗位统一使用 `gpt-6.2-sol/high`。已派发任务使用原配置收件。模型目录核验、派单与 Eval 校准见研发协作规范。
- 按[角色与权限](docs/development/agent-roles.md)使用任务级独立上下文和 macOS 受限目录。研发仅在本人 Worktree 的授权范围内修改；受控数据、独立预期及原始评估结果归获准角色。
- 按[研发协作](docs/development/workflow.md)及[三级验收](docs/development/acceptance.md)处理依赖、独立 Review、测试、Eval、验收与合入回归。不绕过测试、不修改独立答案、不擅自扩大范围。
- [Skill 规范](docs/development/skill-standard.md)、[测试](docs/development/testing.md)、[Eval](docs/development/evaluation.md)按任务加载。冻结基线的改动须另存候选并取得负责人批准。
- 新增 Java 类、DTO、VO、常量及测试类的作者标记为 @author JamonLu，普通修改保留原作者。任务提交按类别和任务号附中文说明，保留历史提交。

历史设计评审依据及隔离证据见[原执行手册](docs/05-review/execution-guide.md)。
