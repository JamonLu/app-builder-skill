"""Inline optional app-builder assets into an authored HTML file."""

import argparse
import base64
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / "assets"
MARKER = re.compile(r"<!--\s*app-builder:inline\s+([^\s]+)\s*-->")
SCRIPT_HASHES = "%APP_BUILDER_SCRIPT_HASHES%"


class ScriptBodies(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.code = []
        self.inside = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attr_map = {k.lower(): (v or "").strip().lower() for k, v in attrs}
            self.inside = attr_map.get("type") != "text/plain"

    def handle_endtag(self, tag):
        if tag == "script":
            self.inside = False

    def handle_data(self, data):
        if self.inside and data:
            self.code.append(data)


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"第三方资源摘要不一致：{path.name}")
    return data


def _esm_export_to_global(code):
    matches = list(re.finditer(r"export\{([^}]+)\};", code))
    if len(matches) != 1:
        raise ValueError("MapLibre ESM 出口签名不唯一，无法自动转换")
    items = []
    for part in matches[0].group(1).split(","):
        spec = part.strip()
        if " as " in spec:
            local, exported = (x.strip() for x in spec.split(" as ", 1))
            items.append(f"{exported}:{local}")
        else:
            items.append(spec)
    replacement = "globalThis.maplibregl={" + ",".join(items) + "};"
    start, end = matches[0].span()
    return code[:start] + replacement + code[end:]


def assemble(source):
    versions = json.loads((ROOT / "vendor/versions.json").read_text())
    notices = {}
    seen = set()

    def inline(match):
        requested = Path(match[1])
        path = (ROOT / requested).resolve()
        if requested.is_absolute() or not path.is_relative_to(ROOT) or path.suffix not in {".js", ".mjs", ".css"}:
            raise ValueError(f"只能内联 Skill assets 内的 JS/CSS：{requested}")
        if path in seen:
            raise ValueError(f"资源重复：{requested}")
        seen.add(path)
        relative = path.relative_to(ROOT)
        package = None
        if relative.parts[0] == "vendor":
            package = next((entry for name, entry in versions.items()
                            if len(relative.parts) == 3 and relative.parts[1] == f"{name}-{entry['version']}"
                            and path.name in entry["files"]), None)
            if package is None:
                raise ValueError(f"第三方资源未登记固定版本：{requested}")
            data = checked_bytes(path, package["files"][path.name])
            for filename, digest in package["files"].items():
                if filename.upper().startswith(("LICENSE", "NOTICE")):
                    legal = (path.parent / filename)
                    notices[legal] = checked_bytes(legal, digest).decode("utf-8")
        else:
            data = path.read_bytes()
        code = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if path.suffix == ".css":
            if "</style" in code.casefold():
                raise ValueError(f"资源包含提前退出内联标签的标记：{requested}")
            return f"<style>\n{code}\n</style>"
        if "</script" in code.casefold():
            raise ValueError(f"资源包含提前退出内联标签的标记：{requested}")
        if package and relative.parts[1].startswith("maplibre-gl-") and path.name == "maplibre-gl.mjs":
            worker_name = "maplibre-gl-worker.mjs"
            worker_digest = package["files"].get(worker_name)
            if not worker_digest:
                raise ValueError(f"缺少 MapLibre Worker 摘要登记：{worker_name}")
            worker_code = checked_bytes(path.parent / worker_name, worker_digest).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
            if "</script" in worker_code.casefold():
                raise ValueError(f"Worker 资源包含提前退出内联标签的标记：{worker_name}")
            main_code = _esm_export_to_global(code)
            bootstrap = (
                ';(()=>{const w=document.getElementById("app-builder-maplibre-worker")?.textContent||"";'
                'const p=document.getElementById("app-builder-proj4-src")?.textContent||"";'
                'const src=p?p+"\\n"+w+\'\\n;if(typeof self.setProjectionHandler==="function"&&self.proj4)self.setProjectionHandler(d=>self.proj4("EPSG:4326",d));\\n\':w;'
                'globalThis.maplibregl.setWorkerUrl(URL.createObjectURL(new Blob([src],{type:"text/javascript"})));})();'
            )
            return (
                f'<script id="app-builder-maplibre-worker" type="text/plain">\n{worker_code}\n</script>\n'
                f'<script type="module">\n{main_code}\n{bootstrap}\n</script>'
            )
        if package and relative.parts[1].startswith("proj4-") and path.name == "proj4.js":
            return f'<script id="app-builder-proj4-src">\n{code}\n</script>'
        return f"<script>\n{code}\n</script>"

    result = MARKER.sub(inline, source)
    if "app-builder:inline" in result:
        raise ValueError("存在无法解析的内联资源标记")
    if SCRIPT_HASHES in result:
        parser = ScriptBodies()
        parser.feed(result)
        hashes = [
            "'sha256-" + base64.b64encode(hashlib.sha256(code.encode("utf-8")).digest()).decode() + "'"
            for code in dict.fromkeys(parser.code)
        ]
        result = result.replace(SCRIPT_HASHES, " ".join(hashes) or "'none'")
    legal_text = "".join(f"<!--\n{path.parent.name}/{path.name}\n{text}\n-->\n"
                         for path, text in notices.items())
    if any("-->" in text for text in notices.values()):
        raise ValueError("许可证包含 HTML 注释结束符，需随文件保留")
    return result + ("\n" + legal_text if legal_text else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.input.resolve() == args.output.resolve():
            raise ValueError("请选择独立产物路径")
        result = assemble(args.input.read_text(encoding="utf-8"))
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            output.write(result)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
