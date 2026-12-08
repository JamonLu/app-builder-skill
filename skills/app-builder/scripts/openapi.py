"""Inspect a local OpenAPI document without making any API requests."""

import argparse
import json
from pathlib import Path

METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})


def load_document(path):
    with path.open(encoding="utf-8") as source:
        if path.suffix.casefold() == ".json":
            document = json.load(source)
        else:
            try:
                import yaml
            except ImportError as error:
                raise ValueError("读取 YAML 需要 PyYAML，也可提供等价的 OpenAPI JSON") from error
            document = yaml.safe_load(source)
    if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
        raise ValueError("OpenAPI 缺少 paths")
    return document


def dereference(document, pointer):
    if not pointer.startswith("#/"):
        raise ValueError(f"本工具仅解析文档内引用：{pointer}")
    target = document
    for part in pointer[2:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        target = target[int(key)] if isinstance(target, list) else target[key]
    return target


def expand(document, value, trail=()):
    if isinstance(value, list):
        return [expand(document, item, trail) for item in value]
    if not isinstance(value, dict):
        return value
    if "$ref" in value:
        pointer = value["$ref"]
        if pointer in trail or not pointer.startswith("#/"):
            return value
        base = expand(document, dereference(document, pointer), (*trail, pointer))
        if len(value) == 1:
            return base
        return {**base, **{key: expand(document, item, trail)
                           for key, item in value.items() if key != "$ref"}}
    return {key: expand(document, item, trail) for key, item in value.items()}


def operations(document):
    for path, item in document["paths"].items():
        if "$ref" in item and item["$ref"].startswith("#/"):
            item = dereference(document, item["$ref"])
        for method, record in item.items():
            if method in METHODS and isinstance(record, dict):
                yield path, method, item, record


def entry(path, method, record):
    metadata = record.get("x-hydro", {})
    return {
        "operationId": record.get("operationId"),
        "method": method.upper(),
        "path": path,
        "summary": record.get("summary", ""),
        "tags": record.get("tags", []),
        "classification": metadata.get("accessReview"),
        "deprecated": record.get("deprecated", False),
        "recordsPath": metadata.get("recordsPath"),
    }


def search(document, terms, verified, limit):
    matches = []
    for path, method, _, record in operations(document):
        item = entry(path, method, record)
        if verified and (item["classification"] != "只读已核实" or item["deprecated"]):
            continue
        index = " ".join((path, item["operationId"] or "", item["summary"], " ".join(item["tags"]))).casefold()
        if all(term.casefold() in index for term in terms):
            matches.append(item)
    return {"total": len(matches), "operations": matches[:limit]}


def show(document, identifier, section):
    for path, method, item, record in operations(document):
        if identifier not in {record.get("operationId"), f"{method.upper()} {path}"}:
            continue
        result = entry(path, method, record)
        result["servers"] = record.get("servers", item.get("servers", document.get("servers", [])))
        result["security"] = record.get("security", document.get("security"))
        if section in {"request", "all"}:
            # Operation parameters take precedence over the corresponding path parameter.
            params = {}
            for value in [*item.get("parameters", []), *record.get("parameters", [])]:
                value = expand(document, value)
                key = value["$ref"] if "$ref" in value else (value["name"], value["in"])
                params[key] = value
            result["parameters"] = list(params.values())
            result["requestBody"] = expand(document, record.get("requestBody"))
        if section in {"response", "all"}:
            result["responses"] = expand(document, record.get("responses", {}))
        result["metadata"] = record.get("x-hydro", {})
        return result
    raise ValueError(f"未找到操作：{identifier}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search")
    find.add_argument("terms", nargs="*")
    find.add_argument("--verified", action="store_true")
    find.add_argument("--limit", type=int, choices=range(1, 101), metavar="1..100", default=18)
    inspect = sub.add_parser("show")
    inspect.add_argument("operation")
    inspect.add_argument("--section", choices=("request", "response", "all"), default="all")
    args = parser.parse_args()
    try:
        document = load_document(args.document)
        result = (search(document, args.terms, args.verified, args.limit) if args.command == "search"
                  else show(document, args.operation, args.section))
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
