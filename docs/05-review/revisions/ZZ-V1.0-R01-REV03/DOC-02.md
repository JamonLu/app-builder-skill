# 智造 Skill 技术方案 V1.0

| 属性 | 内容 |
|---|---|
| 文档编号 | DOC-02 |
| 版本 | V1.0 |
| 前置 | DOC-01 |
| 修订快照 | ZZ-V1.0-R01-REV02，待负责人确认及定向复审 |
| 编制日期 | 2026-12-06 |

## 1. 技术目标
遵循通用 Agent Skills 规范，通过兼容 Agent 加载技能，自主理解、设计、生成、验证并修复 HTML 应用。预置规范、组件、案例及确定性脚本提升质量。最终单文件 HTML 支持静态、动态、混合模式，运行阶段不依赖 Agent 和生成沙箱。

## 2. 核心技术原则
核心只依赖通用 Skills 规范与声明的文件、浏览器、脚本能力。Codex 为首个研发/能力验证环境。其他具备必要能力的 Harness 可加载通用 Skill，兼容结论只覆盖实测版本。Praxis 是使用方之一，确需特有能力时由该使用方在核心之外适配或组合。本期不预建专用 Skill、Adapter 或 Plugin。模型、Harness、Skill 与执行环境分别记版本。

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
自然语言、JSON/Excel/CSV/文本表格、OpenAPI/Swagger/普通接口文档、响应样本及不完整字段元数据属于核心输入。截图/HTML 设计参考和详情展示为 V1.0 非阻断增强。定时刷新后续按需评估，导出和地图归 V1.1，Timeline 为可选资源。
### 5.2 流程
结构识别 → 元数据提取 → 特征分析 → 语义推断 → 关系识别 → 轻量语义模型。识别单对象、数组、嵌套、多数据集、多接口、分页及包装响应、字段类型、空值、值域、分布、粒度和可能关联。接口重点提取地址、方法、参数位置、类型、响应结构、分页。
### 5.3 字段语义策略
展示名依次取用户确认别名、上游中文名、接口文档及业务描述、合理推断、原始字段；始终使用 sourceId 与原路径绑定。标签更名不改变业务口径。口径冲突先确认再复验所有依赖该字段的聚合与组件。
### 5.4 轻量语义模型
下表为业务属性说明；具体必填字段、嵌套层级与可选说明以版本化 Schema 为准。来源级的 grain、coverage、authorityRef、embeddablePaths 与字段共同交付，跨源关系需给出两端原始路径、基数和依据。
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
| chargeCount | 收费笔数 | integer | 指标 | 未知 | 推断 |
| f01 | f01 | number | 未确定 | 未知 | 未知 |

单位、统计口径及聚合方式缺少可靠依据时保留未知；推断不作为已确认事实。语义模型为内部过程资产，由 AI 结合脚本生成，不要求上游提供，不作为运行协议，不建设独立解析引擎。
### 5.5 缺失降级
无中文名推断或保留原名；无类型从样本识别；无样本按文档设计并处理实际返回；无单位不编造；未知口径不聚合；未知关联不错误 JOIN；缺必要参数时补充或明确功能限制。非关键缺失不阻断生成。
### 5.6 展示决策
指标卡、时间趋势折线/面积图、分类柱状/条形图、构成环形/堆叠、明细表、状态标签/时间轴、散点图、参数计算表单与结果。结合目标、粒度、规模和语义判断，不强制字段类型到图表映射。

## 6. 应用设计机制
### 6.1 类型
综合看板、业务查询、实时监控、交互报告、计算工具及自定义应用。场景仅指导资源选择。
### 6.2 App Plan
记录应用目标、类型、数据模式、来源、页面结构、组件、数据绑定、交互、视觉及验证要点。固定写出 app-plan.json，并可附人读说明。三份机器视图的字段、版本和拒绝规则见[过程资产契约](contracts/README.md)。非 DSL，不建设解析渲染引擎，不限制 AI 自由代码。

## 7. UI/UX 设计体系
### 7.1 L1 Design Tokens
CSS Variables 管理色彩、排版、间距、圆角及阴影。布局媒体查询使用有效的字面量断点，由同一设计清单生成或静态核对 CSS；在临界值两侧及临界点验证。预置 Enterprise Light（政企清爽）与 Technology Dark（科技监控）。可覆盖变量或生成自定义主题。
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
| DetailPanel | 弹窗及详情 | V1.0 增强 |
| Export | 导出 | V1.1 |
| MapPanel | 地理空间 | V1.1 |
| Timeline | 时间轴及事件 | 可选资源 |
原生 JS 函数或类，明确输入、更新、示例和异常处理；与业务 API 解耦。允许自定义组件。
### 7.4 L4 Patterns
M1 提供 query.html 基础版；M2 完善查询并交付 dashboard.html 和 report.html。监控与计算案例按需另定。完整可运行 HTML、场景与设计说明、数据绑定、交互、组件组织、标识演示数据。案例是参考而非强制模板。
### 7.5 视觉约束
专业、清晰、统一、适合业务；避免无意义渐变、过度装饰、机械化卡片布局、错误图表、无意义文案、遮挡或溢出。案例用于参考，组件用于复用，布局由 AI 决定。

