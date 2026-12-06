"""WP00 dataset CLI. One JSON request and one JSON response per invocation."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from families import dataset, require
from readonly_mock import mock_run, unique_object


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, help="SQLite partition history")
    parser.add_argument("--catalog", type=Path, default=ROOT)
    parser.add_argument("--contract", type=Path, default=ROOT / "mock-contract.json")
    parser.add_argument("--trace", type=Path, help="new path in the run owner's evidence directory")
    args = parser.parse_args()
    try:
        request = json.load(sys.stdin, object_pairs_hook=unique_object)
        if request["op"] == "mock":
            require(args.trace is not None)
            contract = json.loads(args.contract.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
            result = mock_run(request, contract, args.trace)
        else:
            require(request["op"] in ("stats", "partition", "expose", "supplement") and args.state is not None)
            result = dataset(request, args.state, args.catalog)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, OverflowError):
        print('{"error":"INVALID_INPUT"}')
        return 2


if __name__ == "__main__":
    sys.exit(main())
