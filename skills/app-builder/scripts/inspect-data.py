#!/usr/bin/env python3
"""Inspect one local source and write its structural profile in the current run."""
import argparse
import csv
import codecs
import io
import json
import operator
import os
import posixpath
import re
import sys
import tempfile
import zipfile
from decimal import Decimal
from functools import lru_cache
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
    with path.open("rb") as raw:
        bom = raw.peek(2)[:2]
        encoding = "utf-16" if bom in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8-sig"
        size = os.fstat(raw.fileno()).st_size
        previous_limit = csv.field_size_limit()
        with io.TextIOWrapper(raw, encoding=encoding, newline="") as stream:
            try:
                csv.field_size_limit(max(previous_limit, size))
                return delimited_table(stream, delimiter)
            finally:
                csv.field_size_limit(previous_limit)


def delimited_table(stream, delimiter):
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


class JsonObject:
    def __init__(self, pairs):
        self.pairs = pairs


def collect(value, location, result, occurrences=()):
    if isinstance(value, JsonObject):
        positions = {}
        for index, (key, _) in enumerate(value.pairs, 1):
            positions.setdefault(key, []).append(index)
        entry = {"location": location, "keys": [key for key, _ in value.pairs]}
        result["objects"].append(entry)
        for key, indices in positions.items():
            if len(indices) > 1:
                problem = issue(location, entry["keys"], "请为同一对象的重复成员提供唯一键名，并确认各值归属。")
                problem.update(key=key, keyLocation=pointer(location, key), memberPositions=indices)
                if occurrences:
                    problem["occurrences"] = list(occurrences)
                result.setdefault("ambiguities", []).append(problem)
        for index, (key, child) in enumerate(value.pairs, 1):
            path = pointer(location, key)
            chain = occurrences
            if len(positions[key]) > 1:
                chain += ({"location": path, "memberPosition": index},)
            collect(child, path, result, chain)
    elif isinstance(value, list):
        entry = {"location": location, "length": len(value)}
        result["arrays"].append(entry)
        for index, child in enumerate(value):
            collect(child, pointer(location, index), result, occurrences)
    else:
        entry = json_field(value, location)
        result["leaves"].append(entry)
    if occurrences:
        entry["occurrences"] = list(occurrences)


def invalid_number(token):
    raise ValueError(f"无效 JSON 数值 {token}")


def inspect_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        source = json.load(stream, object_pairs_hook=JsonObject, parse_int=Number,
                           parse_float=Number, parse_constant=invalid_number)
    result = {"status": "profiled", "arrays": [], "objects": [], "leaves": []}
    collect(source, "", result)
    if result.get("ambiguities"):
        result["status"] = "needs_clarification"
        return result
    # A rectangular collection of scalar records has an ordered table view as well.
    records = source if isinstance(source, list) else [source]
    if records and all(isinstance(record, JsonObject) for record in records):
        records = [dict(record.pairs) for record in records]
        columns = list(records[0])
        if all(record.keys() == records[0].keys() and
               all(not isinstance(v, (list, JsonObject)) for v in record.values()) for record in records):
            rows = []
            for index, record in enumerate(records):
                base = pointer("", index) if isinstance(source, list) else ""
                rows.append([json_field(record[name], pointer(base, name)) for name in columns])
            header_location = "/0" if isinstance(source, list) else ""
            problems = header_problem(columns, header_location)
            for problem in problems:
                problem["keyLocations"] = [pointer(header_location, key) for key in columns if not key.strip()]
            result.update(table(columns, rows, problems))
    elif records and all(isinstance(row, list) for row in records):
        columns = records[0]
        if any(type(name) is str for name in columns) and all(
                type(name) is str or name is None for name in columns) and all(
                not isinstance(v, (list, JsonObject)) for row in records[1:] for v in row):
            problems = header_problem(columns, "/0")
            missing = [pointer("/0", i) for i, name in enumerate(columns) if name is None or not name.strip()]
            if missing:
                problems[0]["keyLocations"] = missing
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


XSTRING_ESCAPE = re.compile(r"_x([0-9a-fA-F]{4})_")


def decode_xstring(text):
    # A substituted underscore is literal and must not start a second substitution.
    decoded = XSTRING_ESCAPE.sub(lambda m: chr(int(m[1], 16)), text)
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in decoded):
        return decoded.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
    return decoded


