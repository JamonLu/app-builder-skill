"""读取隔离评估方的槽级观察，仅导出合成演练的统计与状态。"""
import argparse
from collections import Counter
from html import escape
import json
import re
from datetime import datetime
from pathlib import Path


def summarize(config, observations):
    required = {"mode","skillVersion","commit","developmentModel","subjectModel","harness","environment",
                "datasetVersion","expectedVersion","judge","rulesVersion","sourceRef","plan"}
    if not required <= config.keys() or config["mode"] not in {"module","skill","regression"}:
        raise ValueError("缺少必需配置或执行模式无效")
    slots = {}
    repeated = set()
    for case in config["plan"]:
        name, count = case["id"], case["slots"]
        if not re.fullmatch(r"PF-[A-Z0-9-]{1,32}",name) or name in slots or type(count) is not int or count < 1:
            raise ValueError("计划槽登记无效")
        slots[name] = [[] for _ in range(count)]
        if case["repeated"]:
            repeated.add(name)
    for event in observations:
        name, index = event["case"], event["slot"]
        if name not in slots or not 1 <= index <= len(slots[name]):
            raise ValueError("未登记的槽")
        attempts = slots[name][index-1]
        datetime.fromisoformat(event["time"])
        if not re.fullmatch(r"(?:evt-[a-z0-9-]{1,40}|[0-9a-f]{64})",event["evidenceRef"]):
            raise ValueError("公开导出仅接受事件代号或摘要")
        status = event["status"]
        if status not in {"PASS","FAIL","INFRA_ERROR","NOT_RUN","REVIEW_PENDING"}:
            raise ValueError("未识别的观察")
        if attempts and attempts[-1]["status"]!="INFRA_ERROR":
            raise ValueError("仅纯基础设施中断可原槽补跑")
        if event.get("hard") or event.get("businessFailure"):
            status = "FAIL"
        if status=="NOT_RUN":
            if attempts:
                raise ValueError("已执行槽不能改为未执行")
        attempts.append({"status":status,"hard":bool(event.get("hard")),"interruption":bool(event.get("interruption") or event["status"]=="INFRA_ERROR"),
                         "time":event["time"],"evidenceRef":event["evidenceRef"]})
    counts = Counter()
    hard = attempts_total = stable = completed = 0
    rows = []
    for name, group in slots.items():
        states = []
        for history in group:
            status = history[-1]["status"] if history else "NOT_RUN"
            counts[status]+=1
            hard+=int(any(e["hard"] for e in history))
            attempts_total+=sum(e["status"]!="NOT_RUN" for e in history)
            states.append(status)
        if "FAIL" in states:
            outcome="FAIL"
        elif any(s in {"NOT_RUN","INFRA_ERROR"} for s in states):
            outcome="INCOMPLETE"
        elif "REVIEW_PENDING" in states:
            outcome="REVIEW_PENDING"
        else:
            outcome="PASS"
            completed+=1
            stable+=name in repeated
        rows.append({"case":name,"outcome":outcome,"slots":states,"attempts":group})
    planned=sum(counts.values())
    effective=counts["PASS"]+counts["FAIL"]
    def fraction(n,d):
        return f"{n}/{d}" if d else "N/A"
    meta={k:config[k] for k in sorted(required-{"plan"})}
    return {"kind":"合成协作演练","config":meta,"caseResults":rows,"plannedCases":len(rows),"plannedSlots":planned,
            "effective":effective,"passed":counts["PASS"],"failed":counts["FAIL"],"hardFailures":hard,
            "missing":counts["NOT_RUN"]+counts["INFRA_ERROR"],"awaitingJudgment":counts["REVIEW_PENDING"],"attemptCount":attempts_total,
            "slotPassRate":fraction(counts["PASS"],effective),"hardRate":fraction(hard,effective),
            "coverage":fraction(effective,planned),"stableRate":fraction(stable,len(repeated)),
            "casePassRate":fraction(completed,len(rows))}


