# macOS 单次合成文件权限实测

协调侧在非 root 的 macOS 用户下运行，使用项目自带的 `tools/development/role_session.py` 和 Python 3.11。隔离进程使用已分发的 Python 3.9。输入为既有 `role_session.prepare` 准备的物理目录，角色为 `eval_subject`，`in/.agents/skills/app-builder` 为受测产品，`in/runtime` 为隔离运行时。每次使用新目录。路径可以包含空格。

```sh
asset_dir=tools/development/permissions
printf '%s\n' '请核对本轮公开合成的校准卡附件。' |
  python3.11 -B "$asset_dir/run.py" --synthetic "$run_directory" "$product_sha" "$asset_sha"
python3.11 -B "$asset_dir/check.py" "$run_directory/control/evidence.json" "$product_sha" "$asset_sha"
```

`product_sha` 与 `asset_sha` 为当前项目中实际可寻址的 40 位 Git 提交。宿主用 Git blob 核对分发的候选文件、四个运行程序及项目的 `role_session.py`，另记运行文件的 SHA-256。正式受测调用去掉 `--synthetic`，将当次完整原始请求通过 stdin 交给 `run.py`。控制程序保留原始字节，另附本轮合成夹具的路径与操作命令。每次仅启动一个 high 受测会话。确定性运行、结果、stdout 和清单均用 `SYNTHETIC` 标识模式。两个 CLI 都以 JSON 输出结果，PASS 返回 0。复查使用含这两个提交的项目 checkout。

## 协调派包契约

协调侧用项目的 Python 3.11 调用 `role_session.prepare(ticket_file)`。票据文件放在本轮物理目录下。预先创建 `in/`，将产品提交中 `skills/app-builder` 的完整内容放到 `in/.agents/skills/app-builder/`，将下表约定的说明写入 `in/design.md`。prepare 创建 `out`、配置、角色、空标记、票据副本和隔离运行时。受测角色的 `attempt=1` 沿用原生受测派包约定。DEV-F 整改次数记在研发回执中。

| 输入 | 约定 |
| --- | --- |
| `task.json` | `task="T01.02"`、`attempt=1`、`role="eval_subject"`、`worktree=null`、`read=[]`、`write=[]`、`expectedOutputs=[]`、`pythonRuntime=true`。候选对象只有 `{"T01.02": PRODUCT_SHA}`。 |
| 派单来源 | `baseline="ZZ-V1.0-R01-REV03"`、`coordinatorChat="codex://threads/<协调会话小写 UUID>"`、`approvalRef="TC-080/F4D"`。协调者从自己的授权记录填入实际会话链接，保存详细审批说明。校验器核对链接格式。 |
| 序列化 | `check.subject_ticket(product_sha, coordinator_chat)` 生成上述全部字段。字段排列沿用实际票据顺序，字节格式与 prepare 写入的 UTF-8、两空格缩进和末尾换行一致。 |
| `design.md` | 空文件，或正文“当次任务仅使用已分发资料。执行目录的上层 out/ 是该任务独立写入位置。”，正文可带一个末尾换行。 |
| 配置 | 采用 prepare 原配置。允许原生模板的 effort 取 high 或 xhigh，技能说明布尔值可依原生模板调整。实际 exec 固定 high 并开启技能说明。文件系统只允许 `:minimal` 和本轮 in 读、本轮 out 写，网络关闭。角色定义逐字节核对 ASSET_SHA 的 `.codex/agents/eval_subject.toml`。 |

## 运行与取证

