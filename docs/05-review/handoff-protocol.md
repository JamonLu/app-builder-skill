# 评审输入输出与交接协议

## 输入契约
`baseline-manifest.json` 记录四份源文档路径及 SHA-256；`review-rules.md`、`handoff-protocol.md`、对应角色文件和 `schemas/review-report.schema.json` 为公共运行指令。实例只能读取以上白名单（以及 R07 所需空追溯模板）。独立会话需要手动附加相应文件，Codex 独立工作区应仅复制允许的文件。

## 输出契约
每个实例在独立目录写入 `<角色>-report.md`、`<角色>-issues.json`；R07 额外输出 `<角色>-traceability.md`。JSON 顶层含 baselineId、reviewer、conclusion、scope、issues、limitations。问题 ID `Rxx-NNN`，证据必须关联 DOC-01—DOC-04 的章节；标注 findingType、severity、blocking、impact、recommendation、alternatives、verification。未发现问题亦需报告。

评审 JSON 使用 `schemas/review-report.schema.json`，Markdown 使用 `templates/review-report-template.md`。每个实例提交前自查 ID 唯一、引用准确、基线一致、P0 blocking=true。角色不得写入汇总清单或覆盖其他报告。

## JOIN 规则
总协调获取七份报告后检查角色是否齐全、基线一致、引用可定位、JSON 合规及 Markdown/JSON 对应。按根因合并重复问题，保留原 issue IDs；意见冲突显式记录，不以多数投票代替证据。生成综合报告、问题登记、需求追溯及待决策事项。

## 整改与复审
整改输入是批准的 issue/ADR，而非其他 Agent 对话；明确目标文档、变更范围、责任者、验收证据。新版本记录旧基线和变更，不覆盖旧文档。复审提交 `verified/further-work/accepted-risk` 等状态、证据和结论。最终由项目负责人决定冻结。

## 执行限制
当前仅提供文件协议，不包含自动调度代码、已部署 Agent、真实权限策略或评审结果。独立实例可通过不同会话模拟；实际并行运行取决于使用环境。
