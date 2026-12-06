# I-02 单项最终处置

**DESIGN_RESOLVED。** REV02 最终评审提出的唯一开发前条件在 REV03 完成设计补正，R05、R07 分别对五组给出 PASS。处置仅关闭设计缺口。实际生成、运行、联调和大档完整性的收件按原里程碑执行。

| 五组行为 | 原来源与现行受测对象 | 独立预期与错误对照 | R05 | R07 |
|---|---|---|---|---|
| GEN-04 | 两份 GEN-04 → T08.07/TC-059、081；TC-035 独立验检查器 | 同一源资料实际生成并打开接收件。A=17、B=43，单改 A→19，B 仍为 43。B 也显示 17，或只交检查器夹具，均拒收。 | PASS | PASS |
| E2E-04 | DOC-03 的 TC-013/I-08 → TC-059；DOC-04 的 TC-012 → TC-081；成品均在 T08.07 | 主单 17+19 应得 36，错误关联得 53 即失败。有据的金额/日期可推断，无说明的 f01 保留原名、43、未知单位；文档和别名变体逐组核同一输入。成品自造金额标签或单位即失败。 | PASS | PASS |
| E2E-02 | DOC-04 → T08.13/TC-089，复用 TC-040 同次交付后 Real 查询 | 核收发标识或输入摘要、生成实际消费记录、签收文件、授权请求、响应路径与该次页面值。实际收到 A、却用人工 B 的成功页面拼证，拒签该上游。 | PASS | PASS |
| UTIL-02/UTIL-05 | DOC-03/04 → T04.01/TC-022；保留 TC-070 格式化、TC-023 联动 | 直接调用既有 data-utils 转换入口；类别/金额应按序为 (东区,17)、(西区,43)。交换数值、原样透传或只交组件正确截图均失败。 | PASS | PASS |
| CMP-06 | DOC-04 → T04.04/TC-063，复用 DOC-04 §10 大档 | 10 万行按原序均可达，页容量 50 时末页为第 2000 页，行号 99951–100000。界面总数正确但丢尾行、重复行或长文本尾标不可读，均失败。 | PASS | PASS |

R05 复核原动作、原输入与错误实现的判别条件；R07 独立反查旧行、需求、任务、用例、证据及发布依赖。两份回执均未提出新增实质性阻断。原问题的批准内容见[直接授权](authorization.md)，原始 B 裁定见[REV02 最终复审](../final-review/issue-results.md)。

R05 [报告](submissions/R05/attempt-01/R05-report.md) · [结构化结论](submissions/R05/attempt-01/R05-issues.json)；R07 [报告](submissions/R07/attempt-01/R07-report.md) · [结构化结论](submissions/R07/attempt-01/R07-issues.json) · [五组追溯](submissions/R07/attempt-01/R07-traceability.md)

[现行独立预期](../revisions/ZZ-V1.0-R01-REV03/i02-expectations.md) · [实施取证](implementation-pending.md) · [最终准入报告](admission.md)