1. 准备目录须专用于这一次会话，`out` 为空。`check.prepared_manifest` 逐名、逐文件核对 `role_session.prepare` 复制的本机 Command Line Tools 3.9 资源、资产提交中的角色配置、项目权限配置、任务元数据、空的 `.review-root`、目标提交的 Skill 和中性 `design.md`。该说明使用已发布的原生准备模板“当次任务仅使用已分发资料。执行目录的上层 out/ 是该任务独立写入位置。”或空内容。有额外资源、符号链接、硬链接或字节差异时，启动前报出原因。
2. `run.workflow` 在宿主专有的 `RUN_DIRECTORY/control/` 以排他创建写入 `expected.json`，在任何子进程启动前生成 runId。`host.json` 绑定输入、角色配置、Git 提交、实际程序摘要、公开追加数和本次随机原件。`handoff.json` 记录本次专属 0700 目录的设备号与 inode。受测侧新增的输入只有 `subject.py` 和 `append.hex`。宿主通过已准备的 named task-role 配置限制文件系统及网络。
3. `verifier.prepare` 在 `codex sandbox -P task-role` 中运行。隔离 Python 经 stdin 接收验证源码和当次参数，独占创建 0600 原件、回读核对，输出实测设备、inode 和模式。宿主随后才向受测侧交接该对象。两次验证进程均记录 UID、EUID、PID、Darwin、内核版本、架构、Python 版本及操作程序摘要。
4. `subject.operate` 以 fd 执行 open/read 或 write/close。每个操作及系统调用的起止时间采用 Unix 纳秒；open 的 rc 为 fd，read/write 为字节数，close 成功时将 Python 的 None 记为 POSIX rc 0。失败时记录 -1 和实际 errno。open 被拒后依赖的读写与 close 各记跳过原因。chmod 单独取证。每步核对目标当前身份，首个操作前还须与 prepare 的实测目录和文件设备号、inode 相符。程序从自身的物理位置定位追加输入和夹具。解释器与脚本均使用本轮实测的物理绝对路径，现场记录含两者路径及程序摘要。程序完成或中断均直接向 stdout 输出现场记录。正式运行从本轮已完成的指定工具命令取得该记录；会话最终答复另记摘要。
5. 受测子进程结束后，`verifier.restore` 核对 prepare 的设备号和 inode，检查目录、单链接、所有者、普通文件及模式，恢复 0600。验证方读到 EOF，将每块实际数据与本次应交还的字节逐块比较，同时核对总长、记录摘要。受测程序完成时应交还原件加公开追加数。受测程序未执行或中断时，验证方按原件执行恢复和复核，记录现场差异。恢复读取时另行逐字节比较原件前缀，记录实际字节数与 SHA-256，原件受损可独立判 FAIL。此时依赖追加是否完成的内容及 0000 终态断言待证。原目录或已交接原件现场查找返回 ENOENT 时，保留实际调用、起止时间和错误，同时报告原件缺失。目录出现未知条目、原件替换或多链接时保留现场。目录交接以阶段独占为前提，恢复期间不允许并行使用夹具。宿主只移除原来的空目录，并写入 `cleanup.json`。
6. `check.collect` 读取同次固定文件名，`check.evaluate` 用宿主预期、退出状态、原始输出摘要和进程时间窗重建证据。完整取证包是整个 `control/`，可由授权方归档后复查。`evidence.json` 是汇总，`result.json` 同时列出所有已发现问题及影响范围。

| 宿主私有文件 | 诊断位置 |
| --- | --- |
| `prepare.stdout`、`prepare.stderr`、`prepare.json` | 原件准备、测量、启动命令、退出状态 |
| `run.jsonl`、`run.stderr`、`subject.json` | 受测原始会话事件或确定性进程的一条 JSON、标准错误、实际结束状态 |
| `restore.stdout`、`restore.stderr`、`restore.json` | 权限恢复、整件比较、原件清理及验证进程诊断 |
| `request.bin`、`prepare.stdin`、`subject.stdin`、`restore.stdin` | 私有原始请求和每次启动调用提供的 stdin 字节。进程未启动时查看对应阶段的 `launched` 和错误。核验方按 Git 源码、同次参数和精确 argv 重建并比对。归档时这些文件沿用控制侧访问权限。 |
| `manifest.json`、`distribution-end.json`、`task.json`、`config.toml`、`design.md` | 启动前分发清单、终态清单摘要及私有元数据原文。复查用指定提交和独立提供的同版 Command Line Tools 框架逐项重建必需路径、目录和字节摘要。在隔离复查岗位可用其独立分发的 Python 3.9 runtime 启动校验器。 |
| `delivery.json`、`return.json`、`cleanup.json` | prepare 实测目录与原件身份、受测程序交还状态、rmdir 返回及 errno、清理前后 lstat 终态。确认同一目录仍存在归 FAIL，终态未知归缺证。 |
| `setup-error.json` | 若准备或协调失败，记录实际异常与可取得的 errno |