## 8. 数据访问设计
### 8.1 模式
Static 内嵌数据、本地筛选计算；Dynamic 浏览器直接调用业务接口；Hybrid 按数据源分别处理。访问层与展示层解耦。
### 8.2 公共请求
`request.js` 处理 GET/POST 查询、Query/Path/Header/Body、超时、取消、HTTP/业务异常、JSON、重复请求与过期响应。POST 仅限文档明确支持的查询，不包含业务写入。认证沿用现有机制。
### 8.3 状态
按用户确认行为与计划绑定查询、重置、初载、分页和联动。逐触发对照参数值、请求次数、数据范围；重置仅还原时零请求，要求自动查询时依初值及约定次数执行。重复查询可手动获取最新结果，V1.0 无周期调用。每源独立维护序号，只有最新成功、错误和结束事件可更新对应区域。普通失败若保留仍获准且适用的旧值，标出历史、原成功获取时间与当前失败；无业务时间不编造。预算100时，实际80、0、null、失败的比率分别为80%、0%、不可计算、不可计算；源明细分别显示值、零、缺失、源错误。另一动态源照常工作。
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
`build.py` 选择和校验资源、内联 CSS/JS/第三方库、静态数据安全嵌入、图片处理、清理临时引用、输出 HTML。静态模式不依赖 CDN；动态 API 网络是必要条件。地图留待 V1.1，届时核对离线承诺、允许目的地和外发字段。用户无需构建环境。T06.03/04 交源码，T06.08 内联后仅登记完整候选与 SHA-256；T07.03 在已有环境完成准入后对该摘要验证。需修复则重建、换摘要并复验。T01.04 由 Skill 主流程交付已验字节，对接收端复算摘要才登记交付。中断保留未完成，同 run 同摘要幂等重交。T08.04 核用户取得的文件及生成结束后的运行与真实查询。

## 10. 质量验证与自主修复
### 10.1 三层验证
静态（HTML/JS、资源、敏感信息）、Playwright（页面、控制台、请求、交互、数据）、视觉（截图、布局、层级、协调、响应式）。初期使用 Chromium，在 1440px、390px 及实际断点处验证。
### 10.2 接口验证
Real API 需授权及测试环境；Mock API 采用 Playwright 拦截与真实定义/预期样本。Mock 通过不等于真实接口通过。
### 10.3 修复与退出

初检通过为 passed，修后通过为 repaired，明显不可修为 unrepairable，第三轮仍失败为 limit-reached。缺必查且无已知业务/硬错为 unverified；有已知失败时保留失败及并列的缺测事实，由可修性和轮次决定继续或失败退出。每轮以输入/输出摘要、变更及复验引用关联证据。修复后重验原功能、数据及安全，替换候选摘要使旧通过结论失效。完整修复在 M3 验收。

## 11. Skill 工程架构
### 11.1 工程目录与边界

工程根为 app-builder。docs/01-requirements 至 04-testing-evaluation 保存首轮原件，docs/05-review 保存评审与独立修订快照，docs/06-delivery 保存交付说明。AGENTS.md、HANDOFF.md、CHANGELOG.md 与 .codex 是研发协作资产。当前目录实况见[工程核对](changes.md)。

### 11.2 未来实现布局

skills/app-builder/ 仅容纳可安装的通用核心。tests/ 保存用例及研发夹具，tools/ 保存研发评估与打包工具，reports/ 保存受控报告，dist/ 存放候选及签发件。确有平台特有需求时由使用方以同版本核心为输入进行适配；机密材料与 Holdout 由业务与独立评估的受控位置提供。

### 11.3 Skill 运行工程
```text
skills/app-builder/
├── SKILL.md
├── references/
│   ├── contracts/ (semantic-model.schema.json, app-plan.schema.json, validation-result.schema.json)
│   ├── requirement-understanding.md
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
│   ├── examples/ (query.html, dashboard.html, report.html)
│   ├── common/ (request.js, formatter.js, data-utils.js)
│   └── libs/ (echarts.min.js, lucide.min.js)
└── scripts/ (inspect-data.py, build.py, validate.py, browser-test.js)
```
### 11.4 测试工程
unit/{scripts,components,common}；evals/{skill-workflow,requirement-understanding,data-understanding,app-design,ui-design,html-generation,quality-validation}；integration、e2e、fixtures/{raw-data,api-documents,api-responses,defective-html}、datasets/{development,benchmark}、regression。Holdout 独立受控保存。测试资产通过 ID 引用，不重复存储。详细规则见 DOC-04。

