# 智造 API 精简版 · 三轮水库设计规范与稳定性测试

本轮在 `codex/api-lite` 固定提交 `709603e`（引入水库画像设计规范 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md)、补充 [SKILL.md](../../../skills/app-builder/SKILL.md) 浏览器自检与跨栏防溢出指引，并将水库独立浏览器验证工具切换为轻量 Playwright 驱动 [verify_reservoir.py](../../../tools/evaluation/api_lite/verify_reservoir.py) + [reservoir-playwright.mjs](../../../tools/evaluation/api_lite/reservoir-playwright.mjs)）及 `gpt-6.2-sol/high`，仅针对水库画像 `reservoir-A` 启动 1 次独立 macOS 受限生成（`pageNo=1..3`、`pageSize<=12`）。[测试集登记](../../../tests/datasets/development/api-lite/suite.json) · [机读索引](stability-round-03.json)

## 核心结果与交付预览

| 验证维度 | 结论 | 说明 |
|---|---|---|
| 单次独立生成 | **ARTIFACT_CREATED** | 耗时 `792.66s`，产出 [index.html](../../../.workspace/api-lite/stability-r03/reservoir-A/index.html)（`2,348,841` 字节）与 [接口清单](../../../.workspace/api-lite/stability-r03/reservoir-A/selected-api.json)，主动读取 [SKILL.md](../../../skills/app-builder/SKILL.md) 与 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md) 等全部核心资源。 |
| 设计规范落地（视觉审查） | **基本落地** | 严格实现顶栏工程 Hero、4 张 KPI 指标卡、三栏 Bento 布局、`特征水位` SVG 大坝剖面（标注校核/设计/正常蓄/死水位）、`水雨情监测` 多标签页与双 Y 轴日趋势图、`水位与库容` 联动分页、`运行管理`（含巡查记录与除险加固）及 `工程档案`；细节尚有 2 项视觉观察见下文。 |
| Playwright 真实与 Mock 验证 | **PASS（19/19）** | 补齐两跳站码动态绑定（`hydro_1895022490979475458.st_guid -> hydro_1895019618250334210`）校验后，同一份 HTML 在 `--label 02` 取得 Playwright 全部 19 项检查 **PASS**：15 个只读 POST 全 HTTP 200（14 条有记录、1 条空结果）、Real `pageNo=2` 翻页（12 条）与 Mock 负毫秒/翻页全通过，零越界请求与零运行时错误。 |
| 桌面端与移动端视口收敛 | **PASS** | 彻底修复二轮横向溢出缺陷：首开与加载全部业务数据后桌面端均收敛至 `1440px`（二轮为 `1979px`），390px 移动端收敛至 `390px`（二轮为 `1153px`）。 |
| 数值精确核对 | **6/7 PASS（1 项判定口径差异）** | 身份、12 对水位库容、12 天日降雨量与日平均水位（兼容双 Y 轴系列匹配）、历史负毫秒（`comp_date` 渲染 `1956-10-01`）与零原始时间戳泄露全部 **PASS**；`rangeRegisterWithoutInventedGeometry` 为 `false`，因页面无坐标时仍挂载了空 `.maplibregl-canvas`（`mapCanvases=1`）展示“无底图 / 缺可定位几何”提示，而非伪造几何坐标。 |

预览文件：[index.html](../../../.workspace/api-lite/stability-r03/reservoir-A/index.html) · [桌面全页截图](../../../.workspace/api-lite/stability-r03/reservoir-A/desktop-full.png) · [桌面首屏截图](../../../.workspace/api-lite/stability-r03/reservoir-A/desktop.png) · [第 2 页截图](../../../.workspace/api-lite/stability-r03/reservoir-A/page2.png) · [移动端截图](../../../.workspace/api-lite/stability-r03/reservoir-A/mobile.png)

---

## 三轮同口径横向对比

