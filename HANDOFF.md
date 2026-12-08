# 智造 Skill V1.0 · 总协调接续

**当前分支为 API 驱动精简版 `codex/api-lite`，负责人已授权正式研发。** 水文月统计与 USGS 历史地震查询两个单文件均已通过 Chromium 实测和独立验收。用户本人收件待确认。[成品证据](docs/development/api-lite/acceptance.json) · [水文页面](.workspace/api-lite/deliveries/hydro/index.html)。[精简版方案](docs/development/api-lite/README.md) · [新版状态](docs/development/api-lite/state.json) · [REV03 归档](docs/development/m1/rev03-archive.md)

REV03 沿独立归档分支及快照保留。M1 暂停前为 9 项 DONE、2 项 VALIDATING、9 项 PENDING，静态和混合应用暂缓纳入新版首阶段验收。

## 2026-12-08 公共可视化与真实画像

ECharts、MapLibre 和公共 UI 资源在 `codex/api-lite` 通过合成样例浏览器实测。无参考图 A 组由模型选择大眼塘水库，13 个已授权只读请求均返回 HTTP 200，日期兼容补正后的实际交付件已独立验收。参考图 B 组由负责人暂缓。上一可用版本收在 `api-lite-20261208-local-accepted`。 [交付与取证](docs/development/api-lite/visual-validation.md)

## 2026-12-08 六轮去冗余文案验收与水库画像接口缺口分析

在 `92a790b`（于 [visualization.md](skills/app-builder/references/visualization.md)、[dynamic-html.md](skills/app-builder/references/dynamic-html.md) 与 [reservoir-profile.md](skills/app-builder/references/designs/reservoir-profile.md) 落地界面去开发说明/审计口径规则，暂不改整体布局模板）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `795.32s`，产物 `f731da6e...`）。视觉检查确认业务卡片已彻底去除 `来源 · xxx`、`已加载本页 N 条`、`时效待核实`、`源时区未知`、`高程基准待核实`、`GUID 用于关联业务表` 等冗余说明（技术口径外置至 `selected-api.json` 的 `displayNotes`），首开保持零网络，查询后成功加载 6 张 `JX_ImageMap_4547` 真实高清卫星影像瓦片（HTTP 200、0 失败），1440px/390px 零溢出且支持真实第 2 页翻页。诚实记录 `--label 01` 自动化检验 `18/20 PASS`（因本轮产物手写原生 `<canvas>` 未内联 `echarts.min.js`，导致 `chartRendered` 与 `check_reservoir_values.py` 失败，且日雨量 `0` 位于默认未激活的 `雨量` Tab），另残留 `防洪高水位 -1 m` 与默认实时单点曲线待下轮联动布局调整时一并修正。同步全量排查 OpenAPI `422` 路径与实测响应，沉淀 [水库画像接口与数据缺口梳理](docs/development/api-lite/reservoir-profile-api-gap-analysis.md) 与 [六轮报告](docs/development/api-lite/stability-round-06.md)。

## 2026-12-08 五轮水库实时卫星影像底图与稳定性测试

在 `b21fc37`（补充本地演示特批底图令牌规则、特征水位 `< 0` 哨兵值剔除与四项身份直显规范）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `851.01s`，产物 `e671ce9a...`）。页面首次打开保持零网络；点击查询后成功申请 1 次短期令牌并加载 6 张 `JX_ImageMap_4547`（`EPSG:4547`）真实高清卫星影像瓦片（HTTP 200、0 失败），红色工程中心点精准落在大眼塘水库大坝闸口、虚线外包框完整覆盖主库区。补齐 `verify_reservoir.py` 对 `runtimeBindings` 的支持后，Playwright `--label 02`（**20/20 PASS**）与 `check_reservoir_values.py --label 02`（**7/7 PASS**）双双通过，桌面（`1440px`）与 390px 移动端（`390px`）均零溢出。后续上线前需切换为后端/网关免密瓦片转发或宿主动态令牌，另记录 SVG 仍残留 `防洪高水位 -1 m` 哨兵值待按需清理。[五轮报告](docs/development/api-lite/stability-round-05.md)

