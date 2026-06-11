from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote


DEFAULT_BASE_URL = "https://transfer.ic.ac.uk:9090/2022_SONICOM-HRTF-DATASET"

MEASURED_VERSIONS = (
    "Raw",
    "Raw_NoITD",
    "Windowed",
    "Windowed_NoITD",
    "FreeFieldComp",
    "FreeFieldComp_NoITD",
    "FreeFieldCompMinPhase",
    "FreeFieldCompMinPhase_NoITD",
)
MEASURED_SAMPLE_RATE_LABELS = {
    44100: "44kHz",
    48000: "48kHz",
    96000: "96kHz",
}
SYNTHETIC_SAMPLE_RATES = (44100, 48000)
SCANNED_MESH_VERSION_LABELS = {
    "raw": ".stl",
    "point_cloud": "_Project1.asc",
    "watertight": "_watertight.stl",
}
SYNTHETIC_MESH_VERSIONS = (
    "preprocessed",
    "plugged",
    "graded_left",
    "graded_right",
)
RESOURCE_NAMES = (
    "measured-hrtf",
    "synthetic-hrtf",
    "scanned-mesh",
    "synthetic-mesh",
)


@dataclass(frozen=True)
class ResourceJob:
    resource: str
    subject_id: str
    relative_path: str
    hrtf_type: str | None = None
    hrtf_version: str | None = None
    sample_rate: int | None = None
    mesh_type: str | None = None
    mesh_version: str | None = None


@dataclass(frozen=True)
class URLCheck:
    job: ResourceJob
    url: str
    exists: bool
    status: int | str
    content_length: int | None
    error: str | None = None


@dataclass(frozen=True)
class ChecksumResult:
    job: ResourceJob
    url: str
    checksum: str | None
    bytes_read: int
    status: int | str
    error: str | None = None


def subject_id(value: str | int) -> str:
    text = str(value).strip()
    if text == "":
        raise ValueError("Subject value cannot be empty")
    if text.upper().startswith("P"):
        number_text = text[1:]
    else:
        number_text = text
    if not number_text.isdigit():
        raise ValueError(f"Invalid SONICOM subject value: {value!r}")
    number = int(number_text)
    if number < 1:
        raise ValueError("SONICOM subject numbers are one-based")
    return f"P{number:04d}"


def parse_csv_values(value: str | None) -> tuple[str, ...]:
    if value is None:
        return ()
    values = tuple(part.strip() for part in value.split(",") if part.strip() != "")
    return values


def parse_int_csv_values(value: str | None) -> tuple[int | str, ...]:
    parsed: list[int | str] = []
    for part in parse_csv_values(value):
        if part.lower() == "all":
            parsed.append("all")
        else:
            parsed.append(int(part))
    return tuple(parsed)


def parse_subjects(args: argparse.Namespace) -> tuple[str, ...]:
    explicit_subjects = parse_csv_values(getattr(args, "subjects", None))
    if explicit_subjects:
        return tuple(subject_id(value) for value in explicit_subjects)
    start = int(getattr(args, "subject_start", getattr(args, "start", 401)))
    end = int(getattr(args, "subject_end", getattr(args, "end", 405)))
    if end < start:
        raise ValueError("--subject-end must be greater than or equal to --subject-start")
    return tuple(subject_id(index) for index in range(start, end + 1))


def expand_all(values: tuple[str, ...], allowed: tuple[str, ...]) -> tuple[str, ...]:
    if len(values) == 0 or any(value.lower() == "all" for value in values):
        return allowed
    unknown = tuple(value for value in values if value not in allowed)
    if unknown:
        raise ValueError(f"Unsupported values {unknown!r}. Expected one of {allowed!r} or 'all'.")
    return values


def expand_all_int(values: tuple[int | str, ...], allowed: tuple[int, ...]) -> tuple[int, ...]:
    if len(values) == 0 or any(isinstance(value, str) and value.lower() == "all" for value in values):
        return allowed
    unknown = tuple(value for value in values if value not in allowed)
    if unknown:
        raise ValueError(f"Unsupported values {unknown!r}. Expected one of {allowed!r} or 'all'.")
    return tuple(int(value) for value in values)


def resource_names(value: str | None) -> tuple[str, ...]:
    values = parse_csv_values(value)
    if len(values) == 0 or any(item.lower() == "all" for item in values):
        return RESOURCE_NAMES
    unknown = tuple(item for item in values if item not in RESOURCE_NAMES)
    if unknown:
        raise ValueError(
            f"Unsupported resource names {unknown!r}. Expected one of {RESOURCE_NAMES!r} or 'all'."
        )
    return values


