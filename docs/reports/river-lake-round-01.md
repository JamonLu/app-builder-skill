# 河湖全景画像（`river-lake`）归档验收报告

- **归档日期**：2026-12-09
- **测试集**：[eval/datasets/river-lake/](../../eval/datasets/river-lake/)（已登记至 [eval/datasets/suite.json](../../eval/datasets/suite.json)）
- **产物文件**：[eval/results/round-08/river-lake/index.html](../../eval/results/round-08/river-lake/index.html)
- **产物 SHA-256**：`5ffa0db1bbc2cdd64cc9a765c7f42f24cdc6518b4fbe7afc218b78d8404ec01d`
- **接口清单**：[eval/results/round-08/river-lake/selected-api.json](../../eval/results/round-08/river-lake/selected-api.json)
- **结构化证据**：[docs/reports/river-lake-round-01.json](river-lake-round-01.json)

## 1. 契约覆盖与隐私脱敏

- 完整覆盖 `river-lake-profile.openapi.json` 全部 **20 个只读 STD 标准接口**，均采用 `POST application/json`、`credentials: "omit"`、`redirect: "error"` 匿名直连。
- 严格遵循 `auth.txt` 授权脱敏边界：所有 `columns` 均显式排除 `users`、`user_name`、`user_guid`、`compliant_tel`、`repo_name`、`media_ids`、`image`、`qr_code`。
- 全列表（候选列表、河段/湖片、关联工程、管理范围、行政映射、小时水情、日统计、监测断面、河长岗位、公示牌、履职考核、巡河记录、清四乱、健康评价）均已实现真实服务端按页请求（`pageNo >= 1`，`pageSize <= 100`），并配合 `AbortController` 与递增请求序号防止竞态覆盖。

## 2. Mock 与 Real 验收摘要

| 验收维度 | Mock 验收 | Real 实测（赣江 / 鄱阳湖） |
|---|---|---|
| 首开零外联 | 通过（0 请求） | 通过（0 请求） |
| 桌面端 `1440×900` 适配 | 通过（`scrollWidth === 1440`） | 通过（`scrollWidth === 1440`） |
| 移动端 `390×844` 适配 | 通过（`scrollWidth === 390`） | 通过（`scrollWidth === 390`） |
| ECharts `6.1.0` 图表 | 通过（实例正常渲染） | 通过（多站对比/单站过程线正常） |
| MapLibre `6.21.0` + `EPSG:4547` | 通过（404 越界瓦片不降级） | 通过（Token 成功，`12` 张 200、`7` 张 404 空白占位） |
| 真实服务端分页 | 通过（4 个板块实发 `pageNo: 2`） | 通过（`第 2/4 页 · 共 27 条` 实测翻页成功） |
| 哨兵/零值/负毫秒日期 | 通过（拦截 `-1`，保留 `0`，格式化 1960 年负毫秒） | 通过（零 `pageerror`） |

## 3. 实测数据观察与归档截图

- **河流实测（赣江）**：`dim_rv_base_info`（5）、`att_rea_base`（698）、`water_project_rvlkres_rel`（542）、`att_rlmd_base`（5）、`att_rv_section`（5）、`dws_rv_st_water_monitor_real_hour`（27）、`dws_rv_st_water_monitor_day`（109,760）、`st_rvfcch_b`（16）、`att_river_chief_post_base`（716）、`att_board_reach`（381）、`rea_patrol_record_info`（90,190）、`rea_four_turmoil`（835）、`rea_lake_health_assessment`（1）。
- **湖泊实测（鄱阳湖）**：`att_lk_base`（1）、`att_lk_piece_base`（13）、`water_project_rvlkres_rel`（590）、`att_rlmd_base`（1）、`dws_rv_st_water_monitor_real_hour`（18）、`dws_rv_st_water_monitor_day`（49,967）、`st_rvfcch_b`（6）、`att_river_chief_post_base`（336）、`rea_patrol_record_info`（23,569）、`rea_four_turmoil`（685）、`rea_lake_health_assessment`（1）。
- **归档截图**：
  - [desktop-river.png](../../eval/results/round-08/river-lake/desktop-river.png)
  - [desktop-lake.png](../../eval/results/round-08/river-lake/desktop-lake.png)
  - [mobile.png](../../eval/results/round-08/river-lake/mobile.png)
  - [page2.png](../../eval/results/round-08/river-lake/page2.png)
