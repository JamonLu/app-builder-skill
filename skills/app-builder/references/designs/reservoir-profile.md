# 水库工程画像页面设计规范（Reservoir Profile DESIGN.md）

> **适用范围**：水利工程单对象全景监控与运行画像页面（支持嵌入监管平台的全屏详情面板，或 `app-builder` 独立单文件 HTML）。  
> **核心原则（Data-Only Visibility）**：**只展示当前有真实可用接口与数据的模块**。无标准只读接口的能力（如 `渗流压力`、`渗流量`、`变形`、`视频抓图流`、`白蚁`、`标准化等级`、`隐患问题`、`查认改罚`、`调度规程`、`度汛方案`）**直接隐藏对应 Tab 或区块**，不在界面铺设空占位；仅当已授权接口返回空结果、缺字段或权限受限时，在模块内就地展示简短状态（`—`、`暂无数据`、`未编制`）。  
> **严禁假数据**：文档中示范名称与数字仅作排版示例，真实页面严禁硬编码任何示例兜底数据。

## 1. 视觉定位与严格单顶栏

- **清爽企业浅色政务/水利风**：冷灰蓝画布（`#EFF3F8`）托底纯白圆角卡片（`#FFFFFF`），`12px` 统一沟槽，单一品牌亮蓝主轴（`#1E7BE2`）。
- **严格单顶栏（Forbidden Extra Hero/Banner）**：顶部仅保留 **1 条高度 `44px–48px` 的品牌蓝通栏顶条**（`--rp-topbar-bg`），左放 `{工程名称}工程画像` 与紧凑状态胶囊，右放「查询工程画像 / 刷新工程画像」按钮（嵌入态放 `×` 关闭按钮）。严禁堆叠额外 Hero Banner、大号副标题框或第二排全宽导航条；单文件态首开保持零业务请求，点击查询按钮后核验身份并并行拉取各区。

## 2. 设计 Token 与排版约束

```css
.reservoir-profile {
  --rp-primary: #1E7BE2; --rp-primary-hover: #1565C0; --rp-primary-soft: #E8F3FF; --rp-on-primary: #FFFFFF;
  --rp-topbar-bg: linear-gradient(90deg, #1A73D9 0%, #2484E8 100%);
  --rp-bg: #EFF3F8; --rp-surface: #FFFFFF; --rp-surface-table-head: #F8FAFC;
  --rp-border: #E5EBF2; --rp-border-table: #E8EEF5; --rp-border-control: #D0D7E2;
  --rp-text: #1D2B3A; --rp-text-secondary: #5A6B7C; --rp-text-muted: #8C9BAE;
  --rp-danger: #E53935; --rp-coral: #F06246; --rp-warning: #F5A623; --rp-map-protect: #FACC15;
  --rp-water-normal: #4A9FF5; --rp-water-current: #2F80ED; --rp-water-fill-top: #5CA8FF; --rp-water-fill-bot: #A8D4FF; --rp-water-dead: #6B7B8C;
  --rp-success: #26B864; --rp-success-soft: #ECFDF3; --rp-success-border: #86EFAC; --rp-success-text: #22A055;
  --rp-neutral-soft: #F2F4F7; --rp-neutral-text: #667085;
  --rp-font-family: "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
  --rp-radius-card: 6px; --rp-radius-sm: 4px; --rp-gap: 12px;
  --rp-shadow-card: 0 1px 4px rgba(15, 35, 65, 0.06); --rp-shadow-float: 0 2px 8px rgba(15, 35, 65, 0.14);
  color-scheme: light; color: var(--rp-text); background: var(--rp-bg); font: 13px/1.5 var(--rp-font-family);
}
```

- **字号阶梯**：顶栏 `16px/600`、卡片主标题 `15px/600`、区块子标题 `13.5px/600`、KPI 大数字 `24px–26px/700`、得分/姓名 `18px–20px/600`、正文表格 `13px`、辅助标签/刻度 `12px`。
- **强约束（Tabular Figures）**：所有水位、库容、高程、经纬度、得分、次数、日期与刻度必须启用 `font-variant-numeric: tabular-nums`。

## 3. 桌面一屏三栏骨架与通用卡片

桌面端（`>= 1280px`）采用 `28fr : 46fr : 26fr` 三栏 Bento 网格（`padding: 12px; gap: 12px`），三栏总高尽量齐平收敛在一屏视觉范围内，严禁右侧平铺长表撑高页面。`.rp-card` 使用白底 `6px` 圆角、`1px solid rgba(229,235,242,0.7)`、内边距 `14px 16px`（`[C1]` 地图卡贴边 `padding: 0; overflow: hidden`）。

