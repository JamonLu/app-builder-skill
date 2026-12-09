# 可视化、地图与公共 UI

## 界面纯净度与响应式布局

- **业务正文去冗余：** 先放用户要核对或操作的信息。正文面向业务用户，仅展示指标名、数值、单位与极简状态（`正常`、`未编制`、`—`、`暂无数据`）；接口来源名、时区未声明、字段关联口径、已加载条数等技术/审计说明禁止平铺在卡片正文内，应写入审核清单（如 `selected-api.json`）或交付说明，确需界面展示时仅收纳在角落低调的 `ⓘ` 折叠区。多源独立加载，单源失败保留已验证区域。
- **移动端与窄屏规范：** 所有 Grid/Flex 子项设 `min-width: 0`，正文与图表标签最小字号保持 `12px`。`< 640px` 窄屏将次要筛选条件收进折叠开关，不在正文上方堆叠多行筛选条；主从明细（如长列表+详情）优先使用弹窗或抽屉，避免把详情埋在长表底部；宽表包裹 `.ab-table-wrap` 局部横滚。
- **基础样式复用：** 可按需内联 `assets/components/enterprise.css`（`.ab-ui`、`.ab-layout`、`.ab-card`、`.ab-metric`、`.ab-num`、`.ab-query`、`.ab-primary`、`.ab-table-wrap`），或直接编写原生表单、表格与自定义 CSS。

## 图表和地图

- **统计图表强制内联 ECharts `6.1.0`：** 所有折线图、柱状图、散点图与趋势曲线必须内联 `vendor/echarts-6.1.0/echarts.min.js` 并调用 `echarts.init(element)` 与 `setOption` 渲染，**严禁手写原生 `<canvas>` 2D 绘图替代 ECharts**。时间序列校验排序与时区；`series.data` 保持接口原始数值以确保核对一致，仅在 `tooltip.valueFormatter`、`axisLabel.formatter`、`markPoint` 或表格展示做必要格式化；绑定 `ResizeObserver`（及隐藏容器/Tab 切换后）调用 `chart.resize()`。
- **GIS 地图（MapLibre GL JS `6.21.0`）：** 使用 `new maplibregl.Map`。本地 GeoJSON 通过 `addSource` 与 circle/line/fill 图层叠加，弹窗使用 `setDOMContent` 与 `textContent`。若授权瓦片底图为非 Web Mercator 预切网格（如 `EPSG:4547` 严格四叉树切片），配合 `proj4 2.23.0` 与 `maplibregl.addProjection({ name, definition, projection: proj4("EPSG:4326", def), tileMatrixSet: { origin, extentAtZoom0 } })` 注册投影并在 style 中设置 `projection: { type: name }` 与 `tiles`；ArcGIS Token 获取与瓦片加载**必须在点击查询后触发**（首开零请求），不可用时降级为内联 `version: 8` 空 `sources` 纯色无底图样式并保留 GeoJSON。公开测试底图仅测试场景使用并标明归属。省域底图越界瓦片 `404/204` 须返回新拷贝的空白占位 `ArrayBuffer`（不复用缓冲区且不触发整图降级），仅 Token 失败、`401/403/5xx` 或网络错误时降级；地图标记按钮须重置默认按钮底色与内边距。
- **内联与 `file://` CSP：** 内联 `vendor/maplibre-gl-6.21.0/maplibre-gl.mjs` 会生成 `<script type="module">` 挂载 `window.maplibregl` 并为 Worker 注入 `proj4`（业务脚本需用 `<script type="module">` 或在 `DOMContentLoaded` 后访问 `window.maplibregl`）。`file://` 独立打开时 CSP 须配置 `worker-src blob: data:`、`connect-src` 放行 `blob: data:` 及获准业务/底图接口、`img-src 'self' data: blob:`（有授权在线底图时追加获准底图主机）。

## 单文件内联打包用法

在 HTML 源码中使用内联占位符（按需取用），再执行 `python3 <Skill根>/scripts/inline-html.py source.html index.html` 自动内联、保留第三方许可（见 [versions.json](../assets/vendor/versions.json)）并计算 `%APP_BUILDER_SCRIPT_HASHES%`：

```html
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src %APP_BUILDER_SCRIPT_HASHES%; worker-src blob: data:; connect-src blob: data: https://api.example.com; img-src 'self' data: blob:;">
<!-- app-builder:inline components/enterprise.css -->
<!-- app-builder:inline vendor/echarts-6.1.0/echarts.min.js -->
<!-- app-builder:inline vendor/proj4-2.23.0/proj4.js -->
<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.css -->
<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.mjs -->
```
