#!/usr/bin/env python3
"""Inspect one local source and write its structural profile in the current run."""
import argparse
import csv
import json
import os
import posixpath
import re
import sys
import tempfile
import zipfile
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET


class Number(str):
    """An exact JSON numeric token. Preserve precision when writing the profile."""


def encode(value):
    if isinstance(value, Number):
        yield str(value)
    elif isinstance(value, (list, dict)):
        mapping = isinstance(value, dict)
        yield "{" if mapping else "["
        for index, item in enumerate(value):
            if index:
                yield ","
            if mapping:
                yield json.dumps(item, ensure_ascii=False) + ":"
            yield from encode(value[item] if mapping else item)
        yield "}" if mapping else "]"
    else:
        yield json.dumps(value, ensure_ascii=False, allow_nan=False)


def field(value, kind, location):
    return {"value": value, "kind": kind, "location": location}


def issue(location, observed, prompt):
    return {"location": location, "observedFields": observed, "prompt": prompt}


def table(columns, rows, problems):
    result = {"columns": columns, "rows": rows, "status": "profiled"}
    if problems:
        result.update(status="needs_clarification", ambiguities=problems)
    return result


def header_problem(columns, location):
    if any(type(name) is not str or not name.strip() for name in columns):
        return [issue(location, columns, "请为每列提供明确的文本列名，并标明列序。")]
    if len(set(columns)) != len(columns):
        return [issue(location, columns, "请说明同名列的归属，或为每列提供唯一的列名。")]
    return []


def inspect_delimited(path, delimiter):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        columns = next(reader, None)
        if not columns:
            raise ValueError("缺少表头记录")
        problems = header_problem(columns, 1)
        rows = []
        if delimiter == "\t" and len(columns) == 1 and re.search(r"[\s|，,]", columns[0].strip()):
            problems.append(issue(1, columns, "请确认列界，用制表符分隔每列，或说明这是单列文本。"))
        for record, values in enumerate(reader, 2):
            if not values and len(columns) == 1:
                values = [""]
            if len(values) != len(columns):
                problems.append(issue(record, values, "请按表头列序标明各字段归属，并保留空字段的分隔符。"))
                continue
            rows.append([field(value, "text" if value else "empty-field", [record, col])
                         for col, value in enumerate(values, 1)])
    return table(columns, rows, problems)


def pointer(parent, key):
    return parent + "/" + str(key).replace("~", "~0").replace("/", "~1")


def json_field(value, location):
    if isinstance(value, Number):
        kind = "number"
    elif value is None:
        kind = "null"
    elif isinstance(value, bool):
        kind = "boolean"
    else:
        kind = "text"
    return field(value, kind, location)


def collect(value, location, result):
    if isinstance(value, list):
        result["arrays"].append({"location": location, "length": len(value)})
        children = enumerate(value)
    elif isinstance(value, dict):
        result["objects"].append({"location": location, "keys": list(value)})
        children = value.items()
    else:
        result["leaves"].append(json_field(value, location))
        return
    for key, child in children:
        collect(child, pointer(location, key), result)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("JSON 对象含重复键，无法唯一定位其值")
        obj[key] = value
    return obj


def invalid_number(token):
    raise ValueError(f"无效 JSON 数值 {token}")


def inspect_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        source = json.load(stream, object_pairs_hook=unique_object, parse_int=Number,
                           parse_float=Number, parse_constant=invalid_number)
    result = {"status": "profiled", "arrays": [], "objects": [], "leaves": []}
    collect(source, "", result)
    # A rectangular collection of scalar records has an ordered table view as well.
    records = source if isinstance(source, list) else [source]
    if records and all(isinstance(record, dict) for record in records):
        columns = list(records[0])
        if all(record.keys() == records[0].keys() and
               all(not isinstance(v, (list, dict)) for v in record.values()) for record in records):
            rows = []
            for index, record in enumerate(records):
                base = pointer("", index) if isinstance(source, list) else ""
                rows.append([json_field(record[name], pointer(base, name)) for name in columns])
            result.update(table(columns, rows, []))
    elif records and all(isinstance(row, list) for row in records):
        columns = records[0]
        if columns and all(type(name) is str for name in columns) and all(
                not isinstance(v, (list, dict)) for row in records[1:] for v in row):
            problems = header_problem(columns, "/0")
            rows = []
            for index, row in enumerate(records[1:], 1):
                base = pointer("", index)
                if len(row) != len(columns):
                    problems.append(issue(base, row, "请说明各元素对应的列，并补全数组。"))
                else:
                    rows.append([json_field(v, pointer(base, i)) for i, v in enumerate(row)])
            result.update(table(columns, rows, problems))
    return result


MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
STRICT_MAIN = "http://purl.oclc.org/ooxml/spreadsheetml/main"
STRICT_REL = "http://purl.oclc.org/ooxml/officeDocument/relationships"
ADDRESS = re.compile(r"([A-Z]{1,3})([1-9][0-9]*)")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def read_xml(archive, part):
    try:
        with archive.open(part) as stream:
            return ET.parse(stream).getroot()
    except KeyError as exc:
        raise ValueError(f"工作簿缺少部件 {part}") from exc


def relationships(archive, part):
    folder, filename = posixpath.split(part)
    rels = read_xml(archive, posixpath.join(folder, "_rels", filename + ".rels"))
    found = {}
    for node in rels.findall(f"{{{PACKAGE}}}Relationship"):
        key = node.attrib["Id"]
        if key in found:
            raise ValueError("工作簿含重复关系 ID")
        target = node.attrib["Target"]
        target = posixpath.normpath(posixpath.join(folder, target)).lstrip("/")
        found[key] = (node.attrib["Type"].rsplit("/", 1)[-1], target,
                      node.get("TargetMode", "Internal"))
    return found


def rich_text(node, ns):
    # Phonetic runs are pronunciation annotations, separate from the cell value.
    pieces = []
    for child in node:
        if child.tag == ns + "t":
            pieces.append(child.text or "")
        elif child.tag == ns + "r":
            pieces.extend(t.text or "" for t in child.findall(ns + "t"))
    return "".join(pieces)


def column_letters(number):
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def decode_cell(node, ns, strings, location):
    kind = node.get("t", "n")
    raw = node.findtext(ns + "v")
    formula = node.find(ns + "f")
    if kind == "inlineStr":
        inline = node.find(ns + "is")
        if inline is None:
            # Writers also use an empty inlineStr cell for a stored empty string.
            value = ""
        else:
            value = rich_text(inline, ns)
        cell = field(value, "text", location)
    elif kind == "str" and raw is not None:
        cell = field(raw, "text", location)
    elif raw is None or raw == "":
        cell = field(None, "blank-cell", location)
    elif kind == "s":
        if not re.fullmatch(r"[0-9]+", raw) or int(raw) >= len(strings):
            raise ValueError(f"{location} 的共享字符串索引无效")
        cell = field(strings[int(raw)], "text", location)
    elif kind == "b" and raw in ("0", "1", "true", "false"):
        cell = field(raw in ("1", "true"), "boolean", location)
    elif kind == "n" and DECIMAL.fullmatch(raw):
        # OOXML permits leading +, leading zeros, and fractional forms such as .5.
        cell = field(Number(str(Decimal(raw))), "number", location)
    elif kind in ("d", "e"):
        cell = field(raw, "text", location)
        cell["sourceType"] = "date" if kind == "d" else "error"
    else:
        raise ValueError(f"{location} 的单元格类型或存储值无效")
    if formula is not None:
        cell["formula"] = formula.text or ""
    return cell


def sheet_table(archive, part, name, ns, strings):
    sheet = read_xml(archive, part)
    data = sheet.find(ns + "sheetData")
    if data is None:
        raise ValueError(f"{name} 缺少 sheetData")
    source = {}
    problems = []
    previous_row = 0
    for row in data.findall(ns + "row"):
        index = int(row.get("r", previous_row + 1))
        if not previous_row < index <= 1048576:
            raise ValueError(f"{name} 的行号无效")
        previous_row = index
        cells = {}
        previous_col = 0
        for node in row.findall(ns + "c"):
            col = previous_col + 1
            if "r" in node.attrib:
                address = ADDRESS.fullmatch(node.attrib["r"])
                if not address or int(address[2]) != index:
                    raise ValueError(f"{name} 的单元格地址无效")
                col = 0
                for letter in address[1]:
                    col = col * 26 + ord(letter) - 64
            if not previous_col < col <= 16384:
                raise ValueError(f"{name} 的列号无效")
            previous_col = col
            location = f"{name}!{column_letters(col)}{index}"
            cells[col] = decode_cell(node, ns, strings, location)
            if "formula" in cells[col] and cells[col]["kind"] == "blank-cell":
                problems.append(issue(location, [cells[col]["formula"]], "请提供公式已计算的值。"))
        source[index] = cells

    populated = [i for i, cells in source.items() if any(
        c["kind"] != "blank-cell" or "formula" in c for c in cells.values())]
    if not populated:
        return table([], [], problems)
    first = populated[0]
    header = source[first]
    left = min(k for k, c in header.items() if c["kind"] != "blank-cell" or "formula" in c)
    right = max(k for k, c in header.items() if c["kind"] != "blank-cell" or "formula" in c)

    def materialize(index, start, stop):
        cells = source.get(index, {})
        return [cells.get(col) or field(None, "blank-cell", f"{name}!{column_letters(col)}{index}")
                for col in range(start, stop + 1)]

    columns = [c["value"] for c in materialize(first, left, right)]
    problems.extend(header_problem(columns, f"{name}!{column_letters(left)}{first}"))
    rows = []
    for index in range(first + 1, max(source) + 1):
        cells = source.get(index, {})
        outside = [col for col, c in cells.items() if (col < left or col > right)
                   and (c["kind"] != "blank-cell" or "formula" in c)]
        if outside:
            start, stop = min(left, min(outside)), max(right, max(outside))
            observed = [c["value"] for c in materialize(index, start, stop)]
            problems.append(issue(f"{name}!{column_letters(outside[0])}{index}", observed,
                                  "请补充表头，标明超出表头范围的单元格归属。"))
        else:
            rows.append(materialize(index, left, right))
    for merge in sheet.findall(ns + "mergeCells/" + ns + "mergeCell"):
        ref = merge.attrib["ref"]
        anchor = ref.split(":")[0]
        address = ADDRESS.fullmatch(anchor)
        if not address:
            raise ValueError(f"{name} 的合并区域地址无效")
        observed = [c["value"] for c in materialize(int(address[2]), left, right)]
        problems.append(issue(f"{name}!{anchor}", observed, f"请拆分合并区域 {ref} 并明确每个单元格的归属。"))
    return table(columns, rows, problems)


