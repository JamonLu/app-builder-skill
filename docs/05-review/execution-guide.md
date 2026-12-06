# ZZ-V1.0-R01 第一轮评审执行手册

## 角色与分工

项目级 `.codex/agents/<agent_type>.toml` 一角一份。七份文件固定 `model = "gpt-6.2-astra"`、`model_reasoning_effort = "high"`。各文件指定角色名、用途和执行指令，专项范围以分发包内同号角色文件为准。项目采用相同推理强度以便比较。准入时核对实际模型和角色名，无法使用时退回总协调，由负责人统一决定替换策略。

| 角色 | 原生 agent_type | 主读及关联 | 专项交付重点 |
|---|---|---|---|
| R01 | r01_requirements | DOC-01 主读，横查 02–04 | 范围、优先级、遗漏需求及验收依据 |
| R02 | r02_architecture | DOC-02 主读，横查 01、03、04 | 模块与技术选择、替代方案和待验证假设 |
| R03 | r03_engineering | DOC-02、03、04 主读，对照 01 | 工程目录、资源加载、数据契约与环境依赖 |
| R04 | r04_implementation | DOC-03 主读，横查其余三份 | WBS、前置依赖、共享文件冲突、里程碑准入退出 |
| R05 | r05_evaluation | DOC-04 主读，对照 01–03 | 样本划分、真实路径、评分及验收门槛 |
| R06 | r06_security | DOC-01–04 | 授权、凭证、生成文件与运行环境的安全及可靠性 |
| R07 | r07_consistency | DOC-01–04 原始基线 | 63 FR、11 NFR、12 AC 到模块、任务、测试与门槛的映射 |

## 执行架构与数据流

```mermaid
flowchart TD
    A[负责人确认快照与启动] --> C[总协调核对基线和角色包]
    C --> R[七个独立角色环境 R01 至 R07]
    R --> S[各角色专属输出与回执]
    S --> V[总协调逐份检查并登记验收摘要]
    V -->|退回原角色| R
    V -->|七份验收齐全| J[JOIN 复核并输出来源索引]
    J --> M[综合报告、问题登记、追溯矩阵、待决策项]
    M --> O[负责人决策]
```

R01–R07 只有共同的准入依赖。R07 直接核对四份 DOC，可排在任一批次。调度容量与业务依赖分开记录。本聊天当前最多容纳三个子 Agent 加一个主 Agent，且工具签名未提供项目自定义角色选择。正式执行建议由总协调在独立角色环境内分别使用本机已验证的 CLI 接口，容量按执行机实际额度，首选每批最多三个角色，如 R01–03、R04–06、R07。角色提交即可验收，七份齐备才开始综合分析。

## 输入、上下文与文件权限

| 参与者 | 可以读取 | 可以写入 |
|---|---|---|
| 总协调 | 本项目、角色档案、专用预审记录、全部回执 | 台账、分角色归档、综合材料和待决策项 |
| 角色的干净父聊天及其唯一评审子 Agent | 四 DOC、manifest、规则、交接协议、本角色文件、报告 Schema 与 Markdown 模板。R07 增加空追溯模板。运行时另加载本角色 TOML 与一份派发单 | 工作目录为本次 `in/`，仅同级 `../out/` 可写。聊天留存本任务回执 |
| 项目负责人 | 综合材料、原始报告、追溯依据和待决策项 | 启动、重大取舍、延期与最终冻结的批准记录 |

本机已验证的解释器为 pyenv Python 3.11.9，含 jsonschema 4.26.0。若默认 python3 缺少依赖，下文各校验命令统一使用 `PYENV_VERSION=3.11.9 pyenv exec python3 tools/review_round.py <子命令>`。

