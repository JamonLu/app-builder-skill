# 智造 Skill · app-builder

当前分支 `api-lite` 面向 API 驱动动态应用，根据用户需求和 OpenAPI / 接口资料生成可独立打开的单文件交互式 HTML。

## 仓库入口

| 目录 / 文件 | 职责 |
|---|---|
| [skills/app-builder/](skills/app-builder/) | **唯一对外发布的运行态 Skill 本体**（[SKILL.md](skills/app-builder/SKILL.md)、3 份现役手册、`assets/` 与 `inline-html.py`） |
| [eval/](eval/) | **统一评测闭环**（[suite.json](eval/datasets/suite.json) 测试集、[generate.py](eval/runner/generate.py) 隔离跑测、[verify_reservoir.py](eval/verifiers/verify_reservoir.py) 浏览器核验、[eval/results/](eval/results/) 历轮生成成品与截图及 [eval/unit/](eval/unit/) 单测） |
| [docs/](docs/) | **精简版方案、状态与测试报告**（[简版方案](docs/README.md)、[状态机](docs/state.json)、[目录说明](docs/project-structure.md)、[技术架构汇报](docs/智造-Skill-V1.0-技术架构-汇报精简版.html)） |
| [scripts/release_skill.py](scripts/release_skill.py) | Skill 完整性校验与确定性发布打包脚本（输出到 git 忽略的 `dist/`） |
| `.codex/` · `.workspace/` | 本机评测运行配置（默认 `.codex/`，支持 `--model`/`--effort` 覆盖）；本地预览产物与受控定位文件留在 `.workspace/`（不入库） |
| [AGENTS.md](AGENTS.md) · [HANDOFF.md](HANDOFF.md) · [CHANGELOG.md](CHANGELOG.md) | 工程协作纪律、接续记录与变更历史 |

## 验收与稳定性报告

- [首阶段交付](docs/reports/delivery.md)（[成品证据](docs/reports/acceptance.json)）· [公共可视化与水库画像验证](docs/reports/visual-validation.md)（[取证索引](docs/reports/visual-evidence.json)）
- [水库画像接口与数据缺口梳理](docs/reservoir-profile-api-gap-analysis.md)
- 稳定性迭代报告：[七轮对齐参考图三栏验收](docs/reports/stability-round-07.md) · [六轮去冗余文案验收与接口缺口](docs/reports/stability-round-06.md) · [五轮真实 EPSG:4547 卫星影像](docs/reports/stability-round-05.md) · [四轮 MapLibre 6.21 升级](docs/reports/stability-round-04.md) · [三轮水库设计规范](docs/reports/stability-round-03.md) · [二轮分页与溢出治理](docs/reports/stability-round-02.md) · [首轮基线测试](docs/reports/stability-round-01.md)

## 常用命令

```bash
# 运行单元测试（含资源打包、模型路由与发布校验）
python3 -m unittest discover -s eval/unit -v

# 校验并打包可发布 Skill（输出至 dist/）
python3 scripts/release_skill.py --json
```

> 历史 REV03 设计基线与 M1 完整研发记录已收归只读 Git 标签（`ZZ-V1.0-R01-REV03`、`archive-rev03-m1-20261207-223422`、`archive/pre-api-lite-cleanup-20261208`），不在现役主干平铺展示。