def measured_hrtf_jobs(
    subjects: Iterable[str],
    versions: tuple[str, ...],
    sample_rates: tuple[int, ...],
) -> Iterator[ResourceJob]:
    for item_subject_id in subjects:
        for version in versions:
            for sample_rate in sample_rates:
                label = MEASURED_SAMPLE_RATE_LABELS[sample_rate]
                relative_path = (
                    f"{item_subject_id}/HRTF/HRTF/{label}/"
                    f"{item_subject_id}_{version}_{label}.sofa"
                )
                yield ResourceJob(
                    resource="measured-hrtf",
                    subject_id=item_subject_id,
                    relative_path=relative_path,
                    hrtf_type="measured",
                    hrtf_version=version,
                    sample_rate=sample_rate,
                )


def synthetic_hrtf_jobs(subjects: Iterable[str], sample_rates: tuple[int, ...]) -> Iterator[ResourceJob]:
    for item_subject_id in subjects:
        for sample_rate in sample_rates:
            relative_path = f"{item_subject_id}/SYNTHETIC_HRTF/HRIR_SONICOM_{sample_rate}.sofa"
            yield ResourceJob(
                resource="synthetic-hrtf",
                subject_id=item_subject_id,
                relative_path=relative_path,
                hrtf_type="synthetic",
                hrtf_version="generic",
                sample_rate=sample_rate,
            )


def scanned_mesh_jobs(subjects: Iterable[str], versions: tuple[str, ...]) -> Iterator[ResourceJob]:
    for item_subject_id in subjects:
        for version in versions:
            relative_path = (
                f"{item_subject_id}/3DSCAN/"
                f"{item_subject_id}{SCANNED_MESH_VERSION_LABELS[version]}"
            )
            yield ResourceJob(
                resource="scanned-mesh",
                subject_id=item_subject_id,
                relative_path=relative_path,
                mesh_type="scanned",
                mesh_version=version,
            )


def synthetic_mesh_jobs(subjects: Iterable[str], versions: tuple[str, ...]) -> Iterator[ResourceJob]:
    for item_subject_id in subjects:
        for version in versions:
            relative_path = f"{item_subject_id}/SYNTHETIC_HRTF/{item_subject_id}_{version}.stl"
            yield ResourceJob(
                resource="synthetic-mesh",
                subject_id=item_subject_id,
                relative_path=relative_path,
                mesh_type="synthetic",
                mesh_version=version,
            )


def build_jobs(args: argparse.Namespace) -> tuple[ResourceJob, ...]:
    subjects = parse_subjects(args)
    resources = resource_names(getattr(args, "resources", None))
    measured_versions = expand_all(
        parse_csv_values(getattr(args, "measured_versions", None)),
        MEASURED_VERSIONS,
    )
    measured_sample_rates = expand_all_int(
        parse_int_csv_values(getattr(args, "measured_sample_rates", None)),
        tuple(MEASURED_SAMPLE_RATE_LABELS),
    )
    synthetic_sample_rates = expand_all_int(
        parse_int_csv_values(getattr(args, "synthetic_sample_rates", None)),
        SYNTHETIC_SAMPLE_RATES,
    )
    scanned_mesh_versions = expand_all(
        parse_csv_values(getattr(args, "scanned_mesh_versions", None)),
        tuple(SCANNED_MESH_VERSION_LABELS),
    )
    synthetic_mesh_versions = expand_all(
        parse_csv_values(getattr(args, "synthetic_mesh_versions", None)),
        SYNTHETIC_MESH_VERSIONS,
    )

    jobs: list[ResourceJob] = []
    if "measured-hrtf" in resources:
        jobs.extend(measured_hrtf_jobs(subjects, measured_versions, measured_sample_rates))
    if "synthetic-hrtf" in resources:
        jobs.extend(synthetic_hrtf_jobs(subjects, synthetic_sample_rates))
    if "scanned-mesh" in resources:
        jobs.extend(scanned_mesh_jobs(subjects, scanned_mesh_versions))
    if "synthetic-mesh" in resources:
        jobs.extend(synthetic_mesh_jobs(subjects, synthetic_mesh_versions))
    return tuple(jobs)


def build_url(base_url: str, relative_path: str) -> str:
    return f"{base_url.rstrip('/')}/{quote(relative_path, safe='/')}"


def request_head(url: str, timeout: float) -> tuple[bool, int | str, int | None, str | None]:
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            length_header = response.headers.get("Content-Length")
            content_length = None if length_header is None else int(length_header)
            return response.status == 200, response.status, content_length, None
    except urllib.error.HTTPError as exc:
        if exc.code not in {405, 501}:
            return False, exc.code, None, str(exc)
    except (OSError, urllib.error.URLError) as exc:
        return False, type(exc).__name__, None, str(exc)

    request = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            length_header = response.headers.get("Content-Length")
            content_length = None if length_header is None else int(length_header)
            return response.status in {200, 206}, response.status, content_length, None
    except urllib.error.HTTPError as exc:
        return False, exc.code, None, str(exc)
    except (OSError, urllib.error.URLError) as exc:
        return False, type(exc).__name__, None, str(exc)