## 2026-12-08 四轮 MapLibre 6.21 与水库稳定性测试

在 `b3eba15`（内置地图引擎升级至 [maplibre-gl-6.21.0](skills/app-builder/assets/vendor/maplibre-gl-6.21.0/) + [proj4-2.23.0](skills/app-builder/assets/vendor/proj4-2.23.0/)、升级 [inline-html.py](skills/app-builder/scripts/inline-html.py) 与空间/水位规范）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `787.82s`）。产物 `98dcb268...` 成功将 MapLibre 6.21.0 ESM + Worker + `proj4` 内联进严格 CSP 单文件，并在无底图画布上真实绘出大眼塘水库主档中心点与 `low_left~up_right` 外包参考框；Playwright `--label 05` 取得 **19/20 PASS**（桌面 `1440px` / 移动端 `390px` 零溢出、移动端 SVG 留白修复、Real/Mock 真分页与曲线/水雨情数值全一致），唯一未过项为 `basemapRendered: false`——因模型优先执行 [SKILL.md](skills/app-builder/SKILL.md#L14)“凭证不进入 HTML”红线，未将 `auth.txt` 中的测试账密写进静态页面而回退为无底图。后续建议引入本机轻量免密代理或显式运行时注入后再复测影像出图。[四轮报告](docs/development/api-lite/stability-round-04.md)

## 2026-12-08 三轮水库设计规范与稳定性测试

在 `709603e`（引入水库画像设计规范 [reservoir-profile.md](skills/app-builder/references/designs/reservoir-profile.md)、补充 `SKILL.md` 浏览器自检与防溢出指引、升级水库独立验证为 `playwright-core`）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `792.66s`）。补齐 `verify_reservoir.py` / `reservoir-playwright.mjs` 对两跳站码绑定（`st_guid`）的支持并兼容双 Y 轴图系列匹配后，同一份 HTML（`550b3d50...`）在 Playwright `--label 02` 取得 19/19 **PASS**：桌面（`1440px`）与移动端（`390px`）均零溢出，Real `pageNo=2` 翻页、Mock 负毫秒/翻页及身份/水位库容/水雨情数值全部一致；另记录空白占位地图触发旧口径 `mapCanvases==0`、`防洪高水位 -1` 哨兵值未兜底等 2 项视觉细项。[三轮报告](docs/development/api-lite/stability-round-03.md)

## 2026-12-08 二轮水库稳定性测试

固定 `bcecd3a`（移除 `scripts/openapi.py`，增加接口级服务端分页与日期负毫秒格式化约束）与 Sol/high，仅对水库画像 `reservoir-A` 开展单次独立生成与验证（放开 `pageNo=1..3`）。Real 真实 `pageNo=2` 翻页、主档 `comp_date` 负毫秒（`-418204800000`）及 Mock 边界/数值核对均 PASS；暴露出加载宽表后桌面（`1979px`）与 390px 移动端（`1153px`）横向溢出缺陷，综合判 `FAIL` 并完整归档。当前等待负责人确认下一轮是否定向补充防溢出约束。[二轮报告](docs/development/api-lite/stability-round-02.md)

## 2026-12-08 首轮稳定性测试

固定 `api-lite-stability-baseline-20261208` 和 Sol/high，各独立生成一次的四例均有 HTML，已完成本轮浏览器验证。保留地图测试驱动首次断言失败和同一产物补验记录。当前等待负责人确认下一轮定向优化，运行态 Skill 保持在本轮基线。 [首轮报告](docs/development/api-lite/stability-round-01.md)

## REV03 暂停前研发记录

负责人已批准所有研发岗位、总协调、独立派单父线程、被测执行及独立 Eval 统一使用 `gpt-6.2-sol/high`。本机模型目录已核验，后续新派单执行统一策略，原派单按封存配置收尾。历史 Eval 保留原模型标记，Sol 校准及评估单独登记。[岗位配置](docs/development/agent-roles.md) · [派单核验](docs/development/workflow.md) · [Eval 规则](docs/development/evaluation.md)

Sol 定向校准以完整签审规则核定 4/4 项，硬失败对照无漏判。另一个 Sol 受测接口资料样本未明确索取 HTTP 方法及参数位置，对该次产品观测判 FAIL。历史 T02.03 的签收仍关联原候选及配置。[定向校准](docs/development/m1/sol-eval-calibration.json)

水文动态源码已通过独立验收。同摘要装配页实际 Chrome Mock 通过，Real 授权查询预验取得 HTTP 200 和 1 条记录，页面四个字段与独立查询一致。正式用户签收、生成环境关闭后的复开及原 M1 端到端仍按冻结条件验收。[Mock 实测](docs/development/m1/T06.04-hydro-fixed-source-mock.json) · [Real 预验](docs/development/m1/T06.04-hydro-real-preview-actual.json)

负责人已批准 T06.08 一次 TC-066 定向修正和原断言复验，也批准 T02.04、T04.06 仅在原合入提交补必要回归。这三项已并行启动。

T06.08 第六候选已通过安装锁校验并拒绝越界资源。独立复验发现原签下拉选项插入仍被拒；负责人已批准第七候选，仅修本地选项插入和失败记录的资源锁摘要。T07.03 第四候选发现携出授权和必查模式缺口，负责人批准第五候选，严格复验并保留缺证状态。[分段台账](docs/development/m1/segments.json)

T02.04 原合入提交 `5d73b16a548f` 的 Sol 回归为 4/5。别名更新场景给出了正确答复，没有写出正式语义交接文件。已有独立结论和事件记录保留。第二候选开发自测通过，开始独立审查。[原合入回归](docs/development/m1/T02.04-integration-regression-sol.json)

T04.06 原合入提交 `f03e9f967c80` 的 53 项回归和独立取证已通过，任务登记 DONE，已解锁 T04.04。另获批准的固定四列匿名只读请求在独立候选通过了 84 项复跑和 13 项补充验收，正式入口加入同次生成证据。[原合入审核](docs/development/m1/T04.06-integration-regression-readback-sol.json) · [分段台账](docs/development/m1/segments.json)

动态维修工单的具体源码及 Mock 交互通过独立样例验收，验证首开零请求、主动查询一次、重置零请求与上次条件复查。正式打包仍暂停合入，真实业务接口与最终交付由原门禁验收。[生成的源码](.workspace/development/m1/outputs/dynamic-repair-orders/6ae1e52889f4/index.html) · [浏览器实测](.workspace/development/m1/outputs/dynamic-repair-orders/6ae1e52889f4/mock-browser-result.json)

T02.03 已合入 `d415df48d298` 并完成原 7 例与关联入口的回归，包含 F4D 既有合入证据的独立运行时复算。T02.04 与 T04.06 现可按冻结 DAG 推进。[正式接口验收](docs/development/m1/T02.03.json)

T06.02 静态应用计划第六候选 `f4cb1fe3d11b` 已由独立测试、Review、Eval 和验收签收。原签 11 项全部通过，包括缺字段、日期、零行空态、错误绑定和授权约束。已从正式入口生成巡检工时实例，三行共 15 个原始值及其绑定通过独立核对。静态语义路径分段 `3f50a099f3a0` 已签收。T06.03 静态源码首候选 `827306b756fb` 已通过独立测试、Review、正式入口三次 Eval 和验收。巡检工时实际源码位于 [.workspace 业务源码](.workspace/development/m1/outputs/inspection-hours/source-827306b756fb/src/index.html)。负责人决定暂缓合入 T06.08 第四候选，原失败和预览保留。验证器候选 `a48fb15` 已完成开发自测，可用已独立签收的巡检页样本继续隔离验证。静态正式交付待打包安全门禁。[研发台账](docs/development/state.json) · [分段台账](docs/development/m1/segments.json)

动态接口资料、语义模型、请求工具和查询面板已分段签收。组合计划候选 `6f13e9af393c` 的原 11 项与视图引用正反对照已通过独立测试。独立 Eval 在同候选及其父版本发现合法时间带一位小数秒时会被拒绝，第四候选 `5bad4f86ca54` 的小数秒补正、原 11 项、视图引用和候选字节已独立复验通过。完整动态计划仍有请求触发和参数依据缺口，第五候选的查询、重查及空条件独立实测通过，Eval 仍发现规划取用请求组件接口的问题。负责人批准仅补接口说明并复验，第六候选 `6c429ec9bcdc` 已封存，两段计划签锁程序与第五候选逐字节一致。水文月统计已有接口与浏览器实查，最终动态 HTML 的 Real 验收待执行。[分段台账](docs/development/m1/segments.json) · [接口实查](docs/development/m1/real-status.json)

F4D 澄清交还顺序后的独立正式复验结果为 PASS。第五候选已重新合入，原 13＋6 例合入回归通过，T08.03 已完成。[实际执行及回归](docs/development/m1/TC-080-handoff-formal.json)

## 目标与送审输入

V1.0 接收人工、查数 Skill 或其他查询 Agent 提供的静态数据、接口文档或样本，按已确认的网络、认证和接口授权前提交付单份 HTML。研发态维护方案、评审、测试、评估和发布资产。运行态资源从任务分支验收后合入 `skills/app-builder/`。[工程说明](README.md)

基线 `ZZ-V1.0-R01` 包含 DOC-01 需求、DOC-02 技术、DOC-03 实施、DOC-04 测试与评估，均为负责人确认的 V1.0 首轮送审快照。原始基线清单 SHA-256 为 `3373762550479553a2a490bfb092b0d5af37c22bf9680fb9b3557cd96eb05e12`，四份方案的完整 SHA-256、路径和字节数见[基线清单](docs/05-review/baseline-manifest.json)。七份 ZIP 是同轮派生输入，原件与[固定摘要](docs/05-review/packages/round-01/checksums.json)一起保存。

## 已确认的决定

- 历史设计评审的模型统一为 `gpt-6.2-astra`。总协调、干净父线程、综合评审用 xhigh，R01–R07 专项用 high。角色按需求、技术架构、工程架构、实施、测试与 Eval、安全与可靠性、一致性与追溯分工。当时配置见 `ZZ-V1.0-R01-REV03` Git 标签。[执行手册](docs/05-review/execution-guide.md)
- 首轮采用 macOS 受限 CLI。每角色有干净父线程，按角色名以空父历史派生一个专项子 Agent。共同准入后各自独立；总协调回收七份验收回执后 JOIN。负责人无需创建专项聊天。[执行手册](docs/05-review/execution-guide.md)
- 每次尝试使用独占的 `.workspace/review/round-01/Rxx/attempt-NN/{in,out}`。沙箱实际限制读写。收件及人工验收证据归档在 `docs/05-review/round-01/`。Linux namespace 兼容问题独立跟踪，本轮使用 macOS。
- 使用长期工程根名 app-builder，旧目录保留历史快照。此项记录首轮时的状态。负责人随后以 DEV-01 批准独立本地 Git，当前 `develop` 承接 M1 集成。

## 已完成与证据

[初始化报告](docs/05-review/initialization-report.md)与[首轮真实 Preflight 报告](docs/05-review/coordinator-only/preflight-20261206/report.md)保留当时的结论和配置。当前机制以[正式工程调整与评审准入报告](docs/05-review/coordinator-only/migration-20261206/admission.md)为准，含迁移清单、哈希、真实调用、离线回归及待审工程差异。协调专用材料仅留在协调侧。

## 第一轮结果

R01–R07 均在 attempt-01 提交并通过专项验收。JOIN 复算七项 acceptedDigest 及 15 件归档。综合结论为**有条件通过**。58 条专项发现归并为 39 项（P1 35 项、P2 4 项），其首轮原始状态与证据已归档。综合矩阵覆盖 63 FR、11 NFR、12 AC。

- [综合评审报告](docs/05-review/round-01/summary.md)与[统一问题台账](docs/05-review/round-01/issue-register.md)保留根因、等级差异及全部原始编号。
- [综合追溯矩阵](docs/05-review/round-01/traceability.md)和[JOIN 来源索引](docs/05-review/round-01/join-index.json)可反查原始交付与校验摘要。
- [待决策事项](docs/05-review/round-01/decision-requests.md)和[建议整改清单](docs/05-review/round-01/remediation-tasks.md)各有八组。这两份文件保留首轮提出建议时的原文。当前决定及执行状态见下方修订版。

## 第一轮修订与第二轮送审快照

在本协调聊天中，负责人已就 D-01 至 D-08 作出五项 MODIFY 和三项 ACCEPT，授权方案文档整改。修订标识为 **ZZ-V1.0-R01-REV01**。四份方案、八组 ADR、39 项处置、86 项追溯、36 张任务卡、76 条设计用例、契约与正反例已随快照归档。[修订总入口](docs/05-review/revisions/ZZ-V1.0-R01-REV01/README.md) · [待实施验证与分期](docs/05-review/revisions/ZZ-V1.0-R01-REV01/verification-backlog.md)

[第二轮候审输入包](docs/05-review/packages/round-02/ZZ-V1.0-R01-REV01-input.zip)包含修订资料与来源四 DOC。其 SHA-256 为 `be08ae643ebeff5ce13c75c1fb2761691ae57bd89d1e502c2efcba590cb35c45`。[复审建议范围](docs/05-review/revisions/ZZ-V1.0-R01-REV01/review-input.md) · [修订清单](docs/05-review/revisions/ZZ-V1.0-R01-REV01/manifest.json)

负责人确认送审的快照及第一轮原始基线、报告、登记、执行证据均保留。上方修订件记载送审时状态；当前逐项结果见下表所引文件。

## 第二轮独立复审的历史结果

七个独立受限专项均在 attempt-01 完成，七项验收和 15 件原始交付通过 JOIN，217 份受保护材料复核一致。原 39 项中，20 项 REOPEN、17 项 IMPLEMENTATION_PENDING、1 项 DESIGN_RESOLVED（I-16）、1 项 DEFERRED_APPROVED（I-30）。新增 2 项 P1。已有 31 项实施待验记录中的 14 项须先补齐设计条件。

| 负责人接续入口 | 内容 |
|---|---|
| [完整归档](docs/05-review/round-02/README.md) · [JOIN](docs/05-review/round-02/join-index.json) | 七份专项报告和问题清单、输入摘要、执行回执与专项验收 |
| [综合报告](docs/05-review/round-02/summary.md) · [准入建议](docs/05-review/round-02/admission.md) | 八组决策对照、分歧裁定、冻结前须补正的设计条件 |
| [39 项结果](docs/05-review/round-02/original-issue-results.md) · [新增问题](docs/05-review/round-02/new-issues.md) | 两项新增的问题及四条专项提报的去重归属 |
| [追溯矩阵](docs/05-review/round-02/traceability.md) · [待实施验证](docs/05-review/round-02/implementation-pending.md) | 86/36/76 逐行复核与实施取证责任 |

第二轮独立复审完成时的决定与证据以 reviewRound02 和上述归档为准。本次后续授权与新快照见下节。

## REV02 定向整改与送审

负责人在[定向整改授权原文](docs/05-review/revisions/ZZ-V1.0-R01-REV02/owner-authorization.md)中确认通用 Skill 独立发布、Codex 首验、上游与平台各自集成，以及按用户需求和 App Plan 核验交互。通用 M4 的签发条件已从目标平台上线条件中分出。

- [REV02 总入口](docs/05-review/revisions/ZZ-V1.0-R01-REV02/README.md) · [22 项处置](docs/05-review/revisions/ZZ-V1.0-R01-REV02/dispositions.md) · [需求、任务与用例变更](docs/05-review/revisions/ZZ-V1.0-R01-REV02/changes.md)。86 项需求与验收条件、39 张任务卡、90 条权威设计用例。
- [实施取证清单](docs/05-review/revisions/ZZ-V1.0-R01-REV02/verification-backlog.md) · [定向复审建议范围](docs/05-review/revisions/ZZ-V1.0-R01-REV02/review-input.md)。原有 17 项实施待验继续保留；I-16 与 I-30 按既有决定接续。
- [定向复审输入 ZIP](docs/05-review/packages/targeted-review/ZZ-V1.0-R01-REV02-targeted-input.zip)含 67 个成员。SHA-256 为 `438be5872cece7f60484bb3fc5f15fabe1fd93481326601e032c24072fca86eb`。[快照清单](docs/05-review/revisions/ZZ-V1.0-R01-REV02/manifest.json)的 SHA-256 为 `a305e48728fac510d177280da7a13ae62c80f227b09addf5ad494c85a2e546c8`。

## REV02 最终定向复审结果

最终定向复审的七个专项均在 macOS 受限环境的独立父子线程完成。67 个包成员、七项收件、15 件正式交付及两份盲算均已核验，331 份受保护材料与授权启动时摘要一致。[复审归档](docs/05-review/final-review/README.md) · [JOIN 索引](docs/05-review/final-review/join-index.json)

22 项中 3 项 DESIGN_RESOLVED、18 项 IMPLEMENTATION_PENDING、1 项 REOPEN（I-02）。原 17 项继续实施取证，I-16 与 I-30 沿用原决定。没有新增问题，非阻断建议 1 项。[逐项结果](docs/05-review/final-review/issue-results.md) · [实施清单](docs/05-review/final-review/implementation-pending.md) · [一致性复核](docs/05-review/final-review/consistency.md)

I-02 的五组旧行为涉及生成字段绑定、复杂或缺元数据成品、选用上游到成品的同次关联、公共转换及大档表格完整性。冻结与 M1 正式准入建议暂缓至受影响验收对象和独立预期定向确认。当时停在负责人最终确认节点。[本轮台账](docs/05-review/final-review/state.json) · [正式台账](docs/05-review/round-01/state.json)


## REV03 局部补正及单项复核

负责人接受 I-02 的五组意见，同时授权局部补正后直接开展 R05、R07 单项复核。REV03 收录八个旧行为来源行的补正、五个既有 TC 的验收变体、四张任务卡和十四个直接关联追溯行。[送审快照](docs/05-review/revisions/ZZ-V1.0-R01-REV03/README.md) · [独立预期](docs/05-review/revisions/ZZ-V1.0-R01-REV03/i02-expectations.md)

两份专项报告、两份结构化裁定及一份追溯附表已完成 JOIN。I-02 状态更新为 DESIGN_RESOLVED，原 35 项实施待验继续留账。通用发布与所选上游独立集成按既有边界执行。[专项归档](docs/05-review/i02-review/README.md) · [逐组结论](docs/05-review/i02-review/issue-result.md) · [实施待验](docs/05-review/i02-review/implementation-pending.md)

复核完成时给出建议 A，随后由负责人单独决定冻结及授权范围。[最终准入](docs/05-review/i02-review/admission.md) · [本轮台账](docs/05-review/i02-review/state.json)

## 正式冻结时的交接

负责人于 2026-12-07T00:13:16.991+08:00 接受结论 A，批准冻结 REV03 并进入研发准备。已核对原 ZIP 的 27 个成员，包 SHA-256 为 `a584ecbee54a3379a4ff9ede05437561b94b17fd2d08027a4bd9c755a80c0dea`。[负责人授权](docs/05-review/decisions/2026-12-07/freeze-authorization.md) · [正式基线登记](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md)

接手人从[权威资产入口](docs/05-review/decisions/2026-12-07/design-baseline-freeze.md)读取需求、任务、用例、契约和 ADR。后续按任务输入与退出条件实施，由实际测试、业务数据校核及 Eval 证据驱动迭代。原 35 项均以 IMPLEMENTATION_PENDING 承接，I-02 五组实证挂在原任务和节点。[研发验收承接记录](docs/05-review/decisions/2026-12-07/implementation-handover.md)

**冻结时的下一决定为确认研发工程建设方案。** 保留现有文档、审查档案和工具；本次工作止于冻结登记和研发准备交接。项目本地 Git 建仓、M1 功能研发、研发 Agent 调度须依后续负责人授权。
