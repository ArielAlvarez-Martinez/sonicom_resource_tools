from __future__ import annotations

import argparse
from pathlib import Path

from sonicom_common import (
    DEFAULT_BASE_URL,
    ResourceJob,
    check_job,
    result_to_dict,
    run_parallel,
    subject_id,
    utc_now,
    write_json,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description=(
            "Discover SONICOM subject IDs by probing one configurable sentinel "
            "resource per candidate subject."
        ),
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument(
        "--subject-start",
        "--start",
        dest="subject_start",
        type=int,
        default=1,
        help="First candidate subject number.",
    )
    parser.add_argument(
        "--subject-end",
        "--end",
        dest="subject_end",
        type=int,
        default=450,
        help="Last candidate subject number.",
    )
    parser.add_argument(
        "--sentinel-template",
        default="{subject_id}/HRTF/HRTF/44kHz/{subject_id}_FreeFieldComp_44kHz.sofa",
        help=(
            "Relative path template used to decide whether a subject exists. "
            "Available fields: subject_id and subject_number."
        ),
    )
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    if args.subject_end < args.subject_start:
        raise ValueError("--subject-end must be greater than or equal to --subject-start")

    jobs = tuple(
        ResourceJob(
            resource="sentinel",
            subject_id=subject_id(index),
            relative_path=args.sentinel_template.format(
                subject_id=subject_id(index),
                subject_number=index,
            ),
        )
        for index in range(args.subject_start, args.subject_end + 1)
    )
    results = run_parallel(
        jobs,
        lambda job: check_job(job, args.base_url, args.timeout),
        args.workers,
    )
    results = sorted(results, key=lambda result: result.job.subject_id)
    found = tuple(result.job.subject_id for result in results if result.exists)
    missing = tuple(result.job.subject_id for result in results if not result.exists)

    payload = {
        "generated_at_utc": utc_now(),
        "base_url": args.base_url,
        "sentinel_template": args.sentinel_template,
        "subject_start": args.subject_start,
        "subject_end": args.subject_end,
        "found_count": len(found),
        "missing_count": len(missing),
        "found": found,
        "missing": missing,
        "results": [result_to_dict(result) for result in results],
    }
    write_json(args.output, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
