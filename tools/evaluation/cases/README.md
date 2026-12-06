# WP00 用例登记与证据核对

本目录在 M1 基线 `ZZ-V1.0-R01-REV03` 下提供 T00.01 的单次 JSON 命令行工具。Python 3.9 及以上即可运行。每次从标准输入读取一个 UTF-8 对象，向标准输出写一个对象。业务结果（含拒绝）退出码为 0，非法输入为 `{"error":"INVALID_INPUT"}`，退出码为 2。

```sh
python3 -I -S -B cli.py --controls /controlled/run/controls.json < request.json
python3 -I -S -B test_public.py
```

## 从登记清单生成请求

`registry.json` 的 `cases` 保存三条用例的任务、模块、类型、版本、预期与策略引用。把待检条目放入请求的 `cards`，指定 `"op":"register"`。可传 `"filter":{"module":"MOD-09","version":"M1-T00.01-v1"}`，省略条件即匹配全部已登记条目。按报告中的 caseId、task、module、version 和 expectationRef 可回查受控登记。拒绝原因附原始输入下标。

执行者从既有受控来源取得只读控制文件，并通过 `--controls` 传入其路径。文件根对象须有 `expectations`、`policies`、`receipts` 三个数组，空集合写作 `[]`。独立测试方提供 expectations，每条包含卡片五个绑定字段及 `"producerRole":"independent_test"`。引用按完整字符串精确匹配。清单使用 approved.json 的套件引用加 `#TC-001` 或 `#TC-056` 标识套件内的单条预期，TC-072 使用该版独立业务预期引用。由独立方提供对应的条目后方可登记。清单本身仅作索引。独立方保管 TC-072 的原样、答案、依据并执行复算。变更业务口径或预期时，由相应岗位审批、记录清单版本变更并重新核算基线。

## 核对五类副本

每次请求使用 `op`（`check` 或 `dispose`）、UTC 整秒 `asOf`、`actor`（id、role）和 `copy`。由受控调用方提供已核验的人员身份及时间。copy 指明 run、copyId、kind、policyRef、policyVersion、authority、purpose、owner、ownerRole、startEvent、startedAt。check 另传合成标记对象 content。各次调用相互独立。

数据授权方在既有系统审批每个副本的策略。执行者从该系统取得以上绑定字段以及 approved、recipients（具体 id 和 role）、minimal（审核后的字段和值）、retainHours、action 和 targets。将完整策略写入控制文件的 policies。请求中的 policyRef 和 policyVersion 须精确指向该运行及副本的策略。清单中的 policyRef 指向签核套件，实际副本使用批准方分配的绑定值。

| kind | minimal 字段 | ownerRole / startEvent | action |
|---|---|---|---|
| log | runTag、eventTag、summaryTag | executor / written | purge_log |
| screenshot | assertionTag、maskedCropTag | quality / captured | delete_image |
| score_input | sampleTag、outputTag、anchorTag | independent / exported | reclaim_score |
| failure_report | assertionTag、diffTag、evidenceRef | quality / generated | purge_detail |
| dev_feedback | locatorTag、categoryTag、fixTag | independent / sent | recall_feedback |

源端先完成脱敏与裁剪。check 核对批准策略、具体接收人、到期时间和内容快照后返回最小内容。拒绝时仅返回状态与原因。到期边界为 startedAt 加 retainHours 小时。

dispose 由策略指定的负责人发起。物理删除、回收或撤回由既有受控存储执行。执行者将存储回执作为 receipts 传入，每条携带 run、copyId、policyRef、policyVersion、target、action、completedAt 和 receiptId。工具在到期前报告 RETAIN，到期后有目标缺有效回执时报告 PENDING。所有目标核齐时报告 DISPOSED 并按批准目标顺序给出各自首条有效回执号。该操作只核对元数据。

## 公开自测

`test_public.py` 自建合成卡片、策略和回执，在 CLI 入口核对退出码及输出。测试也在内存中改动一处到期判断，用同一边界断言检验该错误会被发现。自测材料用于 DEV-F 开发验证；独立评估由对应岗位记录。
