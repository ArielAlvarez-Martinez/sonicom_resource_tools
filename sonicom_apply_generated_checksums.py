from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


RATE_LABELS = {
    44100: "44kHz",
    48000: "48kHz",
    96000: "96kHz",
}
SCANNED_MESH_SUFFIXES = {
    "raw": ".stl",
    "point_cloud": "_Project1.asc",
    "watertight": "_watertight.stl",
}
ENTRY_RE = re.compile(
    r"^(?P<indent>\s*)'(?P<path>P\d{4}[^']*)': '(?P<checksum>[0-9a-f]{64})',\s*$"
)


def generated_groups(json_files: list[Path]) -> dict[tuple[object, ...], dict[str, str]]:
    groups: dict[tuple[object, ...], dict[str, str]] = defaultdict(dict)
    for json_file in json_files:
        payload = json.loads(json_file.read_text(encoding="utf-8"))
        for result in payload.get("results", []):
            checksum = result.get("checksum")
            if not checksum:
                continue
            job = result["job"]
            resource = job["resource"]
            if resource == "measured-hrtf":
                key = (resource, job["hrtf_version"], int(job["sample_rate"]))
                checksum_key = Path(job["relative_path"]).name
            elif resource == "synthetic-hrtf":
                key = (resource, "generic", int(job["sample_rate"]))
                checksum_key = f"{job['subject_id']}/{Path(job['relative_path']).name}"
            elif resource == "scanned-mesh":
                key = (resource, job["mesh_version"])
                checksum_key = Path(job["relative_path"]).name
            elif resource == "synthetic-mesh":
                key = (resource, job["mesh_version"])
                checksum_key = Path(job["relative_path"]).name
            else:
                continue
            groups[key][checksum_key] = checksum
    return dict(groups)


def group_label(key: tuple[object, ...]) -> str:
    return "/".join(str(part) for part in key)


def path_matches_group(relative_path: str, key: tuple[object, ...]) -> bool:
    resource = key[0]
    filename = Path(relative_path).name
    if resource == "measured-hrtf":
        _, version, sample_rate = key
        label = RATE_LABELS[int(sample_rate)]
        return (
            ("/" not in relative_path or f"/HRTF/HRTF/{label}/" in relative_path)
            and filename.endswith(f"_{version}_{label}.sofa")
        )
    if resource == "synthetic-hrtf":
        _, _, sample_rate = key
        return (
            re.match(
                rf"^P\d{{4}}/(?:SYNTHETIC_HRTF/)?HRIR_SONICOM_{sample_rate}\.sofa$",
                relative_path,
            )
            is not None
        )
    if resource == "scanned-mesh":
        _, version = key
        if version == "raw":
            return re.match(r"^P\d{4}\.stl$", filename) is not None
        suffix = SCANNED_MESH_SUFFIXES[str(version)]
        return filename.endswith(suffix)
    if resource == "synthetic-mesh":
        _, version = key
        return filename.endswith(f"_{version}.stl")
    return False


def update_group(
    text: str,
    key: tuple[object, ...],
    generated: dict[str, str],
    replace_existing: bool,
    allow_missing_group: bool,
) -> tuple[str, int, int, int]:
    lines = text.splitlines(keepends=True)
    existing: dict[str, str] = {}
    group_indices: list[int] = []
    indent = None

    for index, line in enumerate(lines):
        match = ENTRY_RE.match(line)
        if match is None:
            continue
        relative_path = match.group("path")
        if not path_matches_group(relative_path, key):
            continue
        group_indices.append(index)
        existing[relative_path] = match.group("checksum")
        if indent is None:
            indent = match.group("indent")

    if not group_indices:
        if allow_missing_group:
            return text, 0, 0, len(generated)
        raise ValueError(f"No existing checksum block found for {group_label(key)!r}")

    conflicts = [
        relative_path
        for relative_path, checksum in generated.items()
        if relative_path in existing and existing[relative_path] != checksum
    ]
    if conflicts and not replace_existing:
        conflict_text = ", ".join(conflicts[:5])
        if len(conflicts) > 5:
            conflict_text += ", ..."
        raise ValueError(
            f"Generated checksums conflict with existing entries in {group_label(key)!r}: "
            f"{conflict_text}. Use --replace-existing to update them."
        )

    inserted = sum(1 for relative_path in generated if relative_path not in existing)
    updated = sum(
        1
        for relative_path, checksum in generated.items()
        if relative_path in existing and existing[relative_path] != checksum
    )
    skipped = sum(
        1
        for relative_path, checksum in generated.items()
        if relative_path in existing and existing[relative_path] == checksum
    )

    merged = dict(existing)
    for relative_path, checksum in generated.items():
        if relative_path not in merged or replace_existing:
            merged[relative_path] = checksum

    first_index = min(group_indices)
    last_index = max(group_indices)
    entry_indent = indent or ""
    block = [
        f"{entry_indent}'{relative_path}': '{checksum}',\n"
        for relative_path, checksum in sorted(merged.items())
    ]
    lines[first_index:last_index + 1] = block
    return "".join(lines), inserted, updated, skipped


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description=(
            "Insert generated SONICOM checksum JSON entries into an existing "
            "Python checksum file while keeping each checksum block sorted."
        ),
    )
    parser.add_argument(
        "--checksums-file",
        type=Path,
        default=Path("src/hrtfpykit/datasets/checksums.py"),
        help="Python file containing the checksum dictionary to update.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional destination file. By default, --checksums-file is updated in place.",
    )
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="Replace existing checksum values when generated values differ.",
    )
    parser.add_argument(
        "--allow-missing-groups",
        action="store_true",
        help="Skip generated groups that do not already exist in the checksum file.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the update summary without writing the updated checksum file.",
    )
    parser.add_argument("json_files", type=Path, nargs="+")
    args = parser.parse_args()

    groups = generated_groups(args.json_files)
    text = args.checksums_file.read_text(encoding="utf-8")
    inserted_total = 0
    updated_total = 0
    skipped_total = 0

    for key in sorted(groups):
        text, inserted, updated, skipped = update_group(
            text=text,
            key=key,
            generated=groups[key],
            replace_existing=args.replace_existing,
            allow_missing_group=args.allow_missing_groups,
        )
        inserted_total += inserted
        updated_total += updated
        skipped_total += skipped

    destination = args.output or args.checksums_file
    if not args.dry_run:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")

    action = "Would insert" if args.dry_run else "Inserted"
    print(
        f"{action} {inserted_total} checksum entries, updated {updated_total}, "
        f"skipped {skipped_total} existing entries across {len(groups)} groups."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
