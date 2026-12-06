"""读取隔离评估方的槽级观察，仅导出合成演练的统计与状态。"""
import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path


def summarize(config, observations):
    required = {"mode","skillVersion","commit","developmentModel","subjectModel","harness","environment",
                "datasetVersion","expectedVersion","judge","rulesVersion","plan"}
    if not required <= config.keys() or config["mode"] not in {"module","skill","regression"}:
        raise ValueError("缺少必需配置或执行模式无效")
    slots = {}
    repeated = set()
    for case in config["plan"]:
        name, count = case["id"], case["slots"]
        if name in slots or count < 1:
            raise ValueError("计划槽登记无效")
        slots[name] = [[] for _ in range(count)]
        if case["repeated"]:
            repeated.add(name)
    for event in observations:
        name, index = event["case"], event["slot"]
        if name not in slots or not 1 <= index <= len(slots[name]):
            raise ValueError("未登记的槽")
        attempts = slots[name][index-1]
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
        attempts.append({"status":status,"hard":bool(event.get("hard")),"interruption":bool(event.get("interruption") or event["status"]=="INFRA_ERROR")})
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
    if current_plan != old_plan:
        differences.append("plan")
    return {"previousCommit":previous["config"]["commit"],"comparable":not differences,
            "changedAxes":differences,"passedSlotDelta":None if differences else current["passed"]-previous["passed"]}


def report(result, directory):
    directory.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(result,ensure_ascii=False,indent=2)
    (directory/"report.json").write_text(raw+"\n")
    rows="".join("<tr><td>"+escape(r["case"])+"</td><td>"+escape(r["outcome"])+"</td><td>"+
                 escape(", ".join(r["slots"]))+"</td></tr>" for r in result["caseResults"])
    title="Preflight 合成评估报告"
    totals="".join("<li>"+escape(k)+" = "+escape(str(v))+"</li>" for k,v in result.items() if k not in {"caseResults","config","kind"})
    metadata=escape(json.dumps(result["config"],ensure_ascii=False,indent=2))
    (directory/"report.html").write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+title+
        '</title><h1>'+title+'</h1><p>本报告使用模拟观察与独立评估回执，仅用于验证研发协作机制。</p><ul>'+
        totals+'</ul><table><tr><th>合成代号</th><th>裁定</th><th>重复槽</th></tr>'+rows+'</table><pre>'+metadata+'</pre></html>\n')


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
