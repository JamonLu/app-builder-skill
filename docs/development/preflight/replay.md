# 协调侧复核入口

先查看本轮 evidence.json、task-state.json 与初始化报告。回执索引里的岗位、身份、候选提交和组合摘要可以定位受控库中的 jobs/<job>/ticket.json、parent.jsonl、out/receipt.json 和 collected.json。机读收件可在根目录用 Python 3.11 运行 `tools/development/role_session.py collect <ticket.json>`。保留失败与补跑各自的索引。

公开可复算命令如下。在独立临时输出目录生成报告，避免覆盖版本库已归档的结果。

```sh
git rev-parse 'ZZ-V1.0-R01-REV03^{}'
git show --stat preflight-20261207-evidence
git remote -v
git worktree list
python3 tools/development/gates.py docs/development/tasks.json
python3 tools/development/audit_git.py --objects
python3 tools/evaluation/preflight.py docs/development/preflight/eval-configuration.json docs/development/preflight/synthetic-events.json /tmp/zhizao-pf-module-check
python3 tools/evaluation/preflight.py docs/development/preflight/skill-configuration.json docs/development/preflight/synthetic-events.json /tmp/zhizao-pf-skill-check
python3 tools/evaluation/preflight.py docs/development/preflight/regression-configuration.json docs/development/preflight/regression-events.json /tmp/zhizao-pf-regression-check --previous-report reports/preflight/skill/report.json
```

仅协调侧可增加 `--markers <外部受控库>/marker-list.json` 核 Git 全对象。工具列举全部对象及可达树，检查受控内容标记、凭证特征和禁止路径；正式新增文件先执行同一工具的文件模式再暂存。冻结 ZIP 按既定摘要解包核每个成员。原始排查保留在授权主机，公开报告仅提供模拟代号、提交、计数、状态和摘要。