1. 总协调在正式根目录执行 `python3 tools/review_round.py preflight`。它比对基线字节数与 SHA-256，校验七份 ZIP 的原始 SHA-256、成员白名单、CRC 及源文件内容。原件位于 `docs/05-review/packages/round-01/`。`START.md` 仅供协调者查看，备料以项目源文件为准。
2. 在负责人确认基线并授权后按角色备料，例如 `python3 tools/review_round.py stage R01`。工具以台账 attempt 加一创建 `.workspace/review/round-01/R01/attempt-01/{in,out}` 并拒绝覆盖旧尝试。角色在 `in` 工作，仅读当前白名单与自己的 TOML，结果写到 `../out`。总协调和综合评审使用根配置的 Astra / xhigh。干净父线程同为 Astra / xhigh，仅其专项子角色为 Astra / high。
3. 每次备料生成 `in/.codex/config.toml`，只授权运行所需最小系统路径、当前 in 的读取及同次 out 的读写。该配置包含本次尝试的绝对路径，复制、迁移后需重新备料。工具网络关闭、审批策略 never，并关闭应用、插件、hooks 和记忆。以干净进程启动，忽略用户配置及规则，沿用本机登录，按需给宿主模型客户端提供现有代理。派发前核实生效的角色、工具集合与沙箱。运行目录和提示词均不能代替操作系统权限。
4. 下面的命令在 **macOS 的独立父进程** 中使用。将 IN 指向刚备好的角色输入，TICKET 指向协调者填写的任务单。任务单通过标准输入送达，切勿包含预审意见或其他角色的结果。首次派发前用同一配置测试可读输入、可写输出、拒绝输入写、协调侧及兄弟角色读；将实际结果记入 accessCheckRef。
   
   ```sh
   IN="$PWD/.workspace/review/round-01/R01/attempt-01/in"
   TRUST=$(python3 -c 'import json,sys; print("projects={"+json.dumps(sys.argv[1])+"={trust_level=\"trusted\"}}")' "$IN")
   TICKET="${IN%/in}/dispatch.txt"  # 总协调写入派发单
   pf_http=$(python3 -c 'from urllib.request import getproxies; print(getproxies().get("http", ""))')
   pf_https=$(python3 -c 'from urllib.request import getproxies; print(getproxies().get("https", ""))')
   role_cli() {
     env -i PATH="$PATH" HOME="$HOME" USER="$USER" LANG="${LANG:-C}" \
       SHELL="${SHELL:-/bin/zsh}" TMPDIR="${TMPDIR:-/tmp}" \
       HTTP_PROXY="$pf_http" HTTPS_PROXY="$pf_https" NO_PROXY="127.0.0.1,localhost" codex "$@"
   }
   role_cli sandbox -C "$IN" -P review-role -c 'project_root_markers=[".review-root"]' -c "$TRUST" -- /bin/pwd
   # 负责人授权后，用已填写的 TICKET 启动一组；调用方仅传本任务需要的进程环境。
   role_cli exec --ignore-user-config --ignore-rules --strict-config --ephemeral --json \
     --skip-git-repo-check -C "$IN" -c 'project_root_markers=[".review-root"]' \
     -c "$TRUST" -c 'default_permissions="review-role"' - < "$TICKET" > "${IN%/in}/parent.jsonl"
   ```
5. 干净父线程仅发起一个本任务指定的 `agent_type`，显式设置 `fork_turns="none"`，传自包含任务单，等待并转交回执。协调者保存返回的父子标识、实际产物、验证证据和待办。使用临时线程时，把必要回执在进程结束前写入协调侧记录；超时先核对原任务。Linux namespace 的既有阻塞作为独立技术记录留存，本轮使用 macOS。

## 派发、回执与重试

[第一轮状态台账](round-01/state.json) 仅由总协调维护。负责人确认后，在 `approvalRef` 记录原聊天里的消息链接或可定位的“聊天链接、消息时间及授权原文摘录”。每次变更将时间、角色、尝试号、旧/新状态、经办人、原因和证据追加到 `history`，同时更新该角色的当前记录。初始七项均为 `pending`，尝试号为 0。

