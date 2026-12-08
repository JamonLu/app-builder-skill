# 工程目录与文件说明

> **先记住一个总划分：**
> 整个仓库 = **1 个真正对外发布的产品本体**（[skills/app-builder/](../../skills/app-builder/)） + **日常研发与自动测试脚手架**（[tests/](../../tests/)、[tools/evaluation/api_lite/](../../tools/evaluation/api_lite/)、[api-lite/](api-lite/)、`.workspace/`） + **历史设计评审与旧方案归档**（`docs/01~06/`、[m1/](m1/)、[reports/](../../reports/)）。

---

## 一、顶层目录与根目录文件一览

| 目录 / 文件 | 一句话职责 | 平时是否需要关注 |
|---|---|---|
| [skills/app-builder/](../../skills/app-builder/) | **唯一真正对外发布的 Skill 本体**。装有给 AI 读的提示词、指导手册、前端主题/组件/图表库与打包脚本。 | **核心，经常看** |
| [tests/](../../tests/) | **测试题集与单元测试**。存放用于检验 Skill 的需求文本、公开 API 契约、测试清单及 Python 单测。 | **核心，经常看** |
| [tools/](../../tools/) | **自动化跑测与研发辅助工具**。负责自动调模型生成 HTML、拉起 Chromium 实测、权限隔离和评审收件。 | **核心，跑测时看** |
| [docs/development/api-lite/](api-lite/) | **当前主线（API 精简版）的账本与报告**。记录方案、当前状态、交付验收和稳定性测试结论。 | **核心，查进度看** |
| `.workspace/`（Git 忽略） | **本地临时运行区**。保存模型生成的 `index.html`、浏览器截图及外部受控目录定位文件，不随仓库提交。 | **看成品或截图时看** |
| [docs/01-requirements/](../01-requirements/) ~ `docs/06-delivery/` 与 [docs/development/m1/](m1/) | **历史方案与评审档案**。早期完整架构（`ZZ-V1.0-R01-REV03`）的需求、设计、7 角色多轮评审和 M1 归档记录。 | **历史归档，基本不用翻** |
| [reports/preflight/](../../reports/preflight/) | 早期预检演练的脱敏报告（HTML/JSON）。 | **历史归档** |
| `.codex/` | 本机 Codex 运行时的统一模型与角色配置（`gpt-6.2-sol/high`）。 | 改模型或角色配置时看 |
| [README.md](../../README.md) | 工程总览与常用入口索引。 | 接手时看 |
| [AGENTS.md](../../AGENTS.md) | 工程协作规范、角色权限与提交纪律。 | 接手时看 |
| [HANDOFF.md](../../HANDOFF.md) | 总协调交接状态、最新进展和待决策事项。 | 接手时看 |
| [CHANGELOG.md](../../CHANGELOG.md) | 版本与基线变更历史。 | 查历史变更时看 |
| [.gitignore](../../.gitignore) | 采用白名单纳管机制（`/*` 后逐项放行），隔离 `.workspace/` 与外部受控数据。 | 新增顶层目录或文档时确认 |

---

## 二、核心产品本体：`skills/app-builder/`

这里是要交给 AI 使用并最终打包发布的 Skill 本体，按职责分为 4 层：

### 1. 主入口
- [SKILL.md](../../skills/app-builder/SKILL.md)：AI 触发 `app-builder` 时首先读取的总指令（当前版本 `1.1-api-lite`），定义契约核对、任务驱动设计、授权直连、单文件打包和成品自检的完整规则。

### 2. 参考说明书（`references/`）
- **当前精简版主力手册**（AI 按需查阅）：
  - [dynamic-html.md](../../skills/app-builder/references/dynamic-html.md)：如何安全直连业务 API、处理认证/匿名例外与单文件 HTML 交付。
  - [visualization.md](../../skills/app-builder/references/visualization.md)：何时选用 ECharts、MapLibre、表格/查询组件及排版视觉指引。
  - [openapi.md](../../skills/app-builder/references/openapi.md)：面对大型 OpenAPI 文档时如何使用系统命令按需检索操作和字段。
  - [reservoir-profile.md](../../skills/app-builder/references/designs/reservoir-profile.md)：水库工程画像页面设计规范（Token、三栏布局、SVG 大坝特征水位剖面与响应式防溢出约定）。
