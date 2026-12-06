# 工程变更记录

## 2026-12-06 · V1.0 开发前准备

- 建立长期工程根目录 app-builder，保留原始送审快照、初始化报告、真实预检证据及全部角色输入包。
- 第一轮评审工作区统一为 `.workspace/review/round-01/`，分发包归入 `docs/05-review/packages/round-01/`。
- 落实 Astra 父线程及专项模型配置，采用 macOS 受限执行；角色收件与 JOIN 使用新目录并保留每次尝试的证据。
- 发行状态为准备中。正式评审、Skill 研发与版本发布分别按负责人授权推进。

## 2026-12-06 · 第一轮独立评审与综合评审

- 负责人在本轮协调聊天确认 ZZ-V1.0-R01 四份快照并授权启动。七个独立角色通过本次 macOS 权限核验并完成专项评审。
- 15 件产物及七份回执验收，JOIN 通过。综合材料归并 58 条原始发现为 39 项，追溯 86 个需求或验收编号，提出八组待决策事项和建议整改任务。
- 工程接续状态为等待项目负责人决策。[综合报告](docs/05-review/round-01/summary.md) · [正式台账](docs/05-review/round-01/state.json)

## 2026-12-06 · 第一轮决策与方案整改

依据负责人 D-01 至 D-08 的决定，形成独立修订稿与第二轮候审输入包。当前处于文档交付、等待复审授权节点。[修订索引](docs/05-review/revisions/ZZ-V1.0-R01-REV01/README.md) · [差异与工程核对](docs/05-review/revisions/ZZ-V1.0-R01-REV01/changes.md)

## 2026-12-06 · 第二轮定向整改

已由 ZZ-V1.0-R01-REV01 形成独立候审快照 ZZ-V1.0-R01-REV02。保留两轮评审原件，更新 22 项设计处置、三份过程契约、任务与用例追溯、待实施取证及定向输入包。项目停在负责人确认快照与授权定向复审的决策点。[整改报告](docs/05-review/revisions/ZZ-V1.0-R01-REV02/remediation-report.md) · [交接](HANDOFF.md)

## 2026-12-07 · 正式设计基线冻结

负责人批准冻结 ZZ-V1.0-R01-REV03，并将项目阶段切换为研发准备。35 项实施待验保留原任务、责任和证据要求。[正式冻结登记](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md) · [实施承接](docs/05-review/decisions/2026-12-07/implementation-handover.md)

## 2026-12-07 · 研发准备与真实协作预检

完成本地 Git、DEV-01 至 DEV-07 规范、正式 DAG 登记、岗位配置与合成 Eval 入口。两张独立模拟单在受限 macOS 环境完成，首版缺陷和集成回归失败均有留证。七组验收通过，演练标签指向 `f64f6540784b`。正式任务等候 M1 授权。[验收报告](docs/development/preflight/report.md) · [研发台账](docs/development/state.json)