```text
+-----------------------------------------------------------------------------------+
| 顶栏 (44-48px, #1E7BE2): [图标] {工程名称}工程画像     [状态]  [查询/刷新工程画像] |
+------------------------+------------------------------------+---------------------+
| 左栏 (28fr, min 300px) | 中栏 (46fr, min 480px)             | 右栏 (26fr, min 300)|
| [L1] 工程概览与特征水位 | [C1] 工程位置（卫星影像 + 定位）    | [R1] 运行管理摘要    |
|      + SVG 大坝剖面     |      MapLibre 6.21 + proj4 2.23    |      KPI+弹窗明细    |
| [L2] 责任人 (3列网格)  |------------------------------------+      鉴定/加固/体制 |
| [L3] 基础信息 (4列表)  | [C2] 多维监测 (水情|雨情|库容)      | [R2] 工程档案        |
|                        |      内联 ECharts 6.1.0 + 分页明细  |      应急预案       |
+------------------------+------------------------------------+---------------------+
```

## 4. 七大业务模块规格

### 4.1 `[L1]` 工程概览与特征水位大坝剖面
- **身份直显**：顶部直接展示核验后的四项标识（`res_name`、`res_code`、`res_reg_code`、`guid`）与工程规模/建设状态标签，禁止默认折叠进 `<details>`。
- **双列实时水情**：左项 `当前水位`（`--rp-primary` 加粗，`(m)`），右项 `当前库容`（`--rp-success-text` 加粗，`(10⁴m³)`）。真实 `0` 原样显示 `0`，缺测/`null` 显示 `—`。
- **SVG 大坝特征水位剖面（`height: 170px–190px`）**：中央 `2px` 深灰竖轴（`#4A5568`）+ 交点圆点；右侧斜线 `<pattern>` 填充梯形大坝断面；左侧水体渐变（`#5CA8FF` → `#A8D4FF`）及 `2px` 亮蓝水面线（`#2F80ED`）。左侧标 `校核洪水位`（`#E53935`）、`正常蓄水位`（`#4A9FF5`）、`当前水位`（实心 `#1E7BE2` 白字胶囊）；右侧标 `设计洪水位`（`#F06246`）、`防洪高水位`/`汛限水位`（`#F5A623`）、`死水位`（`#6B7B8C`）。
- **哨兵拦截与防碰撞**：仅纳入 `typeof v === "number" && Number.isFinite(v) && v >= 0` 的水位参与 `[min, max]` 计算与绘图，**硬拦截 `< 0` 哨兵值（如 `att_res_stag_char` 返回 `-1`），严禁在图上或指标中渲染 `-1 m`**；左右分组按 Y 排序并施加 `minGap >= 22px` 最小垂直间距，`viewBox` 两侧留足边距保证 `390px` 不裁切。

### 4.2 `[L2]` 责任人信息
- 以 **3 列紧凑卡片网格** 展示（若接口含分类则分「大坝安全责任人」与「防汛责任人」，否则按 `dwd_res_manage_person` 展示 6 项责任角色），每项前置 `8px` 蓝色空心圆环（`border: 2px solid #1E7BE2`），上行 `12px` 角色、下行 `13px` 姓名或单位。脱敏不返回电话/姓名时仅显示角色与单位，不渲染空电话图标，不铺宽表。

### 4.3 `[L3]` 基础信息
- **4 列紧凑键值网格**（`22% | 28% | 22% | 28%`，`1px solid var(--rp-border-table)`，标签灰底 `--rp-surface-table-head`）。除 `att_res_base` 外，结合 `dim_res_base_info`（`hydro_1983359175353253890`）与 `rel_dam_res -> att_dam_base` 补齐坝顶高程、最大坝高、坝型、水库功能；`所在地址` 跨 3 列（`colspan="3"`）完整展示。缺历史最高/最低水位时直接省略该行；长文本自动折行不撑宽左栏。

### 4.4 `[C1]` 空间定位面板
- **地图画布**：`min-height: 330px`，内联 **MapLibre GL JS 6.21.0**（非 `3857` 切片底图配合 **proj4 2.23.0** 与 `addProjection`）。左上角保留「工程定位 / 回到工程」按钮（无视频接口时严禁渲染假「视频抓图」切换）；底部半透明暗渐变条展示 `经度 / 纬度`（`tabular-nums`）；右下角垂直 `+`/`−` 缩放按钮及 `卫星影像 / 无底图` 切换。
- **空间要素与降级**：在授权明确按 CGCS2000/WGS84 落点时绘制工程点位 Marker（点击弹窗使用 `setDOMContent` + `textContent`）与 `low_left_* ~ up_right_*` 外包框；仅存在真实折线/多边形经纬度点串时绘制红/黄范围线，仅有台账编号时只用简短折叠文本列出，不得伪造边界。**存在在线底图时首开严禁自动发请求**，必须在用户点击查询核验后再申请 Token 加载；无底图或失败时降级为内联 `version: 8` 空 `sources` 纯色样式（`#DCE5EE`）并保留 Marker；既无底图也无有效坐标时不初始化空 WebGL 画布。

