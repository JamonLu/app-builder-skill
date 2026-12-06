# 智造 Skill 技术方案 V1.0

| 属性 | 内容 |
|---|---|
| 文档编号 | DOC-02 |
| 版本 | V1.0 |
| 前置 | DOC-01 |
| 状态 | 待评审 |
| 编制日期 | 2026-12-06 |

## 1. 技术目标
基于 DeepAgents Runtime 和 Agent Skills 机制，自主理解、设计、生成、验证并修复 HTML 应用。预置规范、组件、案例及确定性脚本提升质量。最终单文件 HTML 支持静态、动态、混合模式，运行阶段不依赖 Agent 和生成沙箱。

## 2. 核心技术原则
宽松输入、智能理解、规范化基础、自由化业务、确定性执行、渐进式加载、自动验证、测试集驱动、轻量交付。不建设专用低代码 DSL、渲染引擎、数据网关或独立应用后端。

## 3. 总体技术架构
### 3.1 分层
| 层 | 职责 |
|---|---|
| 流程编排 | SKILL.md、资源索引 |
| 智能决策 | 需求理解、数据理解、应用设计、代码生成 |
| 知识与资源 | References、主题、组件、案例、公共库 |
| 确定性执行 | Python、JavaScript、Playwright |
| 测试与评估 | Tests、Evals、Benchmark、Regression（研发保障） |
### 3.2 逻辑模块
| 编号 | 模块 | 职责 |
|---|---|---|
| MOD-01 | Skill 流程编排 | 触发、流程、加载和过程控制 |
| MOD-02 | 需求理解 | 应用目标、功能、用户意图 |
| MOD-03 | 数据理解 | 解析、结构、语义 |
| MOD-04 | 应用设计 | 布局、组件、数据绑定、交互 |
| MOD-05 | UI/UX 资源 | 主题、基础样式、组件、案例 |
| MOD-06 | 数据访问 | 静态处理、动态接口及公共请求 |
| MOD-07 | HTML 生成与打包 | 生成、复用、单文件打包 |
| MOD-08 | 质量验证与修复 | 静态、浏览器、视觉、自主修复 |
| MOD-09 | 测试与评估 | 专项测试、评估、版本对比和回归 |
单 Skill 实现，逻辑模块不等于独立服务或 Skill。

## 4. Skill 执行机制
### 4.1 主流程
识别需求及输入 → 判定数据模式 → 数据结构、接口、业务语义分析 → 确定应用目标及交互 → App Plan → 按需加载规范、主题、组件、案例 → 生成 HTML/CSS/JS → 内联打包 → 静态、浏览器、视觉检查 → 有限次修复 → 复验交付。
简单需求允许简化中间分析，但不可跳过必要的数据及质量检查。
### 4.2 AI 与脚本分工
AI 负责用户意图、字段语义、设计、组件选择、业务代码、视觉检查、缺陷修复。脚本负责文件解析、数据特征统计、公共资源打包、静态检查、浏览器测试及复验；AI 分析脚本结果，脚本辅助语义校验。确定性操作不反复交给模型。

## 5. 输入与数据理解
### 5.1 输入
自然语言、JSON/Excel/CSV/文本表格、OpenAPI/Swagger/普通接口文档、响应样本、完整或不完整元数据、截图及 HTML。无需专用上游协议。
### 5.2 流程
结构识别 → 元数据提取 → 特征分析 → 语义推断 → 关系识别 → 轻量语义模型。识别单对象、数组、嵌套、多数据集、多接口、分页及包装响应、字段类型、空值、值域、分布、粒度和可能关联。接口重点提取地址、方法、参数位置、类型、响应结构、分页。
### 5.3 字段语义策略
按显式元数据、接口及业务上下文、字段命名、实际值、用户需求辅助消歧；无法可靠识别则保留原名。显式定义优先；多个显式定义冲突应记录，不自行决定关键口径。
### 5.4 轻量语义模型
| 属性 | 含义 |
|---|---|
| sourceId | 数据源 |
| key | 原始字段名称 |
| path | 原始访问路径 |
| label | 展示名称 |
| type | 类型 |
| role | 指标、维度、时间、标识等 |
| unit | 单位 |
| aggregation | 有依据的聚合方式 |
| description | 业务描述 |
| semanticSource | 显式、推断或未知 |
| evidence | 判断依据 |