def rich_text(node, ns):
    # Phonetic runs are pronunciation annotations, separate from the cell value.
    pieces = []
    for child in node:
        if child.tag == ns + "t":
            pieces.append(decode_xstring(child.text or ""))
        elif child.tag == ns + "r":
            pieces.extend(decode_xstring(t.text or "") for t in child.findall(ns + "t"))
    return "".join(pieces)


def column_letters(number):
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


FORMAT_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\\.|_.|\*.|\[[^\]]*\]|;|[^"\\_*\[;]+')
CONDITION = re.compile(r"(<=|<>|>=|<|=|>)\s*(" + DECIMAL.pattern + r")")
COMPARE = {"<": operator.lt, "<=": operator.le, "=": operator.eq, "<>": operator.ne,
           ">=": operator.ge, ">": operator.gt}


@lru_cache(maxsize=256)
def format_sections(code):
    """Return numeric sections as (condition, unquoted display tokens)."""
    sections = []
    condition = None
    tokens = []
    pos = 0
    while pos < len(code):
        match = FORMAT_TOKEN.match(code, pos)
        if not match:
            return None
        part = match[0].lower()
        pos = match.end()
        if part == ";":
            sections.append((condition, "".join(tokens)))
            condition, tokens = None, []
        elif part.startswith("[") and part[1:-1].lstrip().startswith(("<", "=", ">")):
            guard = CONDITION.fullmatch(part[1:-1].strip())
            if guard is None or condition is not None or len(sections) >= 2:
                return None
            condition = (COMPARE[guard[1]], Decimal(guard[2]))
        elif part.startswith("["):
            if re.fullmatch(r"\[(?:h+|m+|s+)\]", part):
                tokens.append(part)
        elif part[0] not in '"\\_*':
            tokens.append(part)
    sections.append((condition, "".join(tokens)))
    if len(sections) > 4:
        return None
    if len(sections) == 4 or (len(sections) > 1 and "@" in sections[-1][1]):
        sections.pop()
    return sections


def active_tokens(code, value):
    sections = format_sections(code)
    if sections is None:
        return None
    if any(guard for guard, _ in sections):
        for guard, tokens in sections:
            if guard and guard[0](value, guard[1]):
                return tokens
        defaults = {tokens for guard, tokens in sections if guard is None}
        return defaults.pop() if len(defaults) == 1 else None
    if value == 0 and len(sections) == 3:
        return sections[2][1]
    if value < 0 and len(sections) >= 2:
        return sections[1][1]
    return sections[0][1]


def temporal_format(format_id, code, value):
    if code is None:
        if format_id in (18, 19, 20, 21, 32, 33, 34, 35, 45, 46, 47, 55, 56):
            return "time"
        if format_id == 22:
            return "datetime"
        if format_id in (*range(14, 18), *range(27, 32), 36, *range(50, 55), 57, 58):
            return "date"
        if format_id >= 164:
            return "unresolved"
        return None
    tokens = active_tokens(code, value)
    if tokens is None:
        return "unresolved"
    symbols = re.findall(r"am/pm|a/p|\[[hms]+\]|y+|d+|h+|m+|s+", tokens)
    has_date = has_time = False
    for index, symbol in enumerate(symbols):
        if symbol.startswith("m"):
            after_hour = index > 0 and symbols[index - 1].lstrip("[").startswith("h")
            before_second = index + 1 < len(symbols) and symbols[index + 1].lstrip("[").startswith("s")
            if len(symbol) <= 2 and (after_hour or before_second):
                has_time = True
            else:
                has_date = True
        elif symbol[0] in "yd":
            has_date = True
        else:
            has_time = True
    if has_time:
        return "datetime" if has_date else "time"
    return "date" if has_date else None


def apply_number_format(cell, fmt, code, raw):
    temporal = temporal_format(fmt, code, Decimal(str(raw)))
    if temporal or code is not None or cell.get("sourceType") == "date":
        cell.update(numFmtId=fmt, rawValue=raw)
    if code is not None:
        cell["formatCode"] = code
    if temporal == "unresolved":
        cell["formatUnresolved"] = True
    elif temporal:
        cell["sourceType"] = temporal


def read_styles(root, ns):
    formats = {int(n.attrib["numFmtId"]): n.attrib["formatCode"]
               for n in root.findall(ns + "numFmts/" + ns + "numFmt")}
    bases = root.findall(ns + "cellStyleXfs/" + ns + "xf")
    styles = []
    for xf in root.findall(ns + "cellXfs/" + ns + "xf"):
        fmt = xf.get("numFmtId")
        if xf.get("xfId") is not None and (fmt is None or xf.get("applyNumberFormat") in ("0", "false")):
            index = int(xf.attrib["xfId"])
            if not 0 <= index < len(bases):
                raise ValueError("单元格基础样式索引无效")
            fmt = bases[index].get("numFmtId")
        fmt = int(fmt or 0)
        code = formats.get(fmt)
        styles.append((fmt, code))
    return styles


def decode_cell(node, ns, strings, location, styles):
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
        cell = field(decode_xstring(raw), "text", location)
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
        index = int(node.get("s", "0"))
        if not 0 <= index < len(styles):
            raise ValueError(f"{location} 的单元格样式索引无效")
        fmt, code = styles[index]
        apply_number_format(cell, fmt, code, raw)
    elif kind in ("d", "e"):
        cell = field(raw, "text", location)
        cell["sourceType"] = "date" if kind == "d" else "error"
    else:
        raise ValueError(f"{location} 的单元格类型或存储值无效")
    if formula is not None:
        cell["formula"] = formula.text or ""
    cell.setdefault("sourceType", kind)
    return cell


def split_address(text):
    match = ADDRESS.fullmatch(text)
    if not match:
        raise ValueError(f"单元格地址无效 {text}")
    col = 0
    for letter in match[1]:
        col = col * 26 + ord(letter) - 64
    row = int(match[2])
    if col > 16384 or row > 1048576:
        raise ValueError(f"单元格地址越界 {text}")
    return row, col


def rectangle(ref):
    start, _, end = ref.partition(":")
    first, left = split_address(start)
    last, right = split_address(end or start)
    if first > last or left > right:
        raise ValueError(f"区域地址无效 {ref}")
    return first, left, last, right


def contains(bounds, row, col):
    first, left, last, right = bounds
    return first <= row <= last and left <= col <= right


def referenced_tables(archive, part, sheet, ns, rel_ns):
    nodes = sheet.findall(ns + "tableParts/" + ns + "tablePart")
    tables = []
    if nodes:
        links = relationships(archive, part)
        for node in nodes:
            kind, target, mode = links[node.attrib[f"{{{rel_ns}}}id"]]
            if (kind, mode) != ("table", "Internal"):
                raise ValueError("工作表须引用本地表定义")
            definition = read_xml(archive, target)
            if definition.tag != ns + "table":
                raise ValueError("工作表引用的表定义无效")
            ref = definition.attrib["ref"]
            bounds = rectangle(ref)
            headers = None
            if definition.get("headerRowCount") == "0":
                columns = definition.findall(ns + "tableColumns/" + ns + "tableColumn")
                headers = [dict(field(decode_xstring(c.attrib["name"]), "text",
                                      f"{target}#tableColumns/tableColumn[{i}]/@name"),
                                sourceType="tableColumn") for i, c in enumerate(columns, 1)]
                if len(headers) != bounds[3] - bounds[1] + 1:
                    raise ValueError(f"{ref} 隐藏表头的列定义不完整")
            tables.append((decode_xstring(definition.get("displayName", ref)), ref, bounds, headers))
    return tables


def sheet_table(archive, part, name, ns, rel_ns, strings, styles):
    sheet = read_xml(archive, part)
    data = sheet.find(ns + "sheetData")
    if data is None:
        raise ValueError(f"{name} 缺少 sheetData")
    source = {}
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
                row_index, col = split_address(node.attrib["r"])
                if row_index != index:
                    raise ValueError(f"{name} 的单元格地址无效")
            if not previous_col < col <= 16384:
                raise ValueError(f"{name} 的列号无效")
            previous_col = col
            location = f"{name}!{column_letters(col)}{index}"
            cells[col] = decode_cell(node, ns, strings, location, styles)
        source[index] = cells

    merges = [m.attrib["ref"] for m in sheet.findall(ns + "mergeCells/" + ns + "mergeCell")]
    tables = referenced_tables(archive, part, sheet, ns, rel_ns)
    if not tables:
        auto_filter = sheet.find(ns + "autoFilter")
        if auto_filter is None or not auto_filter.get("ref"):
            return profile_region(source, name, merges)
        ref = auto_filter.attrib["ref"]
        cell_ref = r"\$?[A-Z]{1,3}\$?[1-9][0-9]*"
        if not re.fullmatch(fr"{cell_ref}(?::{cell_ref})?", ref):
            raise ValueError(f"筛选区域地址无效 {ref}")
        bounds = rectangle(ref.replace("$", ""))
        tables = [(None, ref, bounds, None)]
    profiles = []
    for title, ref, bounds, headers in tables:
        region = bounds
        if title is None:
            # A filter may include unused rows below its last populated cell.
            first, left, last, right = bounds
            data_rows = (
                row for row, cells in source.items()
                if first < row <= last
                and any(left <= col <= right and populated(cell) for col, cell in cells.items())
            )
            region = first, left, max(data_rows, default=first), right
        profile = profile_region(source, name, merges, region, headers)
        profile["ref"] = ref
        if title is not None:
            profile["tableName"] = title
        profiles.append(profile)
    if len(profiles) == 1:
        result = profiles[0]
    else:
        result = table([], [], [issue(f"{name}!{tables[0][1]}", [ref for _, ref, _, _ in tables],
                                      "请指定要使用的表区域，或说明各表的归属。")])
        result["tables"] = profiles
    for index, cells in source.items():
        outside = [cell for col, cell in cells.items() if populated(cell) and
                   not any(contains(bounds, index, col) for _, _, bounds, _ in tables)]
        if outside:
            result.setdefault("ambiguities", []).append(outside_problem(list(cells.values()), outside))
            result["status"] = "needs_clarification"
    return result


def populated(cell):
    return cell["kind"] != "blank-cell" or "formula" in cell


def outside_problem(fields, extras):
    problem = issue(extras[0]["location"], [c["value"] for c in fields],
                    "请补充表头或表区域，标明超出范围的单元格归属。")
    problem.update(fields=fields, extraColumns=[c["location"] for c in extras])
    return problem


def profile_region(source, name, merges, bounds=None, headers=None):
    if bounds is None:
        for first, cells in source.items():
            header_cols = [col for col, c in cells.items() if populated(c)]
            if header_cols:
                break
        else:
            return table([], [], [])
        left, right = min(header_cols), max(header_cols)
        last = max(source)
    else:
        first, left, last, right = bounds

    def materialize(index, start, stop):
        cells = source.get(index, {})
        return [cells.get(col) or dict(field(None, "blank-cell", f"{name}!{column_letters(col)}{index}"),
                                       sourceType="blank-cell") for col in range(start, stop + 1)]

    header_fields = headers if headers is not None else materialize(first, left, right)
    columns = [c["value"] for c in header_fields]
    problems = header_problem(columns, header_fields[0]["location"])
    rows = []
    for index in range(first, last + 1):
        cells = source.get(index, {})
        extras = []
        for col, cell in cells.items():
            if cell.get("formatUnresolved") and (bounds is None or left <= col <= right):
                problems.append(issue(cell["location"], [cell["rawValue"], cell.get("formatCode", cell["numFmtId"])],
                                      "请确认此数值适用的格式段及其含义。"))
            if "formula" in cell and cell["kind"] == "blank-cell" and (bounds is None or left <= col <= right):
                problems.append(issue(cell["location"], [cell["formula"]], "请提供公式已计算的值。"))
            if bounds is None and not left <= col <= right and populated(cell):
                extras.append(col)
        if index == first and headers is None:
            continue
        if extras:
            fields = materialize(index, min(left, min(cells)), max(right, max(cells)))
            problems.append(outside_problem(fields, [cells[col] for col in extras]))
        else:
            rows.append(materialize(index, left, right))
    for ref in merges:
        anchor = ref.split(":")[0]
        row, col, end_row, end_col = rectangle(ref)
        if bounds and (row > last or end_row < first or col > right or end_col < left):
            continue
        observed = [c["value"] for c in materialize(row, left, right)]
        problems.append(issue(f"{name}!{anchor}", observed, f"请拆分合并区域 {ref} 并明确每个单元格的归属。"))
    return dict(table(columns, rows, problems), headerFields=header_fields)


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
        properties = workbook.find(namespace + "workbookPr")
        date1904 = properties is not None and properties.get("date1904") in ("true", "1")
        styles = [(0, None)]
        strings = []
        for kind, target, mode in rels.values():
            if kind == "styles" and mode == "Internal":
                styles = read_styles(read_xml(archive, target), namespace) or styles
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
            name = decode_xstring(sheet.attrib["name"])
            sheets.append(dict(sheet_table(archive, target, name, namespace, rel_ns, strings, styles), name=name))
        return workbook_profile(sheets, "1904" if date1904 else "1900")


def workbook_profile(sheets, date_system):
    if not sheets:
        raise ValueError("工作簿没有工作表")
    active = [s for s in sheets if s["columns"] or s["status"] == "needs_clarification"]
    if len(active) <= 1:
        result = active[0] if active else sheets[0]
    else:
        names = [s["name"] for s in active]
        result = table([], [], [issue(names[0] + "!A1", names, "请指定要使用的工作表，或说明各表的归属。")])
        result["sheets"] = active
    result["dateSystem"] = date_system
    return result


def biff_sheet(book, sheet, xlrd):
    source = {}
    kinds = ("blank-cell", "text", "number", "number", "boolean", "text", "blank-cell")
    types = ("empty", "text", "number", "date", "boolean", "error", "blank")
    for r in range(sheet.nrows):
        cells = {}
        for c in range(sheet.row_len(r)):
            cell = sheet.cell(r, c)
            kind = kinds[cell.ctype]
            if cell.ctype == xlrd.XL_CELL_EMPTY:
                continue
            value = cell.value
            if kind == "blank-cell":
                value = None
            elif kind == "boolean":
                value = bool(value)
            elif cell.ctype == xlrd.XL_CELL_ERROR:
                value = xlrd.error_text_from_code.get(value, value)
            item = field(value, kind, f"{sheet.name}!{column_letters(c + 1)}{r + 1}")
            item["sourceType"] = types[cell.ctype]
            if cell.ctype in (xlrd.XL_CELL_DATE, xlrd.XL_CELL_NUMBER):
                fmt = book.xf_list[cell.xf_index].format_key
                fmt_info = book.format_map.get(fmt)
                code = fmt_info.format_str if fmt_info else None
                # xlrd's date ctype applies to the entire format, before section selection.
                if code is not None or fmt >= 164:
                    item["sourceType"] = "number"
                if fmt or cell.ctype == xlrd.XL_CELL_DATE:
                    apply_number_format(item, fmt, code, cell.value)
            elif cell.ctype == xlrd.XL_CELL_ERROR:
                item["rawValue"] = cell.value
            cells[c + 1] = item
        source[r + 1] = cells
    merges = [f"{column_letters(c1 + 1)}{r1 + 1}:{column_letters(c2)}{r2}"
              for r1, r2, c1, c2 in sheet.merged_cells]
    return dict(profile_region(source, sheet.name, merges), name=sheet.name)


def inspect_xls(path):
    import struct

    # The installed resource tree may be shared by many independent runs.
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        import xlrd
    finally:
        sys.dont_write_bytecode = previous

    try:
        with xlrd.open_workbook(str(path), formatting_info=True, ragged_rows=True,
                                logfile=sys.stderr) as book:
            sheets = [biff_sheet(book, sheet, xlrd) for sheet in book.sheets()]
            return workbook_profile(sheets, "1904" if book.datemode else "1900")
    except (xlrd.XLRDError, xlrd.compdoc.CompDocError, IndexError, struct.error, AssertionError) as exc:
        raise ValueError(f"BIFF 工作簿读取失败 {exc}") from exc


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
    elif suffix in (".xlsx", ".xlsm"):
        result = inspect_xlsx(source)
    elif suffix == ".xls":
        result = inspect_xls(source)
    elif suffix in (".csv", ".tsv", ".txt"):
        result = inspect_delimited(source, "," if suffix == ".csv" else "\t")
    else:
        raise ValueError("支持 .json、.xlsx、.xlsm、.xls、.csv、.tsv 和 .txt")
    result["sourcePath"] = source.relative_to(run_dir).as_posix()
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
