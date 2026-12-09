# 可视化、地图与公共 UI

## 先定用户操作

先放用户要核对或操作的信息，组织相关明细与必要导航。状态判断、趋势对比和事件追踪可以采用不同布局。界面正文面向业务用户，仅展示业务指标名、数值、单位与极简状态（如 `正常`、`未编制`、`—`、`暂无数据`）；接口来源名、时区未声明、字段关联口径、已加载条数等技术/审计说明不得平铺在业务卡片正文内，应写入审核清单（如 `selected-api.json`）或交付说明，确需界面展示时仅收纳在页面角落低调的 `ⓘ` 悬停/折叠区。多个来源独立加载，单个来源失败时保留已验证区域。用键盘操作和窄屏复验表格、筛选、焦点、图例和交互反馈。长表格给水平滚动容器和清楚的分页范围。

可选资源均位于 `assets/`。可直接用原生表单、表格与自定义样式，也可按需复用：

- `components/enterprise.css` 有 `.ab-ui` 外壳、`.ab-card`、`.ab-metric`、`.ab-query`、`.ab-primary`、`.ab-table-wrap`。按页面需要覆盖 CSS 变量。指标卡用 `dl/dt/dd` 表达标签和数值。
- `components/data-table.js` 是 REV03 已有分页表格。调用 `AppBuilderDataTable.mount(container, {columns, rows, pageSize})`，列是 `{key, label}`，按键读取单元格。来数后可重新挂载。分页范围为传入记录。
- `components/query-panel.js` 是 REV03 已有选择式查询面板。调用 `AppBuilderQueryPanel.mount(container, {fields, resetMode, onQuery})`，字段是 `{key,label,options:[{label,value}],initial}`。默认重置只恢复条件，`resetMode: "query"` 时触发查询。需要日期、输入框等可直接使用原生控件。

## 图表和地图

- **统计图表强制使用内联 ECharts `6.1.0`**：所有折线图、柱状图、散点图与趋势曲线必须内联 `vendor/echarts-6.1.0/echarts.min.js` 并调用 `echarts.init(element)` 与 `setOption` 渲染，**严禁手写原生 `<canvas>` 2D 绘图替代 ECharts**。时间序列校验时区和排序，混合单位用清楚的轴/图例。用 ResizeObserver 或视口事件触发 resize，隐藏容器展示后也应重测尺寸。联动以稳定业务键定位行、图或点位。来自响应的文案使用 richText 或安全文本输出。对于仅带前端显示尾数（如 `56.32000000000001`）的数值，`series.data` 保持接口原始数值以确保核对一致，仅在 `tooltip.valueFormatter`、`axisLabel.formatter` 或表格展示做必要格式化。
- MapLibre GL JS 6.21.0 提供 `new maplibregl.Map`。本地 GeoJSON 用 `addSource(id, {type:"geojson", data:featureCollection})`，点、线、面分别用 circle、line、fill 图层。支持图层开关、适当缩放、`fitBounds` 和点击查看详情。弹窗使用 `setDOMContent`，业务文字用 `textContent`。
- 当授权瓦片底图为非 Web Mercator 预切网格（如 `EPSG:4547` 严格四叉树切片）时，配合 `proj4 2.23.0` 与 MapLibre 6.21.0 `maplibregl.addProjection({ name, definition, projection: proj4("EPSG:4326", def), tileMatrixSet: { origin, extentAtZoom0 } })` 注册自定义平面投影，并在 style 中设置 `projection: { type: name }` 与栅格源 `tiles: [".../tile/{z}/{y}/{x}?token=..."]`；ArcGIS 令牌获取与瓦片加载**必须在点击查询后再触发**（保持首开零自动请求），不可用时降级为无底图。
- 无底图用内联 style 对象（version 8、空 sources、纯色 background layer），并明确标记。仅在坐标系、经纬顺序、点线面类型和关联键有依据时叠加业务几何。GeoJSON 使用经度、纬度顺序，地图显示缺资料时交代原因，保留其它读数。无底图也能独立显示已获准的 GeoJSON。
- 公开测试底图仅在明确的测试场景选择，例如 MapLibre 官方 Demo。标明数据归属与测试性质，CSP 仅放行确认的测试资源主机。测试底图与业务图层独立，服务不可用时保留无底图与本地叠加。正式业务底图沿企业提供的服务与访问规则。
- 库 JS/CSS 均内联。内联 `vendor/maplibre-gl-6.21.0/maplibre-gl.mjs` 会生成 `<script type="module">` 挂载 `window.maplibregl` 并自动为 Worker 注入 `proj4`（业务脚本须写为 `<script type="module">` 或在 `DOMContentLoaded` 后访问 `window.maplibregl`）。在 `file://` 独立打开时 MapLibre v6 内部会拉取 Worker `blob:`/`data:`，因此 CSP 需配置 `worker-src blob: data:`、`connect-src` 放行 `blob: data:`（连同获准业务/底图接口）与 `img-src 'self' data: blob:`（有授权在线底图时追加获准底图主机），保留其余 CSP 的最小范围。验证 WebGL、Worker、实际图层渲染、查询交互和无网络复开，避免仅检查容器存在。

## 可选内联工具

从普通 HTML 源码生成单文件。例如在合适的位置写：

```html
<!-- app-builder:inline components/enterprise.css -->
<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.css -->
<!-- app-builder:inline vendor/echarts-6.1.0/echarts.min.js -->
<!-- app-builder:inline vendor/proj4-2.23.0/proj4.js -->
<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.mjs -->
```

应用脚本放在所使用库的标记之后。需要为普通内联脚本自动计算 CSP 摘要时，在 `script-src` 里使用 `%APP_BUILDER_SCRIPT_HASHES%`，由 `python3 <Skill根>/scripts/inline-html.py source.html index.html` 替换。生成后打开实际 index.html 验证。工具按所选文件内联，保留第三方许可，核对版本与摘要。资源原始发布包、许可及字节摘要见 [versions.json](../assets/vendor/versions.json)。
