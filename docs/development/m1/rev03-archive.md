# REV03 完整架构研发归档

依据负责人「现有版本保留及 API 驱动精简版调整」的授权，原 M1 于 2026-12-07 22:34（北京时间）暂停派单、执行和合入，恢复需另行授权。

| 项目 | 登记 |
|---|---|
| 暂停时的集成提交 | `a001cd1c375017c7a230606a3043f0c5bd525bf0` |
| 独立归档分支 | `archive/rev03-m1-20261207-223422` |
| 研发归档标签 | `archive-rev03-m1-20261207-223422` |
| 正式冻结设计标签 | `ZZ-V1.0-R01-REV03` |
| 正式冻结包 SHA-256 | `a584ecbee54a3379a4ff9ede05437561b94b17fd2d08027a4bd9c755a80c0dea` |
| 受控归档编号 | `rev03-m1-20261207-223422` |
| 工作区 | 24 个 Worktree，1,490 个工作文件条目，记录各自 HEAD、待提交状态和归档摘要 |
| 外部证据 | 4,257 项带摘要的原位引用，继续按原访问权限管理 |

受控归档包含暂停记录、暂停时的 Git 引用清单、可离线验证的 Git bundle、每个 Worktree 的工作区归档和外部证据索引。工作区索引 SHA-256 为 `a5067cd65dce82e10a984ae71a93a7ed069e78006c2cd3f16cf016a348ef89aa`，外部证据索引 SHA-256 为 `dc60e3a0dc86b128b843bc8b3314d52fd0c5f0e0493b9f47d9d7b9d25655c476`。本地受控归档入口登记在 Git 排除的 `.workspace/development/rev03-archive-location.json`。受保护内容和原始执行记录沿用已有存储和访问控制。

暂停时 M1 共 20 项，9 项 DONE、2 项 VALIDATING（T02.04、T04.04）、9 项 PENDING。39 张正式任务卡、原状态、分段回执及 35 项实施取证义务承接见[研发状态](../state.json)、[分段台账](segments.json)和[实施待验登记](implementation.json)。静态打包与验证候选分别留在 `task/T06.08-static` 和 `task/T07.03-static-input`，各自工作区的未提交尝试一并保存。水文动态页已取得 [Real 预验](T06.04-hydro-real-preview-actual.json)，正式签收及生成环境退出后的复开仍待验证。