- **早期 REV03 留存参考与 Schema 契约**（精简版不再强制走中间协议，保留供参考）：
  - [requirement-understanding.md](../../skills/app-builder/references/requirement-understanding.md)、[data-understanding.md](../../skills/app-builder/references/data-understanding.md)、[api-integration.md](../../skills/app-builder/references/api-integration.md)、[intake/receipt.md](../../skills/app-builder/references/intake/receipt.md)。
  - `references/contracts/`：[semantic-model.schema.json](../../skills/app-builder/references/contracts/semantic-model.schema.json)、[app-plan.schema.json](../../skills/app-builder/references/contracts/app-plan.schema.json)、[validation-result.schema.json](../../skills/app-builder/references/contracts/validation-result.schema.json)。
- **资源清单与哈希校验**：
  - [resource-index.json](../../skills/app-builder/resource-index.json)：记录参考文档与契约文件的路径、版本、许可与 SHA-256。

### 3. 可复用前端素材（`assets/`）
- **主题与布局**：[enterprise-light.css](../../skills/app-builder/assets/themes/enterprise-light.css)（企业浅色主题）、[layout.css](../../skills/app-builder/assets/foundations/layout.css)（基础布局）、[breakpoints.json](../../skills/app-builder/assets/foundations/breakpoints.json)（响应式断点）。
- **公共请求与 UI 组件**：[request.js](../../skills/app-builder/assets/common/request.js)（HTTP 请求工具）、[data-table.js](../../skills/app-builder/assets/components/data-table.js)（表格）、[query-panel.js](../../skills/app-builder/assets/components/query-panel.js)（筛选查询面板）、[enterprise.css](../../skills/app-builder/assets/components/enterprise.css)（组件样式）。
- **固定版本第三方可视化库**（`assets/vendor/`）：
  - [echarts-6.1.0/](../../skills/app-builder/assets/vendor/echarts-6.1.0/)（Apache ECharts 6.1.0 压缩包与许可证）。
  - [maplibre-gl-6.21.0/](../../skills/app-builder/assets/vendor/maplibre-gl-6.21.0/)（MapLibre GL JS 6.21.0 ESM、Worker、CSS 与许可证，支持单文件内联与自定义平面投影）与 [proj4-2.23.0/](../../skills/app-builder/assets/vendor/proj4-2.23.0/)（proj4js 2.23.0 坐标系换算库）。
  - [versions.json](../../skills/app-builder/assets/vendor/versions.json)：登记第三方库版本、来源、许可证与校验摘要。

### 4. 辅助脚本（`scripts/`）
- [inline-html.py](../../skills/app-builder/scripts/inline-html.py)：将 HTML、CSS、JavaScript 及所需静态资源内联打包为可独立打开的单文件 `index.html`。
- [inspect-data.py](../../skills/app-builder/scripts/inspect-data.py) 与 [xlrd/](../../skills/app-builder/scripts/xlrd/)：探查 Excel/CSV/JSON 静态数据的辅助脚本及内置 `xlrd` 库。

---

## 三、测试、工具与进度账本的 4 步联动关系

`tests/`、`tools/`、`.workspace/` 与 `docs/development/api-lite/` 共同构成一次完整的出题、答题、批卷和记账闭环：

1. **① 准备题目（`tests/`）**
   - [tests/datasets/development/api-lite/suite.json](../../tests/datasets/development/api-lite/suite.json)：登记当前 4 个稳定性测试用例：
     - **公开用例**（题目直接留在仓库中）：[usgs/](../../tests/datasets/development/api-lite/usgs/)（USGS 历史地震查询）、[visual-basic/](../../tests/datasets/development/api-lite/visual-basic/)（监测与空间联动合成演练）。
     - **受控业务用例**（含真实业务接口文档与身份样本，不随仓库分发，放在工作区外受控目录，通过 `.workspace/` 下的定位文件指向）：`hydro`（行政区划面雨量月统计）、`reservoir-A`（无参考图大眼塘水库工程画像）。
   - `tests/unit/`：[test_role_routing.py](../../tests/unit/test_role_routing.py)（角色路由单测）与 [test_visual_resources.py](../../tests/unit/test_visual_resources.py)（可视化资源完整性单测）。

