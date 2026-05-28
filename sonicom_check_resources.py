from __future__ import annotations

import argparse

from sonicom_common import (
    add_common_arguments,
    build_jobs,
    job_sort_key,
    check_job,
    result_to_dict,
    run_parallel,
    utc_now,
    write_json,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description="Check which official SONICOM resource URLs exist for selected subjects."
    )
    add_common_arguments(parser)
    args = parser.parse_args()

    jobs = build_jobs(args)
    results = run_parallel(
        jobs,
        lambda job: check_job(job, args.base_url, args.timeout),
        args.workers,
    )
    results = sorted(results, key=job_sort_key)
    missing = [result for result in results if not result.exists]
    payload = {
        "generated_at_utc": utc_now(),
        "base_url": args.base_url,
        "job_count": len(jobs),
        "existing_count": len(results) - len(missing),
        "missing_count": len(missing),
        "missing": [result_to_dict(result) for result in missing],
        "results": [result_to_dict(result) for result in results],
    }
    write_json(args.output, payload)
    return 0 if len(missing) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

