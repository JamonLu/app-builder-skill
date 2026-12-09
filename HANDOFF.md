# 智造 Skill · 总协调接续（API 精简版）

**仓库已收拢为 `main` / `develop` 双分支及三目录结构（`skills/app-builder/`、`eval/`、`docs/`）与发布脚本 `scripts/release_skill.py`，评测结果目录按 Skill 版本隔离存放（`eval/results/v<version>/`），核心评测集聚焦于水库工程画像（`reservoir-A`）与河湖全景画像（`river-lake`）。** [简版方案](docs/README.md) · [新版状态](docs/state.json) · [v1.1.1 验收报告](docs/reports/v1.1.1-api-lite.md)

## 2026-12-09 `v1.1.1-api-lite` 版本隔离全量回归验收

1. **Skill 升级与发版体系**：将 `app-builder` 升级至 `1.1.1-api-lite`，移除 `resource-index.json` 改为 `SKILL.md` 本地链接、`references/` 一致性与 `[TODO:...]` 占位校验，并同步发布至公司 GitLab Skill 仓库与本机目录；补充新版技术架构汇报 HTML（[架构图](docs/智造-Skill-V1.1-API精简版-技术架构-汇报精简版.html)）。
2. **数据集精简与版本隔离重跑**：在 `eval/datasets/` 保留 `reservoir-A` 与 `river-lake`（均含精简版 `user.txt` 与口语化 `user-casual.txt`），清理旧版 `round-01` ~ `round-08` 产物；基于 `skills/app-builder/`（`1.1.1-api-lite`）从零前向重新生成并通过 `ego-browser` Chromium 联网实测与契约校验（[meta.json](eval/results/v1.1.1-api-lite/meta.json) · [验收报告](docs/reports/v1.1.1-api-lite.md)）：
   - **`reservoir-A`（大眼塘水库）**：21 个只读 STD POST 经 `verify_reservoir.py` `admit()` 全项通过；首开 0 请求/0 报错，40 次 API POST HTTP 200，Token 200 + 8 张 `JX_ImageMap_4547` 卫星瓦片 200，ECharts 6.1.0 与 MapLibre 6.21 + proj4 2.23 正常，无 `-1 m`，1440px/390px 零横向溢出。
   - **`river-lake`（赣江 / 鄱阳湖）**：20 个只读 STD POST 全量契约校验通过；首开 0 请求/0 报错，107 次 API POST HTTP 200，Token 200 + 28 张 `JX_ImageMap_4547` 卫星瓦片 200，日值水情真实第 2 页服务端翻页通过（`第 2 / 91 页 · 共 2715 条`），严格脱敏零手机号泄露，无 `-1 m`，1440px/390px 零横向溢出。
