# WP00 测试数据与只读 Mock

基线为 `ZZ-V1.0-R01-REV03`，公开清单版本为 `M1-T00.02-v1`。从本目录运行 Python 3.9 及以上版本。入口遵循 T00.01 的单次 UTF-8 JSON 标准输入和标准输出约定。业务结果含拒绝均退出 0，非法请求或文件错误返回 `{"error":"INVALID_INPUT"}` 并退出 2。

`registry.json` 的三张卡片使用 WP00 的 caseId、task、module、version、expectationRef 与 policyRef 字段。独立方可用前序工具的 `register` 入口提交这些卡片，配套提供与卡片绑定一致的受控 expectations 和已审批策略。索引中的 T00.02 引用是交接标识，实际绑定、预期内容和签核记录由相应岗位在受控库提供。

## TC-002 家族分区与替换

`families.json` 登记各族起始分区，`samples.json` 把原样、改名、嵌套样本绑定到同一 familyId，并附公开合成示例。实际使用时，数据负责人确定家族归属及替补来源，将同版的两个索引放入授权目录，通过 `--catalog DIR` 指定。受控索引只需对象标识与分区元数据。状态数据库通过 `--state FILE` 指向已有授权目录中的文件。首次调用建立修订 1。

```sh
python3 -I -S -B cli.py --state "$RUN_DIR/families.sqlite" <<'JSON'
{"op":"stats"}
JSON
```

以下每行各作为一次标准输入，使用同一 `--state` 文件。在公开清单上，第一条会因跨区拆分而拒绝，第二条把整族分到基准区，第三条从修订 2 暴露一个保留区成员。

```jsonl
{"op":"partition","version":"M1-T00.02-v1","baseRevision":1,"assignments":{"dune-renamed":"benchmark"}}
{"op":"partition","version":"M1-T00.02-v1","baseRevision":1,"assignments":{"dune-original":"benchmark","dune-renamed":"benchmark","dune-nested":"benchmark"}}
{"op":"expose","version":"M1-T00.02-v1","baseRevision":2,"sampleId":"coral-nested"}
{"op":"stats","revision":2}
{"op":"stats"}
```

`assignments` 是按 sampleId 提交的变更。其余成员继承原位置。所有成员在合并后须同区。开发区成员已向开发暴露，进入开发区的家族不能再计入独立统计。整族从基准区或保留区直接转入开发区时，`partition` 拒绝整批变更并返回 `use_expose`。此时可用同一修订和该族任一 sampleId 提交 `expose`，由原独立区接收替补或登记待补。基准区家族不能转为保留区家族。变更核对目录版本与 baseRevision，在一个 SQLite 事务内生效。拒绝时保留此前有效修订。所有调用方共用同一份受控状态。

`expose` 将成员所在家族标作 retired，再从从未分配的 reserve 中按 familyId 排序取首个家族补入原区。在上述修订 3 中，coral 整族退出，elm 从 reserve 补入 holdout。暴露预备族时直接从池中退出。没有预备族时仍立即退出，`pendingReplacements` 显示待补家族及分区。负责人确认一组样本来自新的业务家族后，可用以下结构补入，baseRevision 取当前值。

```json
{"op":"supplement","version":"M1-T00.02-v1","baseRevision":4,"retiredFamilyId":"coral","familyId":"quartz","sampleIds":["quartz-new"]}
```

`stats` 返回当前或指定修订的成员关系、清单和事件。独立统计在 `independent.benchmark`、`independent.holdout`、`independent.total` 中分别给出家族数和样本数。比较暴露前后修订的 families 与 event 可核对退出族及替补来源。

## TC-003 实际调用与请求记录

`mock-contract.json` 含版本、运行模式、只读响应 fixtures 和按调用次序排列的 scenarios。公开的 by-query 与 by-json 场景读取同一份 fixture。独立方可通过 `--contract FILE` 从授权位置加载自己的版本。CLI 把每条输入构造成 Python 标准库 Request，再经进程内的 `ReadOnlyMock.open(request)` 执行。该入口从实际 Request 提取方法、URL、头部和正文，接收 GET 及只读 POST 查询，运行模式固定为 Mock。

```sh
python3 -I -S -B cli.py --trace "$RUN_DIR/public-query-01.json" <<'JSON'
{"op":"mock","runId":"public-query-01","scenario":"by-query","requests":[{"method":"GET","url":"https://fixture.invalid/v1/tiles?tile=blue"}]}
JSON
```

每次运行以新文件保存原始记录，`--trace` 必须是运行所有者授权证据目录中的空闲路径。查看其中的 `calls` 数组即可按顺序核对实际次数及每次调用。各项记录含原 URL、规范地址、方法、query、headers、解析后的 body、原始正文 wireBody 和实际 response。响应相同也照常核对请求差异。

规范地址包含协议、主机、非默认端口和路径。协议与主机转为小写，去除默认端口，空路径取斜线，路径区分大小写。查询参数单独按 UTF-8 解码，同名参数保留各值及顺序。头名称统一为小写。body 根据 Content-Type 解析为 JSON、表单或文本。JSON 保留值类型，表单值与查询值分别比较。无正文使用 null。标准输出报告用例、版本、模式和可定位的失配项。给开发的失败摘要摘取 caseId、version 和 mismatches。

## TC-080 单项证据

同一受控合成对象由协调方关联其对象标识、版本和授权配置。开发和获准独立岗位在各自的现有 macOS 配置下按授予范围实测，留存结果、脱敏审计引用与对应的角色和运行标识。由独立岗位核对两个记录指向同一版本对象，确认开发侧被拒和独立侧获准。公开仓库只登记用例。原始输入、独立预期、Mock 原始记录和双岗位权限证据沿受控渠道流转。

## 公开自测

```sh
DATASET_TEST_DIR="$RUN_DIR" python3 -I -S -B test_public.py
```

测试使用自建样本，在指定工作目录的临时子目录内运行真实 CLI。覆盖分区、生效历史、同时修改、暴露与替补、Mock 同响应异请求、参数位置和值、调用次数、证据文件防覆盖。TC-080 的岗位实测由受控单项记录交接。