| 指标 | Round 01（基线 `3ebd435`） | Round 02（`bcecd3a`） | Round 03（`709603e`） | 变化与趋势说明 |
|---|---:|---:|---:|---|
| 耗时 | `777.97s` | `788.98s` | `792.66s` | 稳定保持在约 13 分钟内，新增设计规范后仅 `+3.68s` |
| 输入 Token（缓存命中） | `1,240,953`（`1,169,536`） | `1,693,882`（`1,621,888`） | `1,404,723`（`1,319,808`） | 较二轮减少 `289,159`，命令轮次明显收敛 |
| 输出 / 推理 Token | `36,066` / `6,963` | `36,527` / `6,562` | `37,360` / `6,156` | 输出规模稳定 |
| 命令总次数 / 非零 | `24` / `2` | `65` / `2` | `23` / `6` | 命令显著收敛；非零退出含受限沙箱内无头浏览器探查（exit `134`/`1`） |
| 命中的核心设计文档 | 未设专项设计规范 | 未设专项设计规范 | `references/designs/reservoir-profile.md` | 首次在运行态命中场景化水库画像设计规范 |
| 接口调用覆盖与两跳关联 | 13 个静态直接过滤接口 | 12 个直接接口 + Real/Mock 翻页 | 15 个只读接口（含 `st_guid` 两跳动态绑定 + 除险加固/应急预案） | 覆盖度最高，首次主动按业务关联用测站 GUID 查小时雨情 |
| 桌面端加载后 `scrollWidth` | `<=1441`（PASS） | `1979px`（FAIL） | **`1440px`（PASS）** | 彻底消除宽表导致的桌面端横向溢出 |
| 移动端 390px `scrollWidth` | `<=391`（PASS） | `1153px`（FAIL） | **`390px`（PASS）** | 从二轮 `FAIL` 修复为完全贴合视口 |
| Playwright 独立验证耗时 | — | — | **~7s** | 由 `ego-browser` 切换至轻量 `playwright-core` 后稳定快速执行 |

---

## 本轮两次验证轨迹与根因（同 SHA-256 HTML）

本轮严格保留初次 `reservoir-01.json` 失败记录，仅完善验证器与数值核对脚本以支持新出现的工程合法用法，**未重跑 `generate.py` 刷榜**：

1. **`reservoir-01.json`（`UNVERIFIED_SCOPE` · 准入器缺两跳绑定支持）**：
   - 失败信息：`hydro_1895019618250334210 缺少工程的精确过滤`。
   - 根因核实：模型生成的 [selected-api.json](../../../.workspace/api-lite/stability-r03/reservoir-A/selected-api.json) 严格遵循了 `auth.txt` 允许的“可证明属于本工程的实体关联键”授权，通过 `hydro_1895022490979475458` 返回的水文站 `st_guid` 关联查询该站小时降雨量（`hydro_1895019618250334210`），并显式声明了 `bindings.${verifiedWaterStationGuid}`；原 `verify_reservoir.py` 仅校验了单跳工程字段精确过滤，未识别 `bindings`。
   - 修复与验证：升级 [verify_reservoir.py](../../../tools/evaluation/api_lite/verify_reservoir.py) 与 [reservoir-playwright.mjs](../../../tools/evaluation/api_lite/reservoir-playwright.mjs) 支持两跳 `dynamicBinding` 拦截与动态实参校验；同时升级 [check_reservoir_values.py](../../../tools/evaluation/api_lite/check_reservoir_values.py) 在双 Y 轴单图场景下优先按 `series.name` 匹配系列，避免被共享图表标题关键词同时命中水情折线和雨情柱状系列。
2. **`reservoir-02.json`（Playwright **PASS** 19/19）+ `values-02.json`（数值核对 6/7 PASS）**：
   - 验证对象保持完全一致的产物摘要 `550b3d50d4da5bd94913efb0c913a35b8b2a2b613c3425602d9cfb99b89279cc`。

---

## 本轮视觉与业务细节观察（供后续细化参考）

1. **无坐标时仍挂载空白 MapLibre 画布（导致 `values-02.json` 中 `rangeRegisterWithoutInventedGeometry: false`）**：
   - [index.html](../../../.workspace/api-lite/stability-r03/reservoir-A/index.html) 的 `ensureMap()` 在工程基本信息就绪后即挂载 `.maplibregl-canvas`（`mapCanvases=1`），虽然未伪造多边形或点位坐标（GeoJSON `features: []` 且提示 `"划界 · 空结果 · 来源返回 0 条"` / `"本页缺少可定位的边界几何"`），但触发了旧数值核对口径中的 `mapCanvases == 0` 断言。后续可在规范中明确“无任何有效点/面坐标时仅保留占位卡片，不初始化 WebGL 地图实例”，或调整门禁区分“空白占位画布”与“伪造几何”。
2. **SVG 水位剖面细节**：
   - 在 `390px` 移动端截图可见 SVG 剖面两侧文字略紧贴卡片内边距（虽整体 `scrollWidth === 390` 无视口溢出）；另源接口返回的 `"防洪高水位 -1 m"`（哨兵无效值 `-1`）未做无效数值兜底标注，保留了原值。
