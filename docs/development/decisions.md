# DEV-01 至 DEV-07 研发准备决定

负责人授权本地工程、协作配置和合成 Preflight，M1 另行启动。原文见 [authorization.md](authorization.md)。

| 决策 | 确认内容 | 执行依据 |
|---|---|---|
| DEV-01 | 独立本地 Git、冻结 Tag、main/develop/task 分支及受限 Worktree | workflow.md、报告中的提交与标签 |
| DEV-02 | 根规范作为入口，研发规则分层按需读取 | AGENTS.md 与本目录 |
| DEV-03 | 六类逻辑角色，六岗位可复用，研发与各类独立判断隔离 | agent-roles.md 和 .codex/agents |
| DEV-04 | 39 卡、73 边；显式状态、门禁、回执与独立合入回归 | tasks.json、state.json、workflow.md |
| DEV-05 | EDD/TDD，三集合按家族隔离，独立答案先审签 | testing.md |
| DEV-06 | Python 轻量演练入口；模块、完整与版本回归模式 | evaluation.md |
| DEV-07 | 任务、里程碑、版本三级验收；实际候选与独立证据绑定 | acceptance.md |

2026-12-07，负责人调整 DEV-03 的研发岗位模型分配，新派单按[岗位表](agent-roles.md)执行。DEV-01 至 DEV-07 的原始授权及各次已签发记录继续作为历史依据。

2026-12-07，负责人批准新派单覆盖全部岗位的统一模型策略 `gpt-6.2-sol/high`，包括总协调、派单父线程、被测执行与独立 Eval。在途及历史回执沿用各自签发的配置，Eval 按 DOC-04 原规则校准及分别报告。研发职责、任务依赖、隔离机制和验收门禁继续沿用现行规则。[派单与收件配置](workflow.md) · [Eval 执行](evaluation.md)
