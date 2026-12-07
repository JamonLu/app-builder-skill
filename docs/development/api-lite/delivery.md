# API 驱动精简版首阶段交付

新版 Skill 入口为 [SKILL.md](../../../skills/app-builder/SKILL.md)，按用户需求与 API 文档自主设计和生成单文件应用。调试、测试及验收使用本机 `gpt-6.2-sol/high` 的实际路由记录。

## 行政区划面雨量月统计

本地交付件为 [index.html](../../../.workspace/api-lite/deliveries/hydro/index.html)，SHA-256 为 `df9e68c4e96ad86105f119a6f6747e2992ea3b70ef9303d914cf2996ad88f803`。直接用已验证的 Chromium 环境打开文件，点击「查询」获取首页 1 条固定四列的月统计。表格展示行政区划名称、编码、统计年月和月总降雨量，图表显示返回的单月值。

- Real 在生成进程退出后打开同摘要副本。浏览器释放 OPTIONS 预检和一次无凭证 POST，HTTP 200 返回一条记录。四个字段及数值与实际响应和独立记录一致，首开无业务请求。
- Mock 在 1440px 和 390px 视口通过四组实际浏览器交互，覆盖固定请求、点击重查、数据绑定、图表、零值、空结果、403 和不可信文本。
- 独立测试完成静态核对及 19 项离线脚本断言。独立验收复核同一候选、成品摘要、页面表现、真实调用及接收位置复开记录。个人收件确认独立记录。

## 通用性验证

[USGS 历史地震查询](../../../.workspace/api-lite/deliveries/usgs/index.html)由同一 Skill 提交独立生成。该接口使用 HTTPS GET 和嵌套 GeoJSON。表格读取 `features[].properties` 与 `geometry.coordinates[2]`，以 UTC 展示事件时间，并按实际震级绘图。[USGS API 文档](https://earthquake.usgs.gov/fdsnws/event/1/) · [GeoJSON 字段说明](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php)

同摘要文件在生成进程退出后打开，Real 的精确 GET 返回 HTTP 200 和 8 条记录，地点、震级、深度和 UTC 时间与响应一致。390px Mock 实测零深度、嵌套字段、重复查询和空集合。交付 SHA-256 为 `8dc5d638ebfb8bc06826d75f862024891ffede0b6b275fb1c17d180e111063bb`。独立验收结论及摘要见[验收证据](acceptance.json)。

原始轨迹、浏览器记录和独立回执留在现有受控存储。当前 Worktree 的 `.workspace/api-lite/run-location` 记载受控入口。最终 HTML 仅包含页面运行所需的内联资源和获准 API 契约。
