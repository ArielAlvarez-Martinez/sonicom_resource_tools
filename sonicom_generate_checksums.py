from __future__ import annotations

import argparse
import sys

from sonicom_common import (
    add_common_arguments,
    build_checksum_tree,
    build_jobs,
    job_sort_key,
    result_to_dict,
    run_parallel,
    sha256_job,
    utc_now,
    write_json,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description=(
            "Generate SHA-256 checksums for selected official SONICOM resources. "
            "This streams each remote file and can take a long time for large selections."
        )
    )
    add_common_arguments(parser)
    parser.add_argument("--chunk-size", type=int, default=1024 * 1024)
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="Return success even when one or more resources cannot be downloaded.",
    )
    args = parser.parse_args()
    if args.chunk_size < 1:
        raise ValueError("--chunk-size must be greater than zero")

    jobs = build_jobs(args)
    print(f"Generating checksums for {len(jobs)} SONICOM resource(s).", file=sys.stderr)
    results = run_parallel(
        jobs,
        lambda job: sha256_job(job, args.base_url, args.timeout, args.chunk_size),
        args.workers,
    )
    results = sorted(results, key=job_sort_key)
    failures = [result for result in results if result.checksum is None]
    payload = {
        "generated_at_utc": utc_now(),
        "base_url": args.base_url,
        "job_count": len(jobs),
        "checksum_count": len(results) - len(failures),
        "failure_count": len(failures),
        "checksums": build_checksum_tree(results),
        "failures": [result_to_dict(result) for result in failures],
        "results": [result_to_dict(result) for result in results],
    }
    write_json(args.output, payload)
    if failures and not args.allow_missing:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

