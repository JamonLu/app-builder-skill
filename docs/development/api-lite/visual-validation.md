# 公共可视化与水库画像验证

## 范围与接续

2026-12-08 保留上一版可用提交 `5b9617872ca7`，附注标签 `api-lite-20261208-local-accepted`，原水文与 USGS HTML、验收登记和 Git bundle 另存于现有受控归档。本轮工作位于 `codex/api-lite`。

负责人确认测试 B 暂缓。测试 A 使用完整 OpenAPI 文档和负责人业务需求，从已授权的小规模抽样中自行选择数据较全的工程。正式验收在生成会话外对同摘要文件实施。

## 可复用资源

- Apache ECharts 6.1.0 用于交互图表，MapLibre GL JS 5.24.1 提供包含 Blob Worker 的浏览器 UMD 和样式。选用 MapLibre 的 5.x 浏览器分发用于单文件内联。固定原始包来源、许可证、SHA-512 和分发文件 SHA-256。[固定版本](../../../skills/app-builder/assets/vendor/versions.json)
- 表格及查询面板复用 REV03 的 T04.04 候选内容，增加可选样式。页面布局、指标、视觉与图表按业务选择。[可视化与 UI 指引](../../../skills/app-builder/references/visualization.md)
- 开放接口目录工具仅搜索本地文档、按需解析文档内引用。原件 SHA-256 为 `6d76a94d90ad2a1d18a794dba263b4ad8fdd71e8adb222b1777ee38d6179c69a`，逐项核对为 422 个操作，303 个只读已核实、117 个仅入目录、2 个停用。[检索用法](../../../skills/app-builder/references/openapi.md)

## 合成图表与地图样例

[单文件](../../../.workspace/api-lite/deliveries/visual-basic/index.html)由新版正式入口生成并内联所选图表库、地图库、CSS 和 REV03 查询面板。页面所有观测及空间数据均标为合成。

使用同一文件验证 ECharts 组合图、查询条件应用、地图点位与记录表联动、GeoJSON 点线面、划界图层开关、移动端图表调整。Chromium 断网时无业务网络请求，WebGL 2 及 Blob Worker 正常，无 CSP 拒绝。公开测试底图使用 MapLibre Demo，作为与内联图层分开的测试模式。

## 大眼塘水库工程画像 · 测试 A

用已验证的 Chromium 打开[交付 HTML](../../../.workspace/api-lite/deliveries/reservoir-A-final/index.html)，点击「查询工程画像」。[桌面全页](../../../.workspace/api-lite/deliveries/reservoir-A-final/desktop-full.png) · [移动端](../../../.workspace/api-lite/deliveries/reservoir-A-final/mobile.png) · [库容图表联动](../../../.workspace/api-lite/deliveries/reservoir-A-final/curve-detail.png) · [已使用接口与精确请求](../../../.workspace/api-lite/deliveries/reservoir-A-final/used-apis.json)

实际生成会话根据完整 OpenAPI 文档和小规模授权抽样自行选定大眼塘水库，并选择 13 个相关只读操作。交付件首开未发出业务请求。点击后先核对名称、GUID、工程编码、登记码，再并行查询同一工程的其它数据。Chromium 在生成进程结束后复开同摘要文件，确认 13 个 POST 均返回 HTTP 200，10 个来源有记录，3 个来源为空。请求范围、字段投影、凭证省略和禁止重定向均已校验。错配工程编码的 Mock 对照只发出身份核验请求，其余查询被阻止。

页面覆盖工程概况、特征水位、汛限、水文站水位、日雨量、水位库容关系、防汛责任单位、巡查任务、安全鉴定和工程管理。首轮观察到建成时间及日雨量统计日的真实响应返回整数毫秒，和文档的字符串表示不同。用同一 Skill 入口针对实际样本修正，并复验日期可读、无时区的监测时间保留原钟点及显示依据，以及 6 项特征水位或库容字段、12 个库容离散点、12 个统计日与雨量对。切换日雨量、查看离散点表和点选曲线均在页面本地完成。

小时雨量、划界确权和巡查频率返回空结果。画像展示接口给出的工程位置与经纬原值，坐标系没有文档依据，因此地图面板标明实际缺口。合成样例另证实点线面叠加、地图操作、在线测试底图及断网复开。

桌面按工程概况、水情水位、库容空间、运行管理组织，来源与空结果在各区就地提示。移动端采用纵向阅读，390px 视口无整页横向溢出。首轮和修订候选保留于受控存储，本轮结果来自无参考图的测试 A。复用资源的能力由合成样例及 A 组实际交付验证；参考图效果对比待后续开展 B 组。

独立验收通过，结论覆盖大眼塘水库无参考图 A 和记录的 Chromium 场景。 [摘要、真实操作状态及取证索引](visual-evidence.json)实际响应正文和原始运行轨迹留在现有受控存储，本 Worktree 的 `.workspace/api-lite/visual-location` 记录其入口。