def check_job(job: ResourceJob, base_url: str, timeout: float) -> URLCheck:
    url = build_url(base_url, job.relative_path)
    exists, status, content_length, error = request_head(url, timeout)
    return URLCheck(
        job=job,
        url=url,
        exists=exists,
        status=status,
        content_length=content_length,
        error=error,
    )


def sha256_job(job: ResourceJob, base_url: str, timeout: float, chunk_size: int) -> ChecksumResult:
    url = build_url(base_url, job.relative_path)
    digest = hashlib.sha256()
    bytes_read = 0
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
                bytes_read += len(chunk)
            return ChecksumResult(
                job=job,
                url=url,
                checksum=digest.hexdigest(),
                bytes_read=bytes_read,
                status=response.status,
            )
    except urllib.error.HTTPError as exc:
        return ChecksumResult(
            job=job,
            url=url,
            checksum=None,
            bytes_read=bytes_read,
            status=exc.code,
            error=str(exc),
        )
    except (OSError, urllib.error.URLError) as exc:
        return ChecksumResult(
            job=job,
            url=url,
            checksum=None,
            bytes_read=bytes_read,
            status=type(exc).__name__,
            error=str(exc),
        )


def run_parallel(items: Iterable[ResourceJob], worker, workers: int) -> list:
    item_list = list(items)
    if workers <= 1:
        return [worker(item) for item in item_list]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(worker, item) for item in item_list]
        return [future.result() for future in concurrent.futures.as_completed(futures)]


def job_sort_key(value) -> tuple[object, ...]:
    job = value.job if hasattr(value, "job") else value
    return (
        job.subject_id,
        job.resource,
        job.hrtf_version or "",
        job.sample_rate or 0,
        job.mesh_version or "",
        job.relative_path,
    )


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--subjects", default=None, help="Comma-separated subject IDs or numbers.")
    parser.add_argument(
        "--subject-start",
        "--start",
        dest="subject_start",
        type=int,
        default=401,
        help="First subject number used when --subjects is omitted.",
    )
    parser.add_argument(
        "--subject-end",
        "--end",
        dest="subject_end",
        type=int,
        default=405,
        help="Last subject number used when --subjects is omitted.",
    )
    parser.add_argument(
        "--resources",
        default="measured-hrtf,scanned-mesh",
        help="Comma-separated resources or 'all'.",
    )
    parser.add_argument("--measured-versions", default="all", help="Comma-separated measured HRTF versions or 'all'.")
    parser.add_argument("--measured-sample-rates", default="44100,48000,96000", help="Comma-separated measured HRTF sample rates or 'all'.")
    parser.add_argument("--synthetic-sample-rates", default="44100,48000", help="Comma-separated synthetic HRTF sample rates or 'all'.")
    parser.add_argument("--scanned-mesh-versions", default="raw,point_cloud,watertight", help="Comma-separated scanned mesh versions or 'all'.")
    parser.add_argument("--synthetic-mesh-versions", default="preprocessed,plugged,graded_left,graded_right", help="Comma-separated synthetic mesh versions or 'all'.")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, default=None)


def result_to_dict(result) -> dict:
    value = asdict(result)
    value["job"] = asdict(result.job)
    return value


def write_json(path: Path | None, payload: dict) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if path is None:
        sys.stdout.write(text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def build_checksum_tree(results: Iterable[ChecksumResult]) -> dict[str, object]:
    tree: dict[str, object] = {
        "hrtf": {
            "measured": {},
            "synthetic": {"generic": {}},
        },
        "mesh": {
            "scanned": {},
            "synthetic": {},
        },
    }
    for result in results:
        if result.checksum is None:
            continue
        job = result.job
        if job.resource == "measured-hrtf":
            measured = tree["hrtf"]["measured"]
            version = measured.setdefault(job.hrtf_version, {})
            rate = version.setdefault(job.sample_rate, {})
            rate[Path(job.relative_path).name] = result.checksum
        elif job.resource == "synthetic-hrtf":
            synthetic = tree["hrtf"]["synthetic"]["generic"]
            rate = synthetic.setdefault(job.sample_rate, {})
            rate[f"{job.subject_id}/{Path(job.relative_path).name}"] = result.checksum
        elif job.resource == "scanned-mesh":
            scanned = tree["mesh"]["scanned"]
            version = scanned.setdefault(job.mesh_version, {})
            version[Path(job.relative_path).name] = result.checksum
        elif job.resource == "synthetic-mesh":
            synthetic_mesh = tree["mesh"]["synthetic"]
            version = synthetic_mesh.setdefault(job.mesh_version, {})
            version[Path(job.relative_path).name] = result.checksum
    return tree

