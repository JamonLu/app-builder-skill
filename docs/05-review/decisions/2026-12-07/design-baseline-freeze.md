# 智造 Skill V1.0 正式设计基线登记

**项目负责人已批准冻结 ZZ-V1.0-R01-REV03，设计评审结束，项目进入研发准备阶段。** 负责人于 2026-12-07T00:13:16.991+08:00 接受最终准入结论 A。本次批准覆盖设计冻结和研发准备；M1 功能研发授权留待后续决定。[负责人授权原文](freeze-authorization.md) · [最终准入报告](../../i02-review/admission.md) · [正式状态台账](../../round-01/state.json)

## 冻结对象与核验

| 登记项 | 结果 |
|---|---|
| 冻结对象 | [ZZ-V1.0-R01-REV03 送审包](../../packages/i02-review/ZZ-V1.0-R01-REV03-input.zip)，27 个成员 |
| ZIP SHA-256 | `a584ecbee54a3379a4ff9ede05437561b94b17fd2d08027a4bd9c755a80c0dea` |
| 成员清单 SHA-256 | `3f6898912a1e90d1be1266b2af64d2c92778aadb14e4409bb45c97b30685500c`，对应 [manifest.json](../../revisions/ZZ-V1.0-R01-REV03/manifest.json) |
| 核验动作 | 独立重算 ZIP 摘要，校验 CRC、成员名称及唯一性。26 个内容文件逐件核长度、SHA-256 和工程内原件字节；第 27 件为清单自身，其字节和摘要另与送审记录核对。 |
| 授权来源 | 本项目负责人在原协调聊天发送的《智造 Skill V1.0 — 正式设计基线冻结授权》。正式台账保存聊天标识、授权时刻、授权原文及本次登记的路径。 |
| 登记依据 | [原包摘要登记](../../packages/i02-review/checksums.json) · [R05、R07 汇聚验收](../../i02-review/join-index.json) · [冻结前正式台账原件](state-before-freeze.json) |

以下相对路径均指向已核验的 REV03 内容。核心文档中的原稿版本和送审状态按编写时点保留；生效组合及负责人批准时间以本登记和上述包摘要为准。

## 权威方案与研发资产

| 研发活动 | 权威入口及用途 |
|---|---|
| 确定范围及用户可见行为 | [DOC-01 需求](../../revisions/ZZ-V1.0-R01-REV03/DOC-01.md)与[86 项需求及验收追溯矩阵](../../revisions/ZZ-V1.0-R01-REV03/traceability.md) |
| 确定架构、数据流和职责 | [DOC-02 技术](../../revisions/ZZ-V1.0-R01-REV03/DOC-02.md)与[ADR-01 至 ADR-08](../../revisions/ZZ-V1.0-R01-REV03/ADR.md) |
| 领取任务及核对里程碑 | [DOC-03 实施](../../revisions/ZZ-V1.0-R01-REV03/DOC-03.md)与[39 张任务卡、73 条显式依赖及阶段退出集合](../../revisions/ZZ-V1.0-R01-REV03/tasks.md) |
| 建设测试及开展 Eval | [DOC-04 测试与评估](../../revisions/ZZ-V1.0-R01-REV03/DOC-04.md)、[90 条权威设计用例](../../revisions/ZZ-V1.0-R01-REV03/case-register.md)、[135 条旧行为对照](../../revisions/ZZ-V1.0-R01-REV03/legacy-cases.md)、[I-02 五组独立预期](../../revisions/ZZ-V1.0-R01-REV03/i02-expectations.md) |
| 生产与消费过程资产 | 版本 1.1 的 [semantic-model](../../revisions/ZZ-V1.0-R01-REV03/contracts/semantic-model.schema.json)、[app-plan](../../revisions/ZZ-V1.0-R01-REV03/contracts/app-plan.schema.json)、[validation-result](../../revisions/ZZ-V1.0-R01-REV03/contracts/validation-result.schema.json)；生产者、消费者、联合约束及正反例见[契约说明](../../revisions/ZZ-V1.0-R01-REV03/contracts/README.md) |
| 实施验收 | [冻结稿的 35 项取证义务](../../revisions/ZZ-V1.0-R01-REV03/verification-backlog.md)及[研发阶段承接记录](implementation-handover.md)。35 项全部为 IMPLEMENTATION_PENDING，实际验证通过数为 0。 |

## 冻结后的设计变更与审批

1. 需要调整冻结的需求、方案、契约、任务、用例、独立预期或技术决策时，在现有决策目录登记日期、提出人、当前基线及摘要、原因与证据、受影响的需求/任务/用例/契约/ADR、拟改内容及对验收和里程碑的影响。
2. 在新的修订目录形成候选差异，保留原件、原预期和历史执行结果。将差异和拟生效范围交项目负责人决定；决定记录中保留批准、退回或延期的内容、时间及授权出处。涉及验收预期的变动同时遵循 DOC-04 的业务/独立测试审签与复算要求。
3. 负责人批准替换基线后，为新修订登记清单、包摘要、生效日及其替代关系，同步更新[版本索引](../../VERSION_LOG.md)、正式台账和 HANDOFF。批准生效前，继续以本登记的 REV03 为准。核验发现同版本字节与清单不符时，以登记包核查并记录差异，验收使用已核验的字节。
4. 研发实施、测试运行与 Eval 结果按任务卡及用例在后续执行记录中追加。对失败、缺测和待裁结果保留原观察、运行版本和证据引用；影响冻结设计的调整再进入上述审批流程。

## 研发准备交接

负责人本次允许进入研发准备阶段。下一决策为确认研发工程建设方案。方案应以冻结任务、用例和上述实施义务为输入，标明拟开展的工程工作与实际取证安排。当前停在负责人确认该方案的节点。Git 初始化、M1 功能研发和研发 Agent 调度均未获本次授权。[项目接续](../../../../HANDOFF.md)
