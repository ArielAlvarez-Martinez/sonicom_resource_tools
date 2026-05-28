from __future__ import annotations

import argparse
import json
import pprint
from pathlib import Path
from collections.abc import MutableMapping


def merge_dict(target: MutableMapping, source: dict) -> MutableMapping:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge_dict(target[key], value)
        else:
            target[key] = value
    return target


def prune_empty(value):
    if isinstance(value, dict):
        pruned = {key: prune_empty(item) for key, item in value.items()}
        return {
            key: item
            for key, item in pruned.items()
            if item not in ({}, [], None)
        }
    return value


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description=(
            "Read JSON produced by sonicom_generate_checksums.py and print a "
            "nested checksum dictionary fragment for manual review or insertion."
        ),
    )
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--width", type=int, default=100)
    args = parser.parse_args()

    checksums: dict = {}
    for input_path in args.inputs:
        payload = json.loads(input_path.read_text(encoding="utf-8"))
        merge_dict(checksums, payload.get("checksums", {}))

    text = pprint.pformat(prune_empty(checksums), width=args.width, sort_dicts=True) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
