# 智造 API 精简版 · 二轮水库稳定性测试

本轮在 `codex/api-lite` 固定提交 `bcecd3a`（移除 `scripts/openapi.py`，并在 [SKILL.md](../../../skills/app-builder/SKILL.md)、[dynamic-html.md](../../../skills/app-builder/references/dynamic-html.md) 与 [openapi.md](../../../skills/app-builder/references/openapi.md) 落地接口级服务端分页与通用日期负毫秒格式化约束）及 `gpt-6.2-sol/high`，仅针对水库画像 `reservoir-A` 启动 1 次独立 macOS 受限生成，授权范围放开为 `pageNo=1..3`。[测试集登记](../../../tests/datasets/development/api-lite/suite.json) · [机读索引](stability-round-02.json)

## 核心结果与交付预览

| 验证维度 | 结论 | 说明 |
|---|---|---|
| 单次独立生成 | **ARTIFACT_CREATED** | 耗时 `788.98s`，产出 [index.html](../../../.workspace/api-lite/stability-r02/reservoir-A/index.html)（`2,343,117` 字节）与 [接口清单](../../../.workspace/api-lite/stability-r02/reservoir-A/selected-api.json)，主动读取全部核心手册与 `inline-html.py`。 |
| 真实接口与翻页 | **PASS** | 12 个只读 POST 全部 HTTP 200（10 个有记录、2 个空结果）；点击「下一页」真实发出 `hydro_1895022998867746817` 的 `pageNo=2` 请求（HTTP 200 返回 12 条，页面数据与页码更新），无越界请求或运行时错误。 |
| 数值与日期边界 | **PASS** | 身份、12 对水位库容、12 天日雨量与日平均水位全部精确一致；主档包含 `comp_date`（`-418204800000` 格式化为 `1956-10-01 00:00:00 (UTC+8)`），`update_time` 负毫秒（`-2207249580000`）正确格式化，Mock 负毫秒/正毫秒/零值/空态与 `pageNo=2` 翻页全部 PASS。 |
| 响应式与视口收敛 | **FAIL** | **生成 HTML 自身存在横向溢出缺陷**：首开 1440px 正常，但加载业务数据后桌面端 `scrollWidth` 增至 `1979px`，390px 移动端 `scrollWidth` 增至 `1153px`（`mobileFits: false`），导致浏览器综合判定为 `FAIL`。 |

预览文件：[index.html](../../../.workspace/api-lite/stability-r02/reservoir-A/index.html) · [桌面截图](../../../.workspace/api-lite/stability-r02/reservoir-A/desktop.png) · [第 2 页截图](../../../.workspace/api-lite/stability-r02/reservoir-A/page2.png) · [移动端截图](../../../.workspace/api-lite/stability-r02/reservoir-A/mobile.png)

---

## 与首轮（Round 01）同口径对比

| 指标 | Round 01（基线 `3ebd435`） | Round 02（优化 `bcecd3a`） | 变化说明 |
|---|---:|---:|---|
| 耗时 | `777.97s` | `788.98s` | `+11.01s`（移除 `openapi.py` 后仍稳定在 13 分钟内完成，未劣化） |
| 输入 Token（缓存命中） | `1,240,953`（`1,169,536`） | `1,693,882`（`1,621,888`） | `+452,929`（主要是多轮系统命令检索 OpenAPI 缓存读入） |
| 输出 Token | `36,066` | `36,527` | 基本持平 |
| 命令总次数 / 非零 | `24` / `2` | `65` / `2` | 未再出现 Round 01 的组合 Schema `KeyError`；2 次非零均为沙箱外命令探查（`/Applications`、`osascript`） |
| 命中的 Skill 资源 | `SKILL.md`、`openapi.py`、`inline-html.py` | `SKILL.md`、`dynamic-html.md`、`visualization.md`、`openapi.md`、`versions.json`、`inline-html.py` | 核心手册读取覆盖率显著提升 |
| 主档 `comp_date` 覆盖 | 未选用（被省略） | 已选用并正确格式化（1956 年负毫秒） | 补齐历史负毫秒真实验证 |
| 接口级服务端翻页 | 无翻页控件（写死 `pageNo=1`） | 全部列表具服务端分页、`AbortController` + 请求序号防乱序 | Real 与 Mock 均实测 `pageNo: 1 -> 2` 通过 |
| 移动端 390px 视口 | PASS | **FAIL**（`scrollWidth=1153`） | 本轮新暴露出的布局溢出问题 |

---

## 五次验证轨迹与归因（同 SHA-256 HTML）

本轮严格保留所有初次失败记录，仅在修正测试驱动后对同一份 HTML（`d8c74879...8089ac3`）使用新编号补验，**未重跑生成**：

1. **`reservoir-01.json`（FAIL · 测试驱动 Bug）**：驱动 `page.evaluate` 传参不被 `ego-browser` 支持且 `allow = true` 置于点击之后，未实际点击「下一页」。
2. **`reservoir-02.json`（FAIL · 暴露产物横向溢出 + 驱动未适配 `<select>`）**：修正翻页点击后 `realPaginationPage2` 与 `noRawTimestampLeak` 均通过；在 `mobileFits` 失败退出（同时本轮页面用 `<select id="daily-metric">` 切换降雨量指标，旧驱动只找 `<button>`）。
3. **`reservoir-03.json`（FAIL · 驱动 API 用法错误 + 产物横向溢出）**：适配 `<select>` 后 `dailyChartObserved: true` 通过；因 `task.page('p2')` 需改为 `task.newPage()` 中断了后续 Mock 子检验。
4. **`reservoir-04.json`（FAIL · 驱动 Mock 字段类型错配 + 产物横向溢出）**：Mock 子检验中 `water_date_name`（名称字符串）误命中 `isDateLikeKey` 被填充为负毫秒整数导致 `mockNoNegativeRawLeak` 误判。
5. **`reservoir-05.json` + `values-05.json`（产物综合 `FAIL` / 数值核对 `PASS`）**：除 `mobileFits: false` 外，其余 17 项浏览器检查及全部 7 项数值核对均通过。

---

## 本轮新暴露的缺陷根因与下一轮建议

- **缺陷定位（产物 CSS 布局溢出）**：
  1. 加载真实数据后，部分表格列较多且单元格设置 `white-space: nowrap`，而 [index.html](../../../.workspace/api-lite/stability-r02/reservoir-A/index.html) 中 `.grid-overview` / `.grid-map` 使用了未包裹 `minmax(0, ...)` 的 `1.04fr .96fr`，致使桌面端（1440px）轨道被内部表格撑宽至 `1979px`。
  2. 移动端（390px）下 `table / thead / tr` 实际宽度达到 `1018px`，把页面整体 `scrollWidth` 撑宽到 `1153px`（同时顶部导航 `a` 在横向滚动容器内右边界超出视口，但不影响外框的主要原因仍是外层容器未限制 `min-width: 0` / `overflow-x: hidden` 对表格块的约束）。
- **待负责人确认的下一轮最小优化范围**：
  - 在 [visualization.md](../../../skills/app-builder/references/visualization.md) / [SKILL.md](../../../skills/app-builder/SKILL.md) 中补充一条简洁前端防溢出规则（多栏 Grid 轨道使用 `minmax(0, ...)`、卡片/表格外层设置 `min-width: 0` 与独立 `overflow-x: auto`，以及生成自检时在**填充模拟宽表数据后**再校验 `scrollWidth <= innerWidth`）。
  - 确认后修改运行态 Skill 并开展 Round 03 水库复测。
