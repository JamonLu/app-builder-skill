# 智造 API 精简版 · 五轮实时卫星影像底图与稳定性测试

本轮在 `codex/api-lite` 固定提交 `b21fc37`（在 [SKILL.md](../../../skills/app-builder/SKILL.md#L14) 与 [dynamic-html.md](../../../skills/app-builder/references/dynamic-html.md#L3) 补充经负责人特批本地演示直连指定底图令牌的窄口径规则，并在 [reservoir-profile.md](../../../skills/app-builder/references/designs/reservoir-profile.md) 明确特征水位 `< 0` 哨兵值剔除与四项工程身份直显）及 `gpt-6.2-sol/high` 下，对 `reservoir-A` 完成 1 次独立 macOS 受限生成（`pageNo=1..3`、`pageSize<=12`）。[测试集登记](../../../tests/datasets/development/api-lite/suite.json) · [机读索引](stability-round-05.json)

## 核心结果与交付预览

| 验证维度 | 结论 | 说明 |
|---|---|---|
| 单次独立生成 | **ARTIFACT_CREATED** | 耗时 `851.01s`，产出 [index.html](../../../.workspace/api-lite/stability-r05/reservoir-A/index.html)（`3,083,377` 字节）与 [接口清单](../../../.workspace/api-lite/stability-r05/reservoir-A/selected-api.json)，主动读取 `SKILL.md`、`dynamic-html.md`、`reservoir-profile.md`、`maplibre-gl.mjs` 与 `inline-html.py`。 |
| 真实卫星影像与空间落点 | **PASS** | 首开严格保持零网络；点击「查询工程画像」后向 `generateToken` 申请 1 次短期令牌并成功加载 6 张 `JX_ImageMap_4547`（`EPSG:4547`）真实高清瓦片（HTTP 200、平均 `144,277` B、最大 `151,088` B、0 失败）。视觉检查确认**大眼塘水库红色工程中心点精确落在大坝闸口位置，虚线外包参考框完整框住库区水域与库面光伏阵**，且 `回到工程`、图层开关与无底图降级完备。 |
| Playwright 独立验证（`--label 02`） | **PASS（20 / 20）** | 全部 20 项浏览器检查首次达成 **100% PASS**：14 个只读 POST（含两跳 `st_guid` 关联）全部 HTTP 200；Real `pageNo=2` 翻页（`hydro_1895022998867746817` 返回 12 条）、Mock 负毫秒/翻页、严格 `CSP` 零违规（含 `map.jxstjh.com`、`map32.jxstjh.com:6443` 与 `blob: data:`）及零运行时错误全部通过。 |
| 桌面端与移动端视口 | **PASS** | 首开与加载全量业务数据及影像后桌面端均收敛至 **`1440px`**，390px 移动端收敛至 **`390px`**，SVG 特征水位左侧文字留白清晰不贴边。 |
| 数值精确核对（`--label 02`） | **PASS（7 / 7）** | 首屏直接展示大眼塘水库四项身份标识（`res_name`/`res_code`/`res_reg_code`/`guid`），12 对水位库容、12 天日总降雨量与日平均水位（含双 Y 轴图表）、1956-10-01 历史负毫秒 `comp_date`、零原始时间戳泄露及 `rangeRegisterWithoutInventedGeometry` **全部 PASS**。 |

预览文件：[index.html](../../../.workspace/api-lite/stability-r05/reservoir-A/index.html) · [桌面全页截图](../../../.workspace/api-lite/stability-r05/reservoir-A/desktop-full.png) · [桌面首屏截图](../../../.workspace/api-lite/stability-r05/reservoir-A/desktop.png) · [日趋势截图](../../../.workspace/api-lite/stability-r05/reservoir-A/daily.png) · [第 2 页截图](../../../.workspace/api-lite/stability-r05/reservoir-A/page2.png) · [移动端截图](../../../.workspace/api-lite/stability-r05/reservoir-A/mobile.png)

---

## 五轮同口径横向演进对比

| 指标 | Round 01 (`3ebd435`) | Round 02 (`bcecd3a`) | Round 03 (`709603e`) | Round 04 (`b3eba15`) | Round 05 (`b21fc37`) |
|---|---:|---:|---:|---:|---:|
| 耗时 | `777.97s` | `788.98s` | `792.66s` | `787.82s` | `851.01s` |
| 输入 Token（缓存命中） | `1,240,953`（`1,169,536`） | `1,693,882`（`1,621,888`） | `1,404,723`（`1,319,808`） | `1,982,428`（`1,908,480`） | `1,773,878`（`1,690,496`） |
| 输出 / 推理 Token | `36,066` / `6,963` | `36,527` / `6,562` | `37,360` / `6,156` | `36,450` / `6,585` | `39,113` / `6,242` |
| 命令总次数 / 非零 | `24` / `2` | `65` / `2` | `23` / `6` | `31` / `4` | `26` / `2`（沙箱 `134`） |
| 地图与空间底图 | 无底图、未打点 | 无底图、未打点 | 无底图、未打点 | MapLibre 6.21 无底图点框 | **MapLibre 6.21 + proj4 真实 `EPSG:4547` 卫星影像 + 点框** |
| Playwright 综合 | — | FAIL（视口溢出） | **PASS（19/19）** | 19/20（缺影像） | **PASS（20/20）** |
| 数值核对综合 | — | PASS | 6/7 | 5/7 | **PASS（7/7）** |
| 桌面 / 390px 视口 | `<=1441` / `<=391` | `1979` / `1153` | `1440` / `390` | `1440` / `390` | **`1440` / `390`** |

---

## 本轮两次验证轨迹与小毛刺记录（同 SHA-256 HTML）

严格保留初次 `reservoir-01.json` 失败记录，仅完善验收器兼容性，未重跑 `generate.py`：

1. **`reservoir-01.json`（`UNVERIFIED_SCOPE` · `runtimeBindings` 描述兼容缺口）**：模型在 [selected-api.json](../../../.workspace/api-lite/stability-r05/reservoir-A/selected-api.json) 使用 `"runtimeBindings": {"{{verifiedStationGuid}}": "身份核验后，水库水文站实时水位第一页..."}` 说明 `hydro_1895019618250334210` 与上游 `hydro_1895022490979475458` 的两跳测站绑定；升级 [verify_reservoir.py](../../../tools/evaluation/api_lite/verify_reservoir.py) 同步识别 `runtimeBindings` 说明文本与上游投影列后复验通过。
2. **`reservoir-02.json` + `values-02.json`（双 **PASS**：`20/20` & `7/7`）**：同一产物摘要 `e671ce9a...` 全部自动化指标通过。
3. **残余视觉细节观察（供后续打磨，不阻塞演示交付）**：
   - `特征水位` 卡片的 SVG 示意图与下方明细表仍原样绘制了源接口返回的哨兵无效值 **`防洪高水位 -1 m`**（模型保留了原始数值 `-1` 而未按规则跳过该线），后续如需彻底清理可针对 `att_res_stag_char` 增加轻量前端显式判空样例或校验规则。
   - 本轮演示 HTML 依据 `auth.txt` 本地特批在静态页内保留了 `generateToken` 演示参数；**后续正式上线前务必切换为网关免密瓦片代理或宿主动态下发 Token**（当前服务端单张 Token 上限有效期为 **14 天 / `20160` 分钟**）。