示例：`{"chargeDate":"2026-12-06","areaName":"城东区域","actualMoney":128600,"chargeCount":1682,"f01":256}`。

| 字段 | 展示名称 | 类型 | 角色 | 单位 | 来源 |
|---|---|---|---|---|---|
| chargeDate | 收费日期 | date | 时间维度 | — | 推断 |
| areaName | 区域名称 | string | 分类维度 | — | 推断 |
| actualMoney | 实收金额 | number | 指标 | 未知 | 推断 |
| chargeCount | 收费笔数 | integer | 指标 | 笔（推断） | 推断 |
| f01 | f01 | number | 未确定 | 未知 | 未知 |

单位、统计口径及聚合方式缺少可靠依据时保留未知；推断不作为已确认事实。语义模型为内部过程资产，由 AI 结合脚本生成，不要求上游提供，不作为运行协议，不建设独立解析引擎。
### 5.5 缺失降级
无中文名推断或保留原名；无类型从样本识别；无样本按文档设计并处理实际返回；无单位不编造；未知口径不聚合；未知关联不错误 JOIN；缺必要参数时补充或明确功能限制。非关键缺失不阻断生成。
### 5.6 展示决策
指标卡、时间趋势折线/面积图、分类柱状/条形图、构成环形/堆叠、明细表、状态标签/时间轴、地图、散点图、参数计算表单与结果。结合目标、粒度、规模和语义判断，不强制字段类型到图表映射。

## 6. 应用设计机制
### 6.1 类型
综合看板、业务查询、实时监控、交互报告、计算工具及自定义应用。场景仅指导资源选择。
### 6.2 App Plan
记录应用目标、类型、数据模式、来源、页面结构、组件、数据绑定、交互、视觉及验证要点。轻量结构化描述，JSON/YAML/Markdown 均可；需要自动评估的核心字段应提供机器可读结果。非 DSL，不建设解析渲染引擎，不限制 AI 自由代码。

## 7. UI/UX 设计体系
### 7.1 L1 Design Tokens
CSS Variables 管理颜色、字体、字号、行高、间距、圆角、阴影、断点。预置 Enterprise Light（政企清爽）与 Technology Dark（科技监控）。可覆盖变量或生成自定义主题。
### 7.2 L2 Foundations
Layout（Grid/Flex/响应式）、Typography、Form、Container、Navigation、Feedback（Loading/Empty/Error/Toast）、Utilities。明确命名空间、低耦合。
### 7.3 L3 Components
| 组件 | 能力 | 优先级 |
|---|---|---|
| MetricCard | 数值、单位、变化率 | P0 |
| ChartPanel | 渲染、更新、销毁、自适应 | P0 |
| QueryPanel | 查询、重置、参数 | P0 |
| DataTable | 明细、排序、分页、空值 | P0 |
| Feedback | 加载、空数据、异常 | P0 |
| DetailPanel | 弹窗及详情 | P1 |
| Export | 导出 | P1 |
| MapPanel | 地理空间 | P1 |
| Timeline | 时间轴及事件 | P1 |
原生 JS 函数或类，明确输入、更新、示例和异常处理；与业务 API 解耦。允许自定义组件。
### 7.4 L4 Patterns
`dashboard.html`、`query.html`、`monitoring.html`、`report.html`、`calculator.html` 五类案例。完整可运行 HTML、场景与设计说明、数据绑定、交互、组件组织、标识演示数据。案例是参考而非强制模板。
### 7.5 视觉约束
专业、清晰、统一、适合业务；避免无意义渐变、过度装饰、机械化卡片布局、错误图表、无意义文案、遮挡或溢出。案例用于参考，组件用于复用，布局由 AI 决定。

