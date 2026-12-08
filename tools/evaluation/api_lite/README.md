# 智造 API 精简版稳定性测试

从仓库根执行。版本化用例、输入分类和断言见 [suite.json](../../../tests/datasets/development/api-lite/suite.json)。现有验收对照见[精简版首阶段](../../../docs/development/api-lite/acceptance.json)及[可视化和水库画像](../../../docs/development/api-lite/visual-evidence.json)。

1. 固定 Git 提交、模型配置与本轮用例。公开合成资源随工程管理。业务 API 文件、授权说明、独立断言和原始响应放入受控目录，按登记核对摘要。独立预期不放到生成输入包。
2. 每个入选用例开始一次独立生成。将该用例的完整获准资料和 `user.txt` 放入输入包。生成脚本按提交分发正式 Skill，通过 Codex 受限上下文执行，允许模型自主选择步骤。会话退出后保留最终 HTML 及摘要、耗时、路由、Token、原始执行轨迹和所有非零退出记录。
3. 在 Chromium 打开同摘要本地文件。按事前登记的行为验证 Mock、Real 或断网图表。Real 请求仅放行现有授权和确切操作，授权缺失的记录为未验证。报错时保留当时截图和运行证据。视口结果、执行环境和测试工具差异分别记录。
4. 汇总本轮，通过与失败分别保留。比较同用例、同口径与先前验收的断言。生成失败、产品缺陷、测试驱动错误及基础设施异常分别归因。保留首次结果和证据；测试驱动确需纠正时可对同一 HTML 补验证，无需重新生成。
5. 提交负责人确认下一轮拟修范围。每轮只按当轮授权执行，批准后才修改 Skill 或再次生成。

```text
python3 tools/evaluation/api_lite/generate.py CASE INPUT_DIR NEW_ATTEMPT_DIR --commit PINNED_COMMIT
python3 tools/evaluation/api_lite/verify_fixed.py ATTEMPT Mock --width 390
python3 tools/evaluation/api_lite/verify_fixed.py ATTEMPT Real --width 1440
python3 tools/evaluation/api_lite/verify_visual.py ATTEMPT
python3 tools/evaluation/api_lite/verify_reservoir.py ATTEMPT
```

固定 API 验证适用水文月统计和 USGS 历史地震用例。真实水库验证要求候选给出实际操作和请求，运行器与已授权的文档、工程身份、精确过滤及投影逐项核对。验证结果关联同一生成摘要。不同浏览器、真实响应时点和工具运行边界作为比较说明。

原始执行文件留在受控目录。版本库保存用例登记和适当脱敏的验收摘要，避免日志中的业务响应和未经批准的截图跟随工程分发。旧版样例按原来源登记，历史候选及评价规则按原适用版本保存。