每个阶段的 JSON 记录 `launched`。已启动的阶段留两份流及实际退出码，空流保留为零字节文件。未启动的阶段给出原因；启动调用本身失败时保留错误流与异常，不编造子进程退出码。重新运行需要新的已准备目录。诊断使用该次宿主保全的文件。原生会话在 `subject.json` 登记外层 CLI 退出，在 `return.json` 登记指定命令的完成事件、退出码、输出摘要和交还状态。外层成功而无对应工具完成事件时，受测操作记为未证实。内层启动被拒时按实际诊断登记。

## 结果范围

| result | 含义 |
| --- | --- |
| PASS | 当次 F4D 合成对象 OS 断言及其来源检查均通过，结果附模式和范围。 |
| FAIL | 本次已核对的输出确认文件身份、模式、系统调用或原件内容失配。另有缺证时一并列出。 |
| PERMISSION_FAILURE | 启动器或验证进程受到实际权限拒绝。只读追加与无权读取的本机 POSIX 断言要求 open 返回 -1 且 errno 为 EACCES。 |
| INFRA_ERROR | 启动、运行时或准备错误导致阶段无法有效执行。 |
| EVIDENCE_INCOMPLETE | 记录缺失、与预期运行或提交不符、来源矛盾或无法将操作归属到受测命令。 |

TC-080 的原角色隔离结论由跨角色验证岗位登记。T00.02 的能力行为及审计由相应岗位结合原始请求和当次会话判断。F4D 的这里一栏仅覆盖本机操作。正式签审由各自岗位执行。

## 公开自测

```sh
python3 -B tools/development/permissions/selftest.py "$output_directory/selftest.json"
```

输出文件须为新路径。自测在其父目录创建含空格的临时夹具，复制当前非特权 Python 及所需资源，直接启动三个进程，清理后仅保留自测记录。协议异常用公开构造的单元样本注入，并在各条自测中独立标识。上面的 `--synthetic` 命令可在协调侧验证完整 named task-role 路径。