## 8. 数据访问设计
### 8.1 模式
Static 内嵌数据、本地筛选计算；Dynamic 浏览器直接调用业务接口；Hybrid 按数据源分别处理。访问层与展示层解耦。
### 8.2 公共请求
`request.js` 处理 GET/POST 查询、Query/Path/Header/Body、超时、取消、HTTP/业务异常、JSON、重复请求与过期响应。POST 仅限文档明确支持的查询，不包含业务写入。认证沿用现有机制。
### 8.3 状态
idle/loading/success/empty/error；避免旧响应覆盖新查询，多接口独立或按依赖顺序加载。
### 8.4 准确性
原始字段映射、区分 null 与零、数值排序、当前页不等于全量、精度敏感计算、模拟数据不得冒充真实结果、检查关联键与粒度及重复记录。
### 8.5 访问边界
直接访问已授权业务 API；跨域、认证、网络已解决，不新建网关，不生成未授权地址，不固化长期凭证。

## 9. HTML 生成与打包
### 9.1 生成策略
公共主题、组件、依赖复用；AI 负责布局、绑定、接口代码、自定义业务逻辑；脚本负责固定依赖按需内联。非固定模板或 DSL 引擎。
### 9.2 内部结构
Document / Styles / Libraries / Components / Data Sources / Data Processing / Application Logic / Initialization。
### 9.3 打包
`build.py` 选择和校验资源、内联 CSS/JS/第三方库、静态数据安全嵌入、图片处理、清理临时引用、输出 HTML。静态模式不依赖 CDN；动态 API 网络是必要条件。地图等外部能力应标识运行条件。用户无需构建环境。

## 10. 质量验证与自主修复
### 10.1 三层验证
静态（HTML/JS、资源、敏感信息）、Playwright（页面、控制台、请求、交互、数据）、视觉（截图、布局、层级、协调、响应式）。建议 1440px 和 390px。
### 10.2 接口验证
Real API 需授权及测试环境；Mock API 采用 Playwright 拦截与真实定义/预期样本。Mock 通过不等于真实接口通过。
### 10.3 修复
生成→检查→问题→AI 修复→复验，默认最多三轮，可配置。不得删减必要功能规避失败。
### 10.4 失败处理
通过正常交付；非关键问题说明限制；关键问题继续修复或标记失败；未真实验证明确标记；达到上限终止并记录，不能伪造通过。

## 11. Skill 工程架构
### 11.1 项目总体结构（原方案）
```text
app-builder-project/
├── docs/
│   ├── 01-requirements/
│   ├── 02-technical-design/
│   ├── 03-implementation/
│   ├── 04-testing-evaluation/
│   └── 05-delivery/
├── skills/app-builder/
├── tests/ (unit, evals, integration, e2e, fixtures, datasets, regression)
├── tools/ (evaluation, benchmark, packaging)
├── reports/
├── dist/
├── AGENTS.md
├── README.md
└── CHANGELOG.md
```
### 11.2 职责
单 Git 仓库，文档、运行资源、测试、辅助工具、报告和发布物分离。AGENTS.md 指导研发 Agent；SKILL.md 指导运行 Agent。
### 11.3 Skill 运行工程
```text
skills/app-builder/
├── SKILL.md
├── references/
│   ├── input-guide.md
│   ├── data-understanding.md
│   ├── chart-selection.md
│   ├── app-design.md
│   ├── ui-design.md
│   ├── component-guide.md
│   ├── api-integration.md
│   ├── html-standard.md
│   └── quality-standard.md
├── assets/
│   ├── themes/ (enterprise-light.css, technology-dark.css)
│   ├── foundations/ (layout.css, typography.css, form.css, common.css)
│   ├── components/ (metric-card.js, chart-panel.js, query-panel.js, data-table.js, feedback.js)
│   ├── examples/ (dashboard.html, query.html, monitoring.html, report.html, calculator.html)
│   ├── common/ (request.js, formatter.js, data-utils.js)
│   └── libs/ (echarts.min.js, lucide.min.js)
└── scripts/ (inspect-data.py, build.py, validate.py, browser-test.js)
```
### 11.4 测试工程
unit/{scripts,components,common}；evals/{skill-workflow,requirement-understanding,data-understanding,app-design,ui-design,html-generation,quality-validation}；integration、e2e、fixtures/{raw-data,api-documents,api-responses,defective-html}、datasets/{development,benchmark}、regression。Holdout 独立受控保存。测试资产通过 ID 引用，不重复存储。详细规则见 DOC-04。

