"""协调侧检查纳管路径、文本凭证特征与受控资料标记。输出仅含计数。"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

BASELINE_ZIP = "a584ecbee54a3379a4ff9ede05437561b94b17fd2d08027a4bd9c755a80c0dea"
SECRET = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?:sk-(?:proj-)?|ghp_|github_pat_)[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|xox[bp]-[A-Za-z0-9-]{20,}|(?i:Authorization\s*:\s*Bearer\s+[A-Za-z0-9._-]{20,})")


def permitted_path(name):
    path = Path(name)
    forbidden = {".git",".workspace","holdout","benchmark","protected","answers","raw-evidence","receipts","submissions","__pycache__"}
    if (path.is_absolute() or ".." in path.parts or any(p.lower() in forbidden for p in path.parts)
            or path.name.startswith(".env") or path.suffix.lower() in {".log",".pem",".key",".png",".jpeg",".jpg",".webp",".pyc"}):
        raise ValueError("不在纳管范围：" + name)


def inspect_bytes(data, markers):
    if SECRET.search(data) or any(marker in data for marker in markers):
        raise ValueError("检测到待排查凭证或受控资料，未输出内容")
    if data.startswith(b"PK\x03\x04"):
        if sha256(data).hexdigest() != BASELINE_ZIP:
            raise ValueError("未登记的归档格式")
        with ZipFile(BytesIO(data)) as archive:
            for name in archive.namelist():
                permitted_path(name)
                inspect_bytes(archive.read(name),markers)


def git(*args):
    return subprocess.check_output(["git",*args])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--markers",type=Path,help="协调侧生成的外部标记清单，JSON 字符串数组")
    parser.add_argument("--objects",action="store_true")
    parser.add_argument("files",nargs="*")
    args=parser.parse_args()
    if not args.objects and not args.files:
        parser.error("指定待纳管文件，或审计共享对象库")
    markers=[s.encode() for s in json.loads(args.markers.read_text())] if args.markers else []
    for name in args.files:
        permitted_path(name)
        if Path(name).is_symlink():
            raise ValueError("禁止跟随候选符号链接")
        inspect_bytes(Path(name).read_bytes(),markers)
    total=0
    if args.objects:
        trees=set(git("log","--all","--format=%T").decode().splitlines())
        for tree in trees:
            for name in git("ls-tree","-rz","--name-only",tree).split(b"\0"):
                if name:
                    permitted_path(name.decode())
        inventory=git("cat-file","--batch-all-objects","--batch-check=%(objectname) %(objecttype)").decode().splitlines()
        for row in inventory:
            oid,kind=row.split()
            if kind=="blob":
                inspect_bytes(git("cat-file","blob",oid),markers)
                total+=1
    print(json.dumps({"filesChecked":len(args.files),"gitBlobsChecked":total,"result":"PASS"}))


if __name__=="__main__":
    main()