| 状态变化 | 由总协调核对的条件 |
|---|---|
| pending / returned / blocked → ready | 有本轮启动授权；备好新尝试目录；模型、角色发现及实际环境隔离已核验。将 attempt 更新为已备料序号，填写 accessCheckRef，清空上次当前回执及摘要 |
| ready → running | 记录执行聊天标识与任务单，确认接手人收到正确包 |
| running → submitted | 收到本角色文件与完整回执，保留原始提交，填写 receiptRef |
| running / ready → blocked | 记录原因、已完成部分、下一步及责任人，协调者核对原任务 |
| submitted → accepted / returned | 结构与人工证据检查均通过后登记 acceptedDigest。退回则写明差异和验收条件 |
| 任一失败节点重试 | 保留旧聊天、产物及历史，新尝试只分发本角色材料与自己的退回理由。若曾接触其他评审结果，使用全新上下文。其他角色继续原任务 |

**可复制的派发单**（在负责人放行后补齐方括号）

```text
任务 ZZ-V1.0-R01 / [角色] / attempt-[至少两位序号]
原协调聊天 [取台账 coordinatorChat，当前 codex://threads/01a24b07-8ffc-7600-8d5f-83e20033b30a]
用户直接授权位置 [原聊天的消息定位与授权摘录]
父线程 gpt-6.2-astra / xhigh。只创建一个 [agent_type] 子角色，fork_turns=none，gpt-6.2-astra / high。
工作目录 由协调者指定本次 attempt-NN/in 的绝对路径，父线程等待并回收子回执。
输入 本角色只读材料。先核验清单和四份方案，再按本角色文件、规则与交接协议评审。
输出 ../out/[角色]-report.md、[角色]-issues.json。R07 加 R07-traceability.md。
验收 JSON 符合 Schema，问题编号与 Markdown 一致，可定位证据，R07 覆盖全部追溯项。
完成、遇阻或切换前主动回报任务状态、执行聊天、尝试号、产物、验证、限制和待办。
跨聊天回报不可用时，在执行聊天留下相同回执，由总协调主动收取。
```

## 收件、JOIN 与决策

1. 每角色交两份文件，R07 交三份，共 15 份。协调者先等待执行实例停止写入，在台账登记实际尝试号和回执。无问题也须提交报告和空 issues 数组。
2. 根目录使用 Python 3.11+ 与支持 Draft 2020-12 的 jsonschema。运行 `python3 tools/review_round.py check R01`，工具从对应尝试的 `out/` 收件，仅接受白名单普通文件，校验后再次核对复制件并原子归档到 `docs/05-review/round-01/submissions/Rxx/attempt-NN/`。内容相同允许重查，不同则保留旧档并报错。工作空间已清理时直接校验已有归档。报告沿用模板中的独立“评审者”和“结论”行，选定一个中文结论。R07 矩阵每行第一列放一个需求或验收编号。命令检查文件集合、基线、角色、结论、JSON Schema、问题编号对应及唯一性、P0 blocking、矩阵编号，并给出文件 SHA-256 和组合摘要。
3. 总协调逐条回查 DOC/章节/细节，核对 Markdown 中的等级、事实与推断、影响、建议和验证方式，检查无发现时的审查范围及限制。R07 还须逐行核对映射证据、缺失标记与门槛。验收的是交付质量，结论为“不通过”的专项报告也可验收。把人工验收意见留在回执记录中，将工具输出的 digest 登记到 acceptedDigest。
4. 七项 accepted 后运行 `python3 tools/review_round.py join`。它复算基线、角色包、每份产物摘要与七份验收记录，任何一项缺失或不符均返回非零。成功时输出七角色来源索引，总协调可将成功输出存为本轮 `join-index.json`。成功后再发布文件，避免把失败时的空输出当作汇聚结果。
5. 总协调在 `round-01/` 编写 `summary.md`、`issue-register.md`、`traceability.md`、`decision-requests.md`。按根因归并并保留每个原始 ID 和归档路径，列出冲突证据、适用条件、待验证项与需负责人取舍的方案。需求追溯引用 R07 原矩阵，标出综合分析新增的依据。问题登记、ADR 分别沿用既有模板。负责人批准后将决策放入 `decisions/`。
6. JOIN 只开启综合分析。整改另建版本并关联批准的 issue/ADR，复审记录验证证据。P0 关闭、P1 已解决或获批准延期并有验收计划后，再由负责人决定冻结和后续开发。

总协调仅在已保存回执、归档文件和校验摘要并确认无需原始过程证据后清理对应工作区。失败证据先行留存。
