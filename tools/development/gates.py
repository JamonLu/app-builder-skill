"""协调者的只读检查。状态更新与原始回执分开保管。"""
import argparse
from graphlib import TopologicalSorter
import json
from pathlib import Path
import re
import subprocess

STATES = {"PENDING","READY","IN_PROGRESS","REVIEWING","VALIDATING","MERGING","DONE","REWORK","BLOCKED"}
TRANSITIONS = {
    "PENDING":{"READY","BLOCKED"}, "READY":{"IN_PROGRESS","BLOCKED"},
    "IN_PROGRESS":{"REVIEWING","REWORK","BLOCKED"}, "REVIEWING":{"VALIDATING","REWORK","BLOCKED"},
    "VALIDATING":{"MERGING","REWORK","BLOCKED"}, "MERGING":{"DONE","REWORK","BLOCKED"},
    "REWORK":{"READY","BLOCKED"}, "BLOCKED":{"PENDING","REWORK"}, "DONE":set()
}


class GateError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def check_graph(cards):
    graph = {card["id"]:set(card["predecessors"]) for card in cards}
    require(len(graph)==len(cards),"任务重复")
    require(all(deps <= graph.keys() for deps in graph.values()),"未知前置")
    list(TopologicalSorter(graph).static_order())
    return graph


def check_ready(card, states, *, authorized):
    require(authorized,"当前任务或里程碑缺少启动授权")
    for dependency in card["predecessors"]:
        row=states[dependency]
        require(row["status"]=="DONE" and row.get("mergeCommit") and row.get("regression")=="PASS",
                "前置尚未验收、合入并通过回归")


def check_next(previous, following):
    require(following in TRANSITIONS.get(previous,set()),"无效状态转换")


def check_candidate(candidate, developer, required, receipts):
    require(bool(re.fullmatch(r"[0-9a-f]{40,64}",candidate)),"无效候选提交")
    require({"review","test","acceptance"} <= set(required),"缺必要独立环节")
    role_names={"review":"independent_review","test":"independent_test","eval":"independent_eval","acceptance":"independent_acceptance"}
    people = set()
    for role in required:
        item = receipts.get(role,{})
        require(item.get("commit")==candidate and item.get("result")=="PASS","候选或独立结论不匹配："+role)
        require(item.get("actor") and item["actor"]!=developer and item["actor"] not in people,"角色冲突："+role)
        require(re.fullmatch(r"[a-f0-9]{64}",item.get("digest","")),"缺少原始回执摘要："+role)
        require(item.get("role")==role_names[role],"岗位与回执用途不符："+role)
        people.add(item["actor"])


def check_done(repo, candidate, merged, regression, *, integration_ref="refs/heads/develop"):
    require(integration_ref.startswith("refs/heads/"),"集成依据须为指定分支")
    require(subprocess.run(["git","-C",str(repo),"merge-base","--is-ancestor",merged,integration_ref],capture_output=True).returncode==0,
            "验收的合入提交未进入指定集成分支")
    require(subprocess.run(["git","-C",str(repo),"merge-base","--is-ancestor",candidate,merged],capture_output=True).returncode==0,
            "候选不在合并提交历史")
    require(regression.get("commit")==merged and regression.get("result")=="PASS" and
            re.fullmatch(r"[a-f0-9]{64}",regression.get("digest","")),"本次合并缺少通过的回归")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("registry",type=Path)
    args=parser.parse_args()
    graph=check_graph(json.loads(args.registry.read_text())["tasks"])
    print(json.dumps({"tasks":len(graph),"edges":sum(map(len,graph.values()))}))
