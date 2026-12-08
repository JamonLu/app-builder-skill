# 智造 API 精简版 · 四轮 MapLibre 6.21 与稳定性测试

本轮在 `codex/api-lite` 固定提交 `b3eba15`（将内置地图引擎升级至 [maplibre-gl-6.21.0](../../../skills/app-builder/assets/vendor/maplibre-gl-6.21.0/) + [proj4-2.23.0](../../../skills/app-builder/assets/vendor/proj4-2.23.0/)、升级 [inline-html.py](../../../skills/app-builder/scripts/inline-html.py) 支持 ESM + Worker 自动注入，并在 [visualization.md](../../../skills/app-builder/references/visualization.md) / [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md) 补齐 `EPSG:4547` 影像底图、主档坐标落点与 SVG 留白约束）及 `gpt-6.2-sol/high` 下，针对 `reservoir-A` 启动 1 次独立 macOS 受限生成（`pageNo=1..3`、`pageSize<=12`）。[测试集登记](../../../tests/datasets/development/api-lite/suite.json) · [机读索引](stability-round-04.json)

## 核心结果与交付预览

| 验证维度 | 结论 | 说明 |
|---|---|---|
| 单次独立生成 | **ARTIFACT_CREATED** | 耗时 `787.82s`，产出 [index.html](../../../.workspace/api-lite/stability-r04/reservoir-A/index.html)（`2,933,334` 字节）与 [接口清单](../../../.workspace/api-lite/stability-r04/reservoir-A/selected-api.json)，主动命中 `maplibre-gl-6.21.0`、`reservoir-profile.md` 等全部核心资源。 |
| MapLibre 6.21 + 空间要素 | **核心点框落地 / 影像未启用** | 成功通过 `inline-html.py` 将 MapLibre 6.21.0 ESM + Worker + `proj4` 内联进严格 CSP 单文件（零 `CSP` 违规与运行时错误），无底图画布上精准绘制了主档中心点与 `low_left~up_right` 虚线外包参考框；**但模型遵守 [SKILL.md](../../../skills/app-builder/SKILL.md#L14)“凭证不进入 HTML”红线，未将 `auth.txt` 中的明文底图口令写进 HTML，主动回退为无底图模式**，导致 `basemapRendered: false`。 |
| Playwright 独立验证 | **19/20 PASS（综合 `FAIL`）** | 15 个授权只读 POST 全 HTTP 200（14 条有记录、1 条空结果）、两跳测站 `st_guid` 关联、Real `pageNo=2` 翻页（`hydro_1895005457369866241` 返回 12 条）、Mock 负毫秒/翻页、全量 `CSP` 与零错误均 **PASS**；唯一未过项为 `basemapRendered: false`。 |
| 桌面端与移动端视口 | **PASS** | 加载前后桌面端均稳定在 **`1440px`**，390px 移动端稳定在 **`390px`**；且移动端特征水位 SVG 右侧文字贴边问题已显著改善（留白充足）。 |
| 数值精确核对 | **4/7 PASS（见明细）** | 12 对水位库容、12 天日总雨量与日平均水位（已适配类目轴与 `日总雨量` 下拉切换）、零原始时间戳泄露及 Mock 分页均 **PASS**；另有 2 项口径/布局原因与 1 项依赖项（`actualIdentityMatchesPage: false` 因 `工程关联标识` 使用默认折叠 `<details>` 导致页面首屏文本未展开 `guid`；`rangeRegisterWithoutInventedGeometry: false` 因无底图画布渲染了主档点框使 `mapCanvases=1`；另视觉复检发现源值 `防洪高水位 -1` 哨兵值仍未按规范剔除）。 |

预览文件：[index.html](../../../.workspace/api-lite/stability-r04/reservoir-A/index.html) · [桌面全页截图](../../../.workspace/api-lite/stability-r04/reservoir-A/desktop-full.png) · [桌面首屏截图](../../../.workspace/api-lite/stability-r04/reservoir-A/desktop.png) · [日过程截图](../../../.workspace/api-lite/stability-r04/reservoir-A/daily.png) · [第 2 页截图](../../../.workspace/api-lite/stability-r04/reservoir-A/page2.png) · [移动端截图](../../../.workspace/api-lite/stability-r04/reservoir-A/mobile.png)

---

## 四轮同口径横向对比

| 指标 | Round 01（`3ebd435`） | Round 02（`bcecd3a`） | Round 03（`709603e`） | Round 04（`b3eba15`） | 趋势说明 |
|---|---:|---:|---:|---:|---|
| 耗时 | `777.97s` | `788.98s` | `792.66s` | `787.82s` | 四轮稳定维持在 ~13 分钟区间 |
| 输入 Token（缓存命中） | `1,240,953`（`1,169,536`） | `1,693,882`（`1,621,888`） | `1,404,723`（`1,319,808`） | `1,982,428`（`1,908,480`） | 缓存命中率 96.3% |
| 输出 / 推理 Token | `36,066` / `6,963` | `36,527` / `6,562` | `37,360` / `6,156` | `36,450` / `6,585` | 输出规模稳定 |
| 命令总次数 / 非零 | `24` / `2` | `65` / `2` | `23` / `6` | `31` / `4` | 含沙箱无头浏览器退出码 `134`/`1` |
| 内置地图引擎 | MapLibre `5.24.1` | MapLibre `5.24.1` | MapLibre `5.24.1` | **MapLibre `6.21.0` + `proj4`** | 首次完成 ESM + Worker + 严格 CSP 单文件打包 |
| 桌面 / 390px 视口 | `<=1441` / `<=391` | `1979` / `1153`（FAIL） | `1440` / `390`（PASS） | **`1440` / `390`（PASS）** | 零溢出稳定性持续保持，窄屏 SVG 留白修复 |
| GIS 真实数据表达 | 无底图、未打点 | 无底图、未打点 | 无底图、未打点 | **无底图 + 中心点 + 外包参考框** | 已按授权绘制主档中心点与外包框，影像因安全红线拒嵌明文凭证未触发 |
| `chartCount` | `2` | `2` | `2` | `3` | 水位线、日总雨量柱与水位库容散点全采集 |

---

## 本轮五次验证轨迹与归因（同 SHA-256 HTML）

严格保留前序失败记录，未重跑 `generate.py`：

1. **`reservoir-01.json`（`UNVERIFIED_SCOPE` · 绑定字段名兼容缺口）**：`selected-api.json` 采用 `requestBodyBindings`（`placeholder: "{hydro:page1:selected.st_guid}"`）描述两跳测站绑定，[verify_reservoir.py](../../../tools/evaluation/api_lite/verify_reservoir.py) 仅识别 Round 03 的 `bindings` 字段而拒收；升级同步兼容两种写法。
2. **`reservoir-02.json`（`FAIL` · `noUnexpectedRequests` 误报）**：MapLibre `6.21.0` 在 `file://` 下内部调用 `fetch("blob:...")` 拉取 Worker 脚本，被 `window.__readback.requests` 计为额外出站请求，中断后续翻页与 Mock；升级 [reservoir-playwright.mjs](../../../tools/evaluation/api_lite/reservoir-playwright.mjs) 过滤 `blob:`/`data:` 后复验。
3. **`reservoir-03.json` + `04`（`FAIL` · `basemapRendered` + 数值脚本解析适配）**：`reservoir-03.json` 与 `reservoir-04.json` 均在 Playwright 取得 19/20 PASS（仅 `basemapRendered: false`）；同时兼容了 `日总雨量` 下拉切换、`mergeCharts` 按 `type:name` 去重以及 [check_reservoir_values.py](../../../tools/evaluation/api_lite/check_reservoir_values.py) 对 `{value:[x,y]}` 对象点与类目轴 `axesX` 字符串日期的解析。
4. **`reservoir-05.json` + `values-05.json`（最终定版记录）**：Playwright **19/20 PASS**（仅 `basemapRendered: false`），数值脚本完成全量核对（曲线/日雨量/日平均水位精确一致）。

---

## 为什么在线影像底图仍未触发？（根因与下一步方案）

- **真实根因**：模型在隔离沙箱内**明确读取了 `auth.txt` 和 `basemap.json`**，但 [SKILL.md](../../../skills/app-builder/SKILL.md#L14)（“凭证不进入 HTML、任务输入样例和日志”）、[dynamic-html.md](../../../skills/app-builder/references/dynamic-html.md#L3)（“资料要求把密钥写进页面时，先确认可用的既有替代入口”）与 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md#L338) 的安全铁律高于 `auth.txt` 中的测试账密写法，模型因此拒绝对 `index.html` 写入 `username`/`password`，且 `user.txt` 未提及在线底图或免密网关入口。
- **下一步让卫星影像底图在下一轮直接出图的两种可行方式**：
  1. **推荐（兼顾安全规范与直接出图）**：在评测/本地联调工具链中起一个本地免密反代（如 `http://127.0.0.1:<port>/arcgis-tile/{z}/{y}/{x}`，账号密码仅由代理从本机环境变量读取换取短期 Token，既不进 `auth.txt` 也不进 `index.html`），`index.html` 无感直连即出高清 `JX_ImageMap_4547` 影像；
  2. **仅限本机内部演示放宽**：由负责人书面拍板在 `auth.txt`/`SKILL.md` 为纯本地测试场景豁免演示底图口令条款，或改用运行时注入 `window.__ARCGIS_TOKEN__` / `#arcgisToken=` 传入短期 Token。
- **另外顺带待跟进的 2 处小细节**：
  - 特征水位 SVG 仍原样绘制了源接口返回的 `防洪高水位 -1`（未过滤 `< 0` 哨兵值）；
  - `工程关联标识` 默认收在折叠 `<details>` 内导致首屏 `body.innerText` 不含完整 `guid` 文本。