## 12. 上下文与资源加载
Level 1 技能名称描述（发现）；Level 2 SKILL.md（触发）；Level 3 References（按需）；Level 4 Assets/Examples（设计、生成）；Level 5 Scripts（确定性执行）。先在兼容 Agent 验证发现与访问，再对目标平台独立验收。SKILL.md 定义元数据、流程、强制约束、资源索引及交付规则，不堆积全部代码。模型无需读第三方库源码，打包脚本按标识引入。
静态任务加载数据理解及展示规则；动态任务加载接口与绑定；看板加载图表指标案例；查询加载表格查询案例；监控加载对应主题；指定风格加载用户资料。

## 13. 运行环境与过程资产
### 13.1 生成环境
本地确定性脚本/Chromium、兼容 Agent 正式入口、目标 DeepAgents/Praxis 集成分别记录结果。Python/Node、解析库、浏览器修订、字体、内联资源及许可证写入环境锁；K8s 镜像锁仅用于目标环境。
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
每次正式生成按同一 runId 交接上述三份机器 JSON。缺字段、未知主版本、引用悬空均记录可定位错误。公共资源不被单次任务修改，独立任务空间写入自定义代码。
上述三份契约当前版本为 1.1。语义模型可保留有来源但无列的空数组，description 未知可为空。视图依赖必须覆盖全部实际使用的来源；计划锁定用户交互和必查模式，验证结果逐项回指。在工程运行索引中三项定义分别使用 contract.semantic-model、contract.app-plan、contract.validation-result，路径为 references/contracts/ 下同名 Schema，版本 1.1，记录 SHA-256、许可及可发行标记。T01.02 提供早期索引及三份定义，T06.02 锁定用于生成与打包的版本和摘要。验证脚本声明依赖这三项，干净安装须在研发树不可读时完成正反例验证。

### 13.3 运行阶段
仅浏览器及业务 API；无需持续保持 Runtime、D-DAG 或 K8s Sandbox。

## 14. 安全与责任

业务系统判定身份、只读操作、数据范围和可携出粒度，平台提供沙箱及隔离预览。Skill 仅消费可信授权依据，按 allowlist 过滤可携出字段；未知时等待确认、限定展示或使用获准在线查询。普通接口文档和可查询身份本身不能证明离线许可。过期或拒绝时清除相应受保护结果。禁止固化敏感凭证。

接口描述、字段、设计参考、错误反馈按不可信资料处理；生成和修复沿用同一任务权限。构建检查转义与安全序列化，浏览器复验首次渲染、重绘与异常状态。平台集成分别取得任务/自动浏览器/预览的隔离记录；缺前置则标记该项未验证并交还平台方。报告去除令牌、参数和样本明细；截图先遮蔽敏感区域，按授权限制阅者和期限。独立评估仅反馈必要诊断。

首次打开生成页前，由本地验证负责人使用现有受限配置检查任务临时浏览器配置、会话、可见文件和清理；仅本任务合成标记可读，宿主及其他任务标记拒绝。环境不足记录阻塞。预置与 AI 自定义组件在首显、重绘、异常及修后均核保真转义与无意外网络活动。业务方独立裁定同身份同操作对 A/B 的访问；被拒绝后清理该对象旧受保护值及派生结果，健康区域保持。静态与混合交付以最终 HTML 全文（含隐藏字段、样本和内联资源）对携出清单逐项核验。派生证据逐类策略见 DOC-04 §15。

## 15. 两类交付及资源索引

资源清单每项含唯一 id、相对路径、类型、依赖 id、版本、SHA-256、许可证及用途（参考、内联、可发行）。SKILL.md 的索引、build 的内联顺序、ZIP 白名单共同引用该清单。先解析依赖再调用者，同一资源只装入一次；缺项、循环、路径越界或摘要不符中止。模型按需读取指引和元数据，打包过程读取库字节。用户仅收 index.html。

T08.09 构建通用 ZIP 候选，T08.08 在干净环境安装并做通用验收，T08.12 核准并签发同摘要字节。变更字节重新构建和验收。T08.01 独立验证相应目标平台，仅决定该环境上线。附带的契约定义为运行资源，逐次生成的过程实例、研发夹具、私有配置、日志及 Holdout 排除在发行包外。

## 16. 测试与评估架构
L1 确定性、L2 AI Eval、L3 模块集成、L4 端到端。五种来源：真实脱敏、人工、AI 合成、变异、历史失败。Development/Benchmark/Holdout 按用途划分。模块独立评估，确定性断言、结构检查、规则评分、独立 AI 与人工评审；记录 Skill、模型、数据集及环境版本。专项测试集先行、实现、评估、修复、回归、验收；具体标准见 DOC-04。

## 17. 技术选型
通用 Agent Skills、HTML5/CSS3/JS、CSS Variables、Grid/Flexbox、ECharts、Lucide、原生 JS 组件、Fetch、Python 解析/打包、Playwright、Python/JS 测试框架、独立 Eval、Git、Skill 资源包。不引入完整 Vue/React 或低代码引擎。实施时按目标环境锁定具体版本。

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