def inspect_xlsx(path):
    with zipfile.ZipFile(path) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()):
            raise ValueError("工作簿含重名部件")
        roots = [target for kind, target, mode in relationships(archive, "").values()
                 if kind == "officeDocument" and mode == "Internal"]
        if len(roots) != 1:
            raise ValueError("无法定位工作簿主部件")
        workbook = read_xml(archive, roots[0])
        namespace = workbook.tag.rpartition("}")[0] + "}"
        if workbook.tag not in (f"{{{MAIN}}}workbook", f"{{{STRICT_MAIN}}}workbook"):
            raise ValueError("工作簿主部件格式无效")
        rel_ns = STRICT_REL if namespace == f"{{{STRICT_MAIN}}}" else REL
        rels = relationships(archive, roots[0])
        strings = []
        for kind, target, mode in rels.values():
            if kind == "sharedStrings" and mode == "Internal":
                strings = [rich_text(node, namespace) for node in
                           read_xml(archive, target).findall(namespace + "si")]
        sheets = []
        for sheet in workbook.findall(namespace + "sheets/" + namespace + "sheet"):
            kind, target, mode = rels[sheet.attrib[f"{{{rel_ns}}}id"]]
            if mode != "Internal":
                raise ValueError("工作表须为本地工作簿部件")
            if kind == "chartsheet":
                continue
            if kind != "worksheet":
                raise ValueError("工作表部件类型无效")
            name = sheet.attrib["name"]
            sheets.append(dict(sheet_table(archive, target, name, namespace, strings), name=name))
        if not sheets:
            raise ValueError("工作簿没有工作表")
        active = [s for s in sheets if s["columns"] or s["status"] == "needs_clarification"]
        if len(active) <= 1:
            return active[0] if active else sheets[0]
        names = [s["name"] for s in active]
        result = table([], [], [issue(names[0] + "!A1", names, "请指定要使用的工作表，或说明各表的归属。")])
        result["sheets"] = active
        return result


def run(input_path):
    run_dir = Path.cwd()
    input_dir = run_dir / "input"
    source = input_path.resolve(strict=True)
    analysis = run_dir / "analysis"
    if input_dir.is_symlink() or input_dir not in source.parents or not source.is_file():
        raise ValueError("源文件必须位于本次任务的 input/ 内")
    if analysis.is_symlink() or not analysis.is_dir():
        raise ValueError("本次任务需要本地 analysis/ 目录")
    suffix = source.suffix.lower()
    if suffix == ".json":
        result = inspect_json(source)
    elif suffix == ".xlsx":
        result = inspect_xlsx(source)
    elif suffix in (".csv", ".tsv", ".txt"):
        result = inspect_delimited(source, "," if suffix == ".csv" else "\t")
    else:
        raise ValueError("支持 .json、.xlsx、.csv、.tsv 和 .txt")
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=analysis, mode="w", encoding="utf-8",
                                         errors="backslashreplace", delete=False) as stream:
            temp_path = Path(stream.name)
            stream.writelines(encode(result))
            stream.write("\n")
        os.replace(temp_path, analysis / "data-profile.json")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.input)
    except (OSError, ValueError, KeyError, csv.Error, zipfile.BadZipFile, ET.ParseError,
            RuntimeError, NotImplementedError, OverflowError) as exc:
        print(f"inspect-data: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
