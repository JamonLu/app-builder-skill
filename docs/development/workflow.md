# 任务领取与合入

总协调在获准里程碑内从 tasks.json 确认任务、前置、用例及责任文件。正式工作使用 task/{taskId} 分支和独立 Worktree。不同任务的写入目录无交叉、互不依赖时可以并行；索引、SKILL.md、公共组件、打包白名单等共享文件指定一位合入人或顺序修改。并发参考为 M1 2–3、M2 3–5、M3 2–3、M4 按验收依赖。研发准备时的两张 PF 模拟单已归档。当前 M1 按正式放行记录和依赖就绪情况调度。

正式台账 state.json 与历史评审台账分开。PENDING 经依赖签收、合入回归及阶段放行进入 READY。派单和预期签收后记 IN_PROGRESS；自测提交候选后依次进入 REVIEWING、VALIDATING、MERGING。总协调只在验收候选进入合并提交且该提交回归通过后记 DONE。REWORK 保留失败候选及原因，基于新 attempt 回到 READY。BLOCKED 登记外部缺项、责任及恢复条件。tools/development/gates.py 提供 DAG、状态转换、依赖、候选回执和合入回归检查，台账由总协调单写。

派单列 task、attempt、岗位、原协调聊天和授权位置、基线、baseCommit、分支、Worktree、前置交付、授权读写、可用测试资料、验收适用项和交付物。回执列相同关联键、候选提交或待封存变更、执行者真实线程、实际自测及证据、阻塞与待办。完成、遇阻或切换前回报原协调聊天；跨聊天不可用时协调者收取独立执行回执并验摘要。

稳定分支 main，集成分支 develop。任务工作区的独立 .git 指针不授予共享对象库、refs 或其他工作区权限；协调者按授权文件清单封存研发交付的候选提交并执行合入。任务提交格式为 FEAT/FIX/TEST/REF/DOC/MERGE(Txx.xx) 加中文说明。准备决策和合成任务用 DEV-xx、PF 标识。重大设计/范围/验收标准变更、重大依赖引入、里程碑切换与发布均由负责人批准。

## 协调者操作入口

1. 从冻结任务登记读取目标卡和前置。运行 `python3 tools/development/gates.py docs/development/tasks.json` 核图。按入口批准、前置 DONE 和回归证据核查，再登记 READY。集成候选前取任务独立回执并检查 SHA。
2. 在独立受控的 attempt 目录准备 ticket.json。字段为 key、task、attempt、role、coordinatorChat、approvalRef、baseline、baseCommit、branch、worktree、read、write、candidates、instruction、expectedOutputs。in/ 放已批准的材料切片；expectedOutputs 包含 receipt.json。对需要 Python 自测的任务可设 pythonRuntime=true，调用 in/runtime/bin/python3 -I -S -B。
3. 使用 Python 3.11 在项目根按顺序调用 `tools/development/role_session.py prepare <ticket>`、实际 macOS 权限探测、`tools/development/role_session.py run <ticket>`、`tools/development/role_session.py collect <ticket>`。协调者对照工作树变更清单封存候选；用 git diff <baseCommit> <candidate> 准备独立只读审查包，仅分发必要文件。
4. 原始执行日志及独立样本留在受控库，版本库保存脱敏状态、提交及摘要。回执包含 role、task、attempt、candidates、child、result、summary、evidence；验收人逐项核交付和身份后才更新状态。不同任务并行时，集成目标只有一个写入者。

## 新派单的执行配置

新派单固定使用 `gpt-6.2-sol/high`。派单程序通过本机 Codex 模型目录核实该组合，再为独立父线程及岗位子线程封存配置快照。单次受测也核对实际模型、推理等级和响应。回收时以原派单快照核验，已签发任务沿用当时配置。组合未获本机支持、运行取值不符或证据缺失时，按派发或取证异常处理，保留原尝试并记录原因。派单拒绝岗位级模型覆盖及自动回退。

文件与摘要校验、确定性测试、构建和结果计数优先运行已有程序。独立岗位核验候选、程序输入输出及异常，开放性判断和 Skill 能力评估沿用已签审的独立路径。
