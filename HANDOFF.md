# 智造 Skill · 总协调接续（API 精简版）

**仓库已收拢为 `main` / `develop` 双分支及三目录结构（`skills/app-builder/`、`eval/`、`docs/`）与发布脚本 `scripts/release_skill.py`，评测集精简聚焦于水库工程画像（`reservoir-A`）与河湖全景画像（`river-lake`）。**[简版方案](docs/README.md) · [新版状态](docs/state.json) · [河湖首轮报告](docs/reports/river-lake-round-01.md)

## 2026-12-09 八轮河湖全景画像验收、Skill 1.1.1 与数据集精简

完成 `river-lake`（河流与湖泊双模、20 个只读 STD 接口、脱敏投影、MapLibre 6.21 + proj4 2.23 `EPSG:4547` 影像底图及 ECharts 6.1.0 水情图）实测验收（[round-08](eval/results/round-08/river-lake/index.html) · [报告](docs/reports/river-lake-round-01.md)）；将 `app-builder` 升级至 `1.1.1-api-lite`，移除 `resource-index.json` 改为 `SKILL.md` 链接与 `[TODO:...]` 校验；整理仓库分支为 `main` / `develop`，清理 `eval/datasets/` 中的 `hydro`、`usgs`、`visual-basic` 及关联早期结果与报告，仅保留 `reservoir-A` 与 `river-lake`。

## 2026-12-09 七轮对齐参考图三栏布局与全量验收

在 `fe16b67`（升级 [reservoir-profile.md](skills/app-builder/references/designs/reservoir-profile.md)、[visualization.md](skills/app-builder/references/visualization.md) 与 [SKILL.md](skills/app-builder/SKILL.md)：锁定 48px 单顶栏 + 桌面一屏紧凑三栏、仅展示当前有真实数据的模块、强制内联 ECharts 6.1.0、严禁 `-1 m` 哨兵值、默认「水情」绘多日过程线并放开真实服务端分页至 `pageSize<=100`）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `1065.85s`，产物 `b5c5d147...` 存 [round-07](eval/results/round-07/reservoir-A/index.html)）。升级 [verify_reservoir.py](eval/verifiers/verify_reservoir.py) 与 [reservoir-playwright.mjs](eval/verifiers/reservoir-playwright.mjs) 支持 `calls[]` 底图条目与 `rel_dam_res -> att_dam_base` `in` 条件补齐绑定后，Playwright `--label 03` 取得 **20/20 PASS**（13 个必查接口 HTTP 200、12/12 `JX_ImageMap_4547` 卫星瓦片 HTTP 200、3 个 ECharts 实例、Real/Mock 翻页及 1440px/390px 零溢出）；视觉已全面对齐参考图且彻底清除 `-1 m`。`values-03.json` 为 4/7（30 天 Y 值逐点一致，仅 `dt` 按 UTC 格式化较 `+08:00` 晚 1 天，且隐藏无数据划界占位后不再打印 `划界`/`范围线` 字样），连同两处微调标签避让已记录待按需进入 Round 08。[七轮报告](docs/reports/stability-round-07.md)

## 2026-12-08 仓库按精简版收拢与发布脚本落地