2. **② 自动生成 HTML（`tools/evaluation/api_lite/generate.py`）**
   - [generate.py](../../tools/evaluation/api_lite/generate.py) 按指定 Git 提交分发 `skills/app-builder/`，把测试输入放入隔离会话并调用模型自主生成单文件 `index.html`，产物及执行记录落到 `.workspace/` 或受控目录（详见 [api_lite/README.md](../../tools/evaluation/api_lite/README.md)）。

3. **③ Chromium 浏览器自动验收集（`tools/evaluation/api_lite/` 及其他工具）**
   - 固定接口用例验证：[verify_fixed.py](../../tools/evaluation/api_lite/verify_fixed.py) + [fixed-browser.js](../../tools/evaluation/api_lite/fixed-browser.js)（分别测 `hydro` 与 `usgs` 的 Mock 和 Real）。
   - 合成可视化验证：[verify_visual.py](../../tools/evaluation/api_lite/verify_visual.py) + [visual-browser.js](../../tools/evaluation/api_lite/visual-browser.js)（测 ECharts、MapLibre、WebGL 2、断网运行与公开测试底图）。
   - 真实水库画像验证：[verify_reservoir.py](../../tools/evaluation/api_lite/verify_reservoir.py) + [reservoir-browser.js](../../tools/evaluation/api_lite/reservoir-browser.js) + [check_reservoir_values.py](../../tools/evaluation/api_lite/check_reservoir_values.py)（核对实际操作、身份前置校验、过滤投影与页面数值）。
   - 结果汇总：[summarize.py](../../tools/evaluation/api_lite/summarize.py)。
   - **其余辅助工具**：[tools/development/](../../tools/development/)（角色受限目录权限隔离、审计与门禁检查）、[tools/evaluation/cases/](../../tools/evaluation/cases/)、[tools/evaluation/datasets/](../../tools/evaluation/datasets/)、[preflight.py](../../tools/evaluation/preflight.py)（通用评估测试集与预检工具）、[review_round.py](../../tools/review_round.py)（早期 7 角色设计评审工具）。

4. **④ 记录验收与稳定性账本（`docs/development/api-lite/`）**
   - [state.json](api-lite/state.json)：精简版主线总状态机。
   - [api-lite/README.md](api-lite/README.md)：精简版范围、继承资产、研发计划与成品验收标准。
   - [delivery.md](api-lite/delivery.md) 与 [acceptance.json](api-lite/acceptance.json)：首阶段（`hydro`、`usgs`）交付说明与独立验收证据。
   - [visual-validation.md](api-lite/visual-validation.md) 与 [visual-evidence.json](api-lite/visual-evidence.json)：公共可视化与大眼塘水库真实画像验收报告与取证索引。
   - [stability-round-01.md](api-lite/stability-round-01.md) 与 [stability-round-01.json](api-lite/stability-round-01.json)：首轮 4 用例独立稳定性测试报告与机读索引。

---

## 四、历史归档与变更边界提醒

- **冻结基线档案**：`docs/01~06/` 对应 V1.0 正式设计基线 `ZZ-V1.0-R01-REV03`（登记于 [design-baseline-freeze.md](../05-review/decisions/2026-12-07/design-baseline-freeze.md)），原 M1 研发记录归档在 [rev03-archive.md](m1/rev03-archive.md)。冻结基线不能直接就地修改，确需变更须另存候选并取得负责人批准。
- **运行态 Skill 基线**：当前 `skills/app-builder/` 处于首轮稳定性测试基线 `api-lite-stability-baseline-20261208`，在负责人确认下一轮定向优化范围前保持只读冻结。
- **最终打包口径**：对外发布打包仅从 `skills/app-builder/` 中选取运行必需的 `SKILL.md`、`references/`、`assets/`、`scripts/` 等资源；方案文档、测试集、评测工具和 `.workspace/` 临时产物均留在研发工程内。