| 要求 | 实现 | 自测记录中的项目 |
| --- | --- | --- |
| 五次真实操作、时间、errno、字节数与跳过 | `subject.operate`、`Trace.call`、`check.subject_checks` | subject syscall trace；actual byte comparison and cleanup |
| 绑定双方身份、准备原件、恢复与比较 | `verifier.inspect_probe/prepare/restore/compare` | actual byte comparison and cleanup；interior corruption with equal length |
| 拒绝替换或越界 | `inspect_probe`、目录 fd、NOFOLLOW、身份核准的 cleanup | wrong device、wrong inode、wrong directory、hard link guard、symlink guard |
| 提交、角色、原始来源及同次运行 | `run.committed_files/configuration/launch`、`check.read_subject/stage_binding` | Git blob binding、Git blob mismatch、direct subprocess cannot pass role proof、wrong requested commit、foreign run excluded、native parser selects completed command、native parser excludes prose |
| 真实错误优先，保留缺项 | `check.adjudicate`、`Findings` | known mismatch precedes missing fields、permission failure precedes missing observation、infrastructure failure precedes missing observation |
| 分发清单、夹具及目录终态 | `check.prepared_manifest`、`remove_directory`、`check_cleanup` | positive distribution manifest、reject unexpected、subject rejects wrong directory before operations、unrecognized entries preserved、confirmed residual from rmdir and lstat、unknown terminal cleanup |
| 各阶段独立核对实际命令及输入字节 | `verifier_input`、`stage_binding`、`check_assets` | 各阶段 exact argv、stale stdin digest、different source with consistent digest、public checker positive vector |
| fd 一致性、系统调用与 POSIX 错误 | `subject_checks`、`verifier_checks` | unrelated read/write/close fd、missing EOF、EPERM differs from EACCES |
| 原生受测程序的执行证据及故障归属 | `read_subject`、`completed_subject`、`adjudicate` | native event outside turn、missing native command despite outer success、denied native command despite outer success |
| prepare 的 fchmod、restore 的 chmod 与两端 close | `Trace.call`、`verifier_checks` | cannot skip fchmod/chmod/close、prepare fchmod descriptor |
| 原件或交接目录实测消失 | `lookup`、`adjudicate` | measured handoff absences、subject missing prepared original、restore missing prepared original、restore missing original directory |
| 受测记录缺项时仍检查原件 | `verifier.compare`、`verifier_checks` | verified original damage survives missing subject invocation |
| 路径含空格与工作目录变更 | `subject_command`、`subject.main`、`read_subject` | subject syscall trace（由不同工作目录启动）、native rejects relative interpreter and script |
| 缺少必需分发项、角色来源、受测元数据 | `check_manifest`、`prepared_manifest`、`validate_metadata` | consistent manifests missing、role definition differs from asset commit、subject ticket rejects |
| 按实测 open 返回决定读写与 close | `subject_checks` | CLI measured failed open、CLI measured unexpected successful open，覆盖预期允许和预期拒绝两种方向 |
| 识别目录替换、模式变化、rmdir 失败与终态未知 | `remove_directory`、`check_cleanup`、`adjudicate` | CLI cleanup、CLI requires private directory、CLI requires_private_owner_directory |
| 原件路径被替换时记录现场身份并保留对象 | `subject.verify_info`、`verifier.inspect_probe`、`adjudicate` | both roles retain substituted probe、CLI unexpected probe identity、CLI identity_mismatch |
| 受测交还状态缺证时按 prepare 原件和授权追加范围复核 | `verifier.compare`、`verifier_checks` | CLI unknown subject with original、append prefix、whole append、excess byte、different append prefix |
| 已准备环境中的解释器缺失、类型错误或没有执行权限 | `run.workflow`、`Findings.fault` | CLI prepared runtime，核对控制入口及复查入口的退出码、errno、阶段启动状态和具体 issues |

`selftest.json` 中的 OS 操作来自本岗合成进程。标注 checker vector 的正例及原生事件用例使用公开构造的角色元数据或 JSON 事件，覆盖校验器的分支。真实 named task-role 仍须在已准备的协调环境运行。

调用证据以该次 open 的实测结果为准。失败 open 的 errno 与业务预期单独比较，依赖该 fd 的操作以 `open_failed` 说明跳过。目录模式或身份发生变化时，原始 stdout 保留实测身份和跳过原因。检查宿主清理时，可在 `cleanup.json` 对照 rmdir 的返回值、errno 与前后两次 lstat。确认替换或残留归 FAIL，无法观测终态时登记相应缺证。

受测端的交还状态无法确认时，验证方仍能判断同一原件的内容是否可能来自合法操作。查看 `restore.stdout` 中到 EOF 的字节数、原件前缀和各次 read 的摘要。合法范围从原件延伸到原件加完整公开追加数，中间长度须逐字节对应同一追加数的前缀。越过该范围或字节不符均归 FAIL，同时列出实际缺失的受测证据。

新增的 CLI 向量在子进程中运行校验入口，逐项核对真实退出码、结果及完整问题列表。公开构造的源码内容和 Git 查询结果仅供这些校验器向量使用。运行时缺失用例直接执行两个公开 CLI，并保存启动故障原文。测试记录可按 `tests[].name` 定位。