1. **目录收拢**：清理历史 `docs/01~06/`、`docs/development/m1/`、`preflight/`、`reports/`、停用脚本、旧 REV03 契约及静态 `inspect-data.py`/`xlrd/`（保留在 Git 只读标签 `archive/pre-api-lite-cleanup-20261208`，未跟踪本地评审残留另备份于 `.workspace/archive/untracked-docs-05-review-20261208.tar.gz`）。原 `tests/` 与 `tools/` 合并为 [eval/](eval/)，[docs/](docs/) 拉平并保留技术架构汇报 HTML。
2. **Skill 本体净化与发布脚本**：[skills/app-builder/](skills/app-builder/) 仅保留现役 4 份 `references/` 与固定版本前端资源，[resource-index.json](skills/app-builder/resource-index.json) 同步更新校验摘要；新增 [scripts/release_skill.py](scripts/release_skill.py) 及单元测试 [test_release_skill.py](eval/unit/test_release_skill.py)，校验 frontmatter、哈希与安全边界后输出纯净目录、确定性 ZIP 与清单到 `dist/`。
3. **测试放开真实分页**：[verify_reservoir.py](eval/verifiers/verify_reservoir.py)、[reservoir-playwright.mjs](eval/verifiers/reservoir-playwright.mjs) 与 [suite.json](eval/datasets/suite.json) 已取消 `pageNo=1..3` 截断并提升单页上限至 `100` 条，下一轮对照参考图重构布局时将同步放开 `auth.txt`。

## 2026-12-08 六轮去冗余文案验收与水库画像接口缺口分析

在 `92a790b`（于 [visualization.md](skills/app-builder/references/visualization.md)、[dynamic-html.md](skills/app-builder/references/dynamic-html.md) 与 [reservoir-profile.md](skills/app-builder/references/designs/reservoir-profile.md) 落地界面去开发说明/审计口径规则，暂不改整体布局模板）与 Sol/high 下，对 `reservoir-A` 完成单次独立生成（耗时 `795.32s`，产物 `f731da6e...`）。视觉检查确认业务卡片已彻底去除 `来源 · xxx`、`已加载本页 N 条`、`时效待核实`、`源时区未知`、`高程基准待核实`、`GUID 用于关联业务表` 等冗余说明（技术口径外置至 `selected-api.json` 的 `displayNotes`），首开保持零网络，查询后成功加载 6 张 `JX_ImageMap_4547` 真实高清卫星影像瓦片（HTTP 200、0 失败），1440px/390px 零溢出且支持真实第 2 页翻页。诚实记录 `--label 01` 自动化检验 `18/20 PASS`（因本轮产物手写原生 `<canvas>` 未内联 `echarts.min.js`，导致 `chartRendered` 与 `check_reservoir_values.py` 失败，且日雨量 `0` 位于默认未激活的 `雨量` Tab），另残留 `防洪高水位 -1 m` 与默认实时单点曲线待下轮联动布局调整时一并修正。同步全量排查 OpenAPI `422` 路径与实测响应，沉淀 [水库画像接口与数据缺口梳理](docs/reservoir-profile-api-gap-analysis.md) 与 [六轮报告](docs/reports/stability-round-06.md)。

## 2026-12-08 公共可视化与一至五轮历史迭代记录

- **五轮真实卫星影像与全量验收（`b21fc37`）**：Playwright `--label 02`（**20/20 PASS**）与 `check_reservoir_values.py --label 02`（**7/7 PASS**）双通过，加载 6 张 `JX_ImageMap_4547`（`EPSG:4547`）真实高清瓦片（HTTP 200、0 失败）。[五轮报告](docs/reports/stability-round-05.md)
- **四轮 MapLibre 6.21 升级（`b3eba15`）**：完成 MapLibre 6.21.0 + proj4 2.23.0 单文件内联与严格 CSP 落地，Playwright `--label 05` 取得 19/20 PASS。[四轮报告](docs/reports/stability-round-04.md)
- **三轮水库设计规范（`709603e`）**：引入 [reservoir-profile.md](skills/app-builder/references/designs/reservoir-profile.md) 并升级 `playwright-core` 校验，取得 19/19 PASS。[三轮报告](docs/reports/stability-round-03.md)
- **二轮分页与溢出治理（`bcecd3a`）**：验证真实 `pageNo=2` 翻页与负毫秒格式化，暴露宽表溢出待修。[二轮报告](docs/reports/stability-round-02.md)
- **首轮稳定性测试（`3ebd43545954`）**：完成 `reservoir-A` 首轮生成与独立浏览器基线验收。[首轮报告](docs/reports/stability-round-01.md)
