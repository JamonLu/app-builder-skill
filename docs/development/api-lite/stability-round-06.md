# 智造 API 精简版 · 六轮去冗余文案验收与接口缺口分析

本轮在 `codex/api-lite` 固定提交 `92a790b`（在 [visualization.md](../../../skills/app-builder/references/visualization.md)、[dynamic-html.md](../../../skills/app-builder/references/dynamic-html.md) 与 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md) 落地业务正文去开发说明/审计口径规则，不改动整体布局模板）及 `gpt-6.2-sol/high` 下，对 `reservoir-A` 完成 1 次独立 macOS 受限生成（`pageNo=1..3`、`pageSize<=12`），并同步完成水库画像接口与数据缺口梳理。[测试集登记](../../../tests/datasets/development/api-lite/suite.json) · [机读索引](stability-round-06.json) · [接口缺口分析](reservoir-profile-api-gap-analysis.md)

## 核心结果与交付预览

| 验证维度 | 结论 | 说明 |
|---|---|---|
| 单次独立生成 | **ARTIFACT_CREATED** | 耗时 `795.32s`，产出 [index.html](../../../.workspace/api-lite/stability-r06/reservoir-A/index.html)（`1,931,100` 字节）与 [接口清单](../../../.workspace/api-lite/stability-r06/reservoir-A/selected-api.json)（共 `15` 个调用 + `displayNotes`/`unavailable` 技术说明已外置）。 |
| 正文去冗余文案（视觉验收） | **PASS** | `desktop-full.png` 与 `mobile.png` 确认卡片正文中已彻底去除 `来源 · xxx`、`已加载本页 N 条`、`时效待核实`、`源时区未知`、`高程基准待核实`、`GUID 用于关联业务表` 等开发/审计说明，仅保留业务指标名、数值、单位与极简状态（`未编制`、`暂无数据`、`—`、`已建`）。 |
| 真实卫星影像与空间落点 | **PASS** | 首开严格保持零网络；点击「刷新工程画像」后向 `generateToken` 申请 1 次短期令牌并成功加载 6 张 `JX_ImageMap_4547`（`EPSG:4547`）真实高清瓦片（HTTP 200、平均 `144,277` B、最大 `151,088` B、0 失败），蓝色工程点精确落在大眼塘坝址、虚线外包框完整覆盖主库区。 |
| 桌面端与移动端视口 | **PASS** | 桌面端首开与加载后均收敛至 **`1440px`**，390px 移动端收敛至 **`390px`**，零水平溢出、零 CSP 违规、零运行时报错、零原始时间戳泄露；真实第 2 页翻页（`水位库容` HTTP 200）生效。 |
| Playwright 独立验证（`--label 01`） | **FAIL（18 / 20）** | **归因明确**：本轮生成产物未内联 `vendor/echarts-6.1.0/echarts.min.js`，而是手写了原生 `<canvas>` 2D 绘图，导致验收脚本无法通过 `[_echarts_instance_]` 采集图表（`chartRendered: false`，亦连带使 `check_reservoir_values.py` 报 `无法唯一定位图表`）；同时 `mockZeroRetained` 在切换 `雨量` Tab 前未在首屏可见文本命中 `0`。 |
| 其余待打磨项（供后续版本跟进） | **已记录** | 1）`特征水位` 卡片与 SVG 剖面仍残留源接口哨兵值 `防洪高水位 -1 m`；2）`[监测与库容]` 默认 `水位` Tab 绘制实时表（仅 1 个当前点 `56.31`），未优先绘出 `hydro_1895022998867746817` 多日过程线；3）后续可按参考图继续重构为三栏工程画像布局并强化 ECharts 必选约束。 |

预览文件：[index.html](../../../.workspace/api-lite/stability-r06/reservoir-A/index.html) · [桌面全页截图](../../../.workspace/api-lite/stability-r06/reservoir-A/desktop-full.png) · [桌面首屏截图](../../../.workspace/api-lite/stability-r06/reservoir-A/desktop.png) · [库容曲线截图](../../../.workspace/api-lite/stability-r06/reservoir-A/curve.png) · [第 2 页截图](../../../.workspace/api-lite/stability-r06/reservoir-A/page2.png) · [移动端截图](../../../.workspace/api-lite/stability-r06/reservoir-A/mobile.png)

---

## 六轮同口径横向演进对比

| 指标 | Round 01 (`3ebd435`) | Round 02 (`bcecd3a`) | Round 03 (`709603e`) | Round 04 (`b3eba15`) | Round 05 (`b21fc37`) | Round 06 (`92a790b`) |
|---|---:|---:|---:|---:|---:|---:|
| 耗时 | `777.97s` | `788.98s` | `792.66s` | `787.82s` | `851.01s` | **`795.32s`** |
| 输入 Token（缓存命中） | `1,240,953`（`1,169,536`） | `1,693,882`（`1,621,888`） | `1,404,723`（`1,319,808`） | `1,982,428`（`1,908,480`） | `1,773,878`（`1,690,496`） | `1,923,174`（`1,827,712`） |
| 输出 / 推理 Token | `36,066` / `6,963` | `36,527` / `6,562` | `37,360` / `6,156` | `36,450` / `6,585` | `39,113` / `6,242` | `36,279` / `7,222` |
| 命令总次数 / 非零 | `24` / `2` | `65` / `2` | `23` / `6` | `31` / `4` | `26` / `2` | `30` / `5` |
| 图表引擎 | ECharts | ECharts | ECharts | ECharts | ECharts | 原生 Canvas（未用 ECharts） |
| Playwright 综合 | — | FAIL（视口溢出） | **PASS（19/19）** | 19/20（缺影像） | **PASS（20/20）** | 18/20（缺 ECharts 实例与首屏 mock `0`） |
| 桌面 / 390px 视口 | `<=1441` / `<=391` | `1979` / `1153` | `1440` / `390` | `1440` / `390` | **`1440` / `390`** | **`1440` / `390`** |

---

## 水库画像接口与数据缺口梳理摘要

按 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md) 所需的 **7 大模块（`L1/L2/L3/C1/C2/R1/R2`）**，对 `hydro-databank-v5.openapi.json`（全量 `422` 路径、水库/水利工程命中 `193` 个、`只读已核实|STD` 共 `81` 个）及代表样本「大眼塘水库」全量核查后的完整梳理已沉淀至 [reservoir-profile-api-gap-analysis.md](reservoir-profile-api-gap-analysis.md)：

1. **大类监测能力 `仅入目录 | SCRIPT` 未开放**：`渗流压力`、`渗流量`、`变形（GNSS）`、`白蚁`、`视频在线状态`、`大坝断面图`、`水库指定时段极值`。
2. **目录完全缺失对应水库接口**：`工程管理标准化等级与评价得分`、`隐患与查认改罚台账`、`调度规程`、`度汛方案`、`全时段历史最高/最低水位`。
3. **接口已开放但无几何/无记录/服务端报错**：`att_res_demarcation` 全库 `0` 条；`att_water_project_range_line` 缺坐标点串/GeoJSON；`/servers/fxkh/sh_dim_res_base_info` 实测 `HTTP 500`。
4. **字段空缺与口径问题**：`att_res_stag_char` 含 `-1` 哨兵值（`flpr_high_stag` 等）；`att_res_danger_reinforce` 14 个主字段全空；`att_wmst_base` / `att_res_images` / `res_emer_sch` 缺可预览/下载的文件流网关接口；部分业务大宽表指标需通过 `dim_res_base_info`（254 列）与 `rel_dam_res`→`att_dam_base` 补齐。