def compare(current, previous):
    axes = ("developmentModel","subjectModel","harness","environment","datasetVersion","expectedVersion","judge","rulesVersion")
    differences = [key for key in axes if current["config"][key] != previous["config"][key]]
    current_plan = [(r["case"],len(r["slots"])) for r in current["caseResults"]]
    old_plan = [(r["case"],len(r["slots"])) for r in previous["caseResults"]]
    if current["config"]["sourceRef"].split("@")[0] != previous["config"]["sourceRef"].split("@")[0]:
        differences.append("sourceEntry")
    if current_plan != old_plan:
        differences.append("plan")
    return {"previousCommit":previous["config"]["commit"],"comparable":not differences,
            "changedAxes":differences,"passedSlotDelta":None if differences else current["passed"]-previous["passed"]}


def report(result, directory):
    directory.mkdir(parents=True,exist_ok=True)
    (directory/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    labels = {"plannedCases":"计划用例","plannedSlots":"计划槽","effective":"有效判定","passed":"通过槽",
              "failed":"失败槽","hardFailures":"硬失败槽","missing":"缺测槽","awaitingJudgment":"待裁槽",
              "attemptCount":"实际尝试","slotPassRate":"有效通过率","hardRate":"硬失败率","coverage":"判定覆盖率",
              "stableRate":"稳定通过率","casePassRate":"计划用例通过率"}
    metrics = "".join(f"<tr><th>{label}</th><td>{escape(str(result[key]))}</td></tr>" for key,label in labels.items())
    cases = []
    attempts = []
    for row in result["caseResults"]:
        case = escape(row["case"])
        cases.append(f"<tr><th>{case}</th><td>{escape(row['outcome'])}</td><td>{escape(', '.join(row['slots']))}</td></tr>")
        for index,history in enumerate(row["attempts"],1):
            for number,observation in enumerate(history,1):
                flags = ("硬错 " if observation["hard"] else "") + ("中断" if observation["interruption"] else "")
                attempts.append(f"<tr><td>{case}/{index}</td><td>{number}</td><td>{escape(observation['status'])}</td>"
                                f"<td>{flags}</td><td>{escape(observation['time'])}</td></tr>")
    metadata=escape(json.dumps(result["config"],ensure_ascii=False,indent=2))
    comparison=("<h2>版本对照</h2><pre>"+escape(json.dumps(result["comparison"],ensure_ascii=False,indent=2))+"</pre>"
                if "comparison" in result else "")
    title="Preflight 合成评估报告"
    page = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{title}</title>", "<style>body{max-width:64rem;margin:2rem auto;padding:0 1rem;color:#22323d;font:16px/1.55 system-ui,sans-serif}table{border-collapse:collapse;width:100%;margin-bottom:1.4rem}td,th{text-align:left;border-bottom:1px solid #c6d2d6;padding:.4rem}thead{background:#edf3f4}pre{overflow:auto;background:#f5f7f8;padding:1rem}h2{margin-top:1.6rem}summary{cursor:pointer}</style></head><body>",
            f"<h1>{title}</h1><p>{escape(result['scope'])}。统计覆盖预登记的合成槽，仅用于验证协作与判定流程。</p>",
            "<h2>统计与分母</h2><table>"+metrics+"</table>",
            "<h2>逐例裁定</h2><table><thead><tr><th>合成代号</th><th>裁定</th><th>重复槽</th></tr></thead><tbody>",
            "".join(cases),"</tbody></table>",
            "<details><summary>逐槽尝试与中断记录</summary><table><tr><th>用例/槽</th><th>记录序号</th><th>观察</th><th>并列事实</th><th>时间</th></tr>",
            "".join(attempts),"</table></details>",comparison,"<h2>版本与环境</h2><pre>"+metadata+"</pre></body></html>"]
    (directory/"report.html").write_text("\n".join(page)+"\n")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("config",type=Path);ap.add_argument("observations",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("--previous-report",type=Path)
    args=ap.parse_args()
    config=json.loads(args.config.read_text())
    result=summarize(config,json.loads(args.observations.read_text()))
    result["scope"]={"module":"指定模块的同版指令","skill":"完整合成入口","regression":"可比配置的版本回归"}[config["mode"]]
    if config["mode"]=="regression":
        if not args.previous_report:
            ap.error("回归模式需要先前报告")
        result["comparison"]=compare(result,json.loads(args.previous_report.read_text()))
    report(result,args.output)