### 4.5 `[C2]` 多维监测 Tab 与过程线
- **Tab 导航（Data-Only Visibility）**：当前体系下仅保留 **`水情`**、**`雨情`**、**`库容`** 三个实数 Tab（隐藏无接口 Tab；窄屏设 `overflow-x: auto; white-space: nowrap`），下方置日期/状态筛选条（正常态绿底胶囊 `--rp-success-soft`）。
- **图表区（强制使用内联 ECharts `6.1.0`，严禁手写原生 `<canvas>`）**：调用 `window.echarts.init(container)` 并设清晰 `series.name` 与 `aria-label`。`series.data` 保持接口原始数值，仅在 `tooltip.valueFormatter`、`axisLabel.formatter`、`markPoint` 与明细表按 `Number(v.toFixed(3))` 规整浮点尾数（消除 `56.32000000000001`）。
  - **水情（默认）**：绘制 `dws_res_water_rainfull_monitor_day`（`hydro_1895022998867746817`）多日 `day_avg_level` 连续折线（`series.name: "日平均水位"`，**严禁仅画 1 条实时单点**）+ 极值 `markPoint` 胶囊；支持展开/翻页真实服务端分页明细。
  - **雨情**：绘制柱状图（`series.name: "日总雨量"`），原样保留真实 `0` 雨量与全页数据。
  - **库容**：绘制水位-库容曲线（`series.name: "水位库容"`，X 轴 `stag` 升序），联动下方**不限页码真实服务端分页**明细表。

### 4.6 `[R1]` 运行管理摘要与 `[R2]` 工程档案
- **`[R1]` 运行管理**（隐藏无接口的标准化/隐患/查认改罚）：
  - **巡查 KPI**：高对比蓝条展示 `巡查任务`（`hydro_2014506823841017858` `totalCount`）与 `巡查记录`（`hydro_1895009377219584001` `totalCount`）及最近一次巡查；**明细列表收进点击弹窗或折叠抽屉，并接真实服务端分页，严禁平铺撑高右栏**。
  - **安全鉴定**（`att_res_safety_monitor`）：类别胶囊 + 鉴定时间/单位 + `2–3` 行 `line-clamp` 结论（「查看全文」弹窗）。
  - **除险加固**（`res_danger_reinforce_project` / `att_res_danger_reinforce`）与 **管理体制**（`att_res_base_sys` / `hydro_1895007645445988354`）：紧凑展示非空状态与键值。
- **`[R2]` 工程档案**：仅保留 **`应急预案`**（`res_emer_sch`，隐藏 `调度规程`/`度汛方案`）；格式图标 + 单行省略名称（完整名放 `title`）+ `YYYY-MM-DD` 日期，无记录展示置灰图标 + `未编制`。

## 5. 响应式断点与防横向溢出铁律

| 视口 | 栅格结构 | 调整规则 |
|---|---|---|
| **`>= 1280px`** | `minmax(300px, 28fr) minmax(480px, 46fr) minmax(300px, 26fr)` | 左（L1/L2/L3）、中（C1/C2）、右（R1/R2）同屏三栏对齐 |
| **`768–1279px`** | 2 列或中栏置顶 + 左右双列 | 保证 C1 地图与 C2 图表宽度充足 |
| **`< 768px`（含 `390px`）** | 单列 `minmax(0, 1fr)` | 按值守序重排：`L1 → C2 → C1(260px) → R1 → L3(可转2列) → L2(2列) → R2` |

1. 所有 Grid/Flex 直接子项声明 `min-width: 0`，保证 `document.documentElement.scrollWidth <= window.innerWidth`。
2. 宽表统一包裹 `.rp-table-wrap { width: 100%; max-width: 100%; overflow-x: auto; }`；文件名与 Tab 局部省略或横滑。
3. ECharts 与 MapLibre 绑定 `ResizeObserver` 及 Tab 显隐切换重测尺寸。

## 6. 水库专属运行与文本纯净约束

- **多源局部容错**：主档核验身份后并行请求各业务区；单个接口 `403`/`404`/超时只在该卡片内就地提示并给出局部重试按钮，不得阻塞其他模块。
- **日期与零值**：通用兼容 ISO、8 位 `YYYYMMDD`、正整数毫秒与 1970 年前负毫秒时间戳，不裸显原始毫秒；`0` 原样展示，`null`/空串显示 `—`。
- **界面文本纯净**：卡片正文与表头严禁平铺 `来源 · xxx`、`已加载本页 N 条`、`时效待核实`、`源时区未知`、`高程基准待核实`、`GUID 用于关联业务表` 等研发/审计说明（此类口径统一写入 `selected-api.json` 或角落低调 `ⓘ` 折叠区）。
