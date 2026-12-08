# Skill 开发、边界与发布规范

## 1. 运行态本体与研发过程分离

- **运行态产物（可分发）**：仅 [skills/app-builder/](../skills/app-builder/) 属于对外交付的 Skill 本体，严格遵守 `SKILL.md` + `references/` + `assets/` + `scripts/` 四分法与渐进披露原则，不含测试集、评测驱动、评审记录或本地工作区文件。
- **研发与评测资产（不随 Skill 分发）**：`eval/`、`docs/`、`.codex/`、`.workspace/`、`dist/` 与 `scripts/release_skill.py` 保留在研发工程中。

## 2. 资源与索引完整性要求

1. `SKILL.md` 必须包含合法 YAML frontmatter（`name`、`description`、`metadata.version`）。
2. `references/` 下的所有 Markdown 参考文档必须登记在 [resource-index.json](../skills/app-builder/resource-index.json) 中，且 SHA-256 必须与磁盘文件一致；已淘汰协议文档及时清理，避免干扰模型检索。
3. `assets/vendor/` 中的第三方前端库必须与 [versions.json](../skills/app-builder/assets/vendor/versions.json) 的版本、许可和 SHA-256 严格一致。
4. 禁止在运行态 Skill 目录内出现符号链接、`.DS_Store`、`__pycache__`、`*.pyc` 或任何测试凭据/账号口令。

## 3. 发布打包命令

在仓库根目录执行 [scripts/release_skill.py](../scripts/release_skill.py)：

```bash
# 仅做发布前完整性与安全边界校验
python3 scripts/release_skill.py --check-only --json

# 校验并构建干净目录、确定性 ZIP 与文件清单到 dist/
python3 scripts/release_skill.py --json
```

每次打包在 `dist/` 下产出：
- `dist/app-builder/`：纯净可挂载 Skill 目录；
- `dist/app-builder-<version>.zip`：固定时间戳与文件权限的确定性压缩包；
- `dist/app-builder-<version>.manifest.json`：含 `gitCommit`、ZIP 摘要与逐文件 SHA-256 的签发清单。
