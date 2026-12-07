# 角色与按次权限

| 角色 | 读取 | 写入与职责 |
|---|---|---|
| 总协调 Astra/xhigh | 基线、授权、任务及获准证据 | 全局规划、依赖判断、调度、风险控制、异常归因、重大决策与集成回归 |
| DEV-A/B/C Terra/low | 必要设计、公开开发资料、各自代码 | 分别承担 Skill 工程、数据工程、UI/UX，仅写授权任务文件、交付和自测记录 |
| DEV-D/E/F Luna/low | 必要设计、公开开发资料、各自代码 | 分别承担前端、质量工程、测试基础设施与构建发布，仅写授权任务文件、交付和自测记录 |
| 独立测试 Luna/low | 冻结契约与本次获准测试资产、待比对观察 | 实施前独立签预期，实施后提供候选绑定结论 |
| 被测执行 Astra/high | 单次输入、候选指令与必要运行资源 | 当次受测输出；无独立答案或同族其他样本 |
| 独立 Eval Astra/high | 当次独立预期及原始观察 | 独立判定、统计及脱敏反馈 |
| 独立 Review Terra/medium | 候选、实际 Git diff 和必要上下文 | 仅写审查意见；排除原实现者 |
| 独立验收 Terra/low | 候选提交与独立角色签收记录 | 验证交付并出具回执；不改受审文件 |

项目 .codex/agents 存放专业配置，独立父线程沿用根模型 xhigh。按次使用 tools/development/role_session.py，从项目已验证的命名 macOS 配置派生只读 in 和专属 out；干净父线程只派一个 fork_turns=none 的岗位子线程。审批关闭、沙箱网络关闭、禁用插件/应用/hooks/记忆。开发 Worktree 仅开放指定任务路径；共享 Git 元数据和协调台账均由总协调控制。被测身份与 Eval 判定身份分开。可合并非冲突后勤职责，独立验收与同版本研发必须分开。具体实测见 preflight 下的证据索引。

## 派单模型

实际模型标识为 Astra `gpt-6.2-astra`、Terra `gpt-6.1-terra`、Luna `gpt-6-luna`。必要的独立派单父线程沿用 Astra/xhigh。岗位默认值见 [.codex/agents](../../.codex/agents)，当次取值以派发时的配置快照为准。

总协调可按任务复杂度、已观察到的失败及风险，为一次新派发显式提升模型或推理等级。在任务单的 `modelOverride` 填写 `model`、`effort` 和 `reason`。同一角色的下一单重新采用默认值。独立 Eval 的切换按 [Eval 校准规则](evaluation.md)执行。

本机 CLI 版本、支持档位、受限父子线程实测和收件摘要见[模型派发验证](m1/model-routing.json)。