## 12. 上下文与资源加载
Level 1 技能名称描述（发现）；Level 2 SKILL.md（触发）；Level 3 References（按需）；Level 4 Assets/Examples（设计、生成）；Level 5 Scripts（确定性执行）。具体发现及访问由 DeepAgents 集成验证。SKILL.md 定义元数据、流程、强制约束、资源索引及交付规则，不堆积全部代码。模型无需读第三方库源码，打包脚本按标识引入。
静态任务加载数据理解及展示规则；动态任务加载接口与绑定；看板加载图表指标案例；查询加载表格查询案例；监控加载对应主题；指定风格加载用户资料。

## 13. 运行环境与过程资产
### 13.1 生成环境
Praxis DeepAgents Runtime + K8s Sandbox，预置 Python、Node.js、数据解析依赖、Playwright/浏览器、字体及 Skill 资源。具体版本、镜像、资源配置实施阶段确定。
### 13.2 任务空间
```text
workspace/{run-id}/
├── input/
├── analysis/ (data-profile.json, semantic-model.json)
├── design/app-plan.json
├── src/
├── validation/ (screenshots/, validation-result.json)
└── output/index.html
```
按复杂度生成过程资产，自动评估时输出机器可读中间结果。公共资源不被单次任务修改，独立任务空间写入自定义代码。
### 13.3 运行阶段
仅浏览器及业务 API；无需持续保持 Runtime、D-DAG 或 K8s Sandbox。

## 14. 安全设计
不可信数据和接口文档、提示词注入、长期 Token、未授权接口、外部请求、静态数据泄露及任务隔离均需检查。使用现有受控预览环境，不直接注入平台 DOM。业务授权不能仅靠前端校验；具体预览隔离及凭证传递沿用已有机制并在集成验证。

## 15. 研发态与运行态
研发态包含 docs、源码、测试集、工具、评估报告、构建发布。运行态仅 SKILL.md、References、Assets、Scripts（包括产物验证脚本）。不打包研发测试集、报告、内部文档或 Holdout。
发布前验证元数据、结构、依赖、资源、评估准入和敏感信息。语义化版本；`dist/app-builder-1.0.0.zip` 作为分发包，解包到 DeepAgents 可访问目录。

## 16. 测试与评估架构
L1 确定性、L2 AI Eval、L3 模块集成、L4 端到端。五种来源：真实脱敏、人工、AI 合成、变异、历史失败。Development/Benchmark/Holdout 按用途划分。模块独立评估，确定性断言、结构检查、规则评分、独立 AI 与人工评审；记录 Skill、模型、数据集及环境版本。专项测试集先行、实现、评估、修复、回归、验收；具体标准见 DOC-04。

## 17. 技术选型
DeepAgents、Agent Skills、K8s Sandbox、HTML5/CSS3/JS、CSS Variables、Grid/Flexbox、ECharts、Lucide、原生 JS 组件、Fetch、Python 解析/打包、Playwright、Python/JS 测试框架、独立 Eval、Git、Skill 资源包。不引入完整 Vue/React 或低代码引擎。具体版本实施初始化确定。

## 18. 技术风险与控制
语义与口径错误（元数据优先、粒度检查、断言）；代码不稳定（复用、浏览器验证）；UI 不稳定（设计体系、案例、视觉评估）；模型不确定（多次评估、回归）；上下文过大（渐进加载、脚本）；接口异常（请求工具、Mock）；依赖变化（锁定内联）；修复引入问题（复验）；过拟合（基准与保留集）；安全风险（转义、资源检查、隔离）。

## 19. 需求与技术追溯
| 需求组 | 模块 |
|---|---|
| FR-01 | MOD-01、MOD-03 |
| FR-02 | MOD-02 |
| FR-03 | MOD-03 |
| FR-04 | MOD-04、MOD-05 |
| FR-05 | MOD-06 |
| FR-06 | MOD-04、MOD-05、MOD-07 |
| FR-07 | MOD-07 |
| FR-08 | MOD-08 |
| NFR | 各模块及 MOD-09 |
| AC | MOD-09 |

## 20. 总结
单 Skill、分模块、资源化、测试集驱动；AI 理解设计生成，预置资源保障质量，脚本确定性执行，测试驱动迭代。生成与运行分离，最终独立 HTML。
