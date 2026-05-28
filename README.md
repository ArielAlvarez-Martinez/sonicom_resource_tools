# SONICOM Resource Tools

Standalone maintenance scripts for checking the public SONICOM transfer server,
discovering newly published subjects, and generating SHA-256 checksum data for
dataset integrations.

The scripts use only the Python standard library. They are designed for repeated
maintenance work when SONICOM publishes new subjects or changes resource
availability.

## Get the Tools

Clone the repository:

```bash
git clone https://github.com/ArielAlvarez-Martinez/sonicom_resource_tools.git
cd sonicom_resource_tools
```

Or download the repository ZIP from GitHub, extract it, and run the scripts from
the extracted folder.

## Requirements

The tools use only the Python standard library. No package installation is
required.

Check that Python is available:

```bash
python --version
```

Run a script directly from the repository folder:

```bash
python sonicom_check_resources.py --help
```

## Scripts

| Script | Purpose |
| --- | --- |
| `sonicom_discover_subjects.py` | Probe candidate subject IDs using one sentinel resource per subject. |
| `sonicom_check_resources.py` | Check whether selected official resource URLs exist. |
| `sonicom_generate_checksums.py` | Stream selected remote files and generate SHA-256 checksums. |
| `sonicom_checksum_fragment.py` | Convert one or more generated checksum JSON files into a Python dictionary fragment. |
| `sonicom_apply_generated_checksums.py` | Optional hrtfpykit contributor helper that inserts generated checksums into [`src/hrtfpykit/datasets/checksums.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/checksums.py). |
| `sonicom_common.py` | Shared resource definitions and HTTP/checksum utilities used by the scripts. |

## Common Options

`sonicom_check_resources.py` and `sonicom_generate_checksums.py` share the same
selection options:

| Option | Description |
| --- | --- |
| `--base-url` | SONICOM transfer server base URL. |
| `--subjects` | Comma-separated subject IDs or numbers, such as `P0401,P0402` or `401,402`. |
| `--subject-start`, `--subject-end` | Inclusive numeric subject range used when `--subjects` is omitted. The older aliases `--start` and `--end` also work. |
| `--resources` | Comma-separated resource names or `all`. |
| `--timeout` | HTTP timeout in seconds. |
| `--workers` | Number of parallel worker threads. |
| `--output` | JSON output path. If omitted, JSON is printed to stdout. |

## Resource Names and Variants

Use `--resources` with one or more names:

```text
measured-hrtf
synthetic-hrtf
scanned-mesh
synthetic-mesh
all
```

Measured HRTF variants:

```text
--measured-versions
  Raw
  Raw_NoITD
  Windowed
  Windowed_NoITD
  FreeFieldComp
  FreeFieldComp_NoITD
  FreeFieldCompMinPhase
  FreeFieldCompMinPhase_NoITD

--measured-sample-rates
  44100
  48000
  96000
```

Synthetic HRTF variants:

```text
--synthetic-sample-rates
  44100
  48000
```

Scanned mesh variants:

```text
--scanned-mesh-versions
  raw
  point_cloud
  watertight
```

Synthetic mesh variants:

```text
--synthetic-mesh-versions
  preprocessed
  plugged
  graded_left
  graded_right
```

Most selector options accept `all`:

```bash
python sonicom_check_resources.py \
  --subject-start 401 \
  --subject-end 405 \
  --resources all \
  --measured-versions all \
  --measured-sample-rates all
```

## Discover New Subjects

Probe a candidate range:

```bash
python sonicom_discover_subjects.py \
  --subject-start 401 \
  --subject-end 450 \
  --output outputs/sonicom_subject_discovery.json
```

By default, discovery uses this measured HRTF file as the sentinel:

```text
{subject_id}/HRTF/HRTF/44kHz/{subject_id}_FreeFieldComp_44kHz.sofa
```

The sentinel template can use `subject_id` and `subject_number`:

```bash
python sonicom_discover_subjects.py \
  --subject-start 401 \
  --subject-end 450 \
  --sentinel-template "{subject_id}/HRTF/HRTF/48kHz/{subject_id}_FreeFieldComp_48kHz.sofa"
```

## Check Resource Availability

Check measured HRTFs and scanned meshes for subjects `P0401` to `P0405`:

```bash
python sonicom_check_resources.py \
  --subjects P0401,P0402,P0403,P0404,P0405 \
  --resources measured-hrtf,scanned-mesh \
  --output outputs/sonicom_p0401_p0405_resource_check.json
```

Check only measured `FreeFieldComp` at 44.1 kHz for a future subject range:

```bash
python sonicom_check_resources.py \
  --subject-start 406 \
  --subject-end 410 \
  --resources measured-hrtf \
  --measured-versions FreeFieldComp \
  --measured-sample-rates 44100
```

The command exits with status code `0` when every selected URL exists. It exits
with status code `1` when one or more selected URLs are missing or cannot be
confirmed.

## Generate Checksums

Generate checksums for all measured HRTFs and scanned meshes in a subject range:

```bash
python sonicom_generate_checksums.py \
  --subject-start 401 \
  --subject-end 405 \
  --resources measured-hrtf,scanned-mesh \
  --workers 4 \
  --timeout 120 \
  --output outputs/sonicom_p0401_p0405_checksums.json
```

Generate one small checksum file for testing:

```bash
python sonicom_generate_checksums.py \
  --subjects P0401 \
  --resources measured-hrtf \
  --measured-versions FreeFieldComp \
  --measured-sample-rates 44100 \
  --output outputs/sonicom_p0401_freefieldcomp_44k_checksums.json
```

Checksum generation downloads and streams every selected file. Large selections
can take a long time. If a remote resource is temporarily unavailable but you
still want a JSON report, use `--allow-missing`:

```bash
python sonicom_generate_checksums.py \
  --subject-start 401 \
  --subject-end 405 \
  --resources all \
  --allow-missing \
  --output outputs/sonicom_p0401_p0405_all_checksums.json
```

## Create a Python Fragment

Convert one generated checksum JSON file into a Python dictionary fragment:

```bash
python sonicom_checksum_fragment.py \
  outputs/sonicom_p0401_p0405_checksums.json \
  --output outputs/sonicom_p0401_p0405_checksum_fragment.py
```

Merge several generated checksum JSON files into one fragment:

```bash
python sonicom_checksum_fragment.py \
  outputs/sonicom_p0401_p0405_measured_checksums.json \
  outputs/sonicom_p0401_p0405_mesh_checksums.json \
  --output outputs/sonicom_p0401_p0405_checksum_fragment.py
```

This is useful for manual review before copying values into another project.

## hrtfpykit References

These tools are independent scripts, but they are designed to support SONICOM
maintenance in [hrtfpykit](https://github.com/ArielAlvarez-Martinez/hrtfpykit).
The main hrtfpykit concepts referenced in this README are:

| hrtfpykit concept | Where it lives | Why it matters here |
| --- | --- | --- |
| `SONICOM` dataset class | [`src/hrtfpykit/datasets/sonicom.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/sonicom.py) | Public dataset class that users instantiate to build SONICOM datasets. |
| `SONICOMConfig` | [`src/hrtfpykit/datasets/config.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/config.py) | Declares supported SONICOM subject IDs, resource path templates, variants, exclusions, and download configuration. |
| `SONICOM_CHECKSUMS` | [`src/hrtfpykit/datasets/checksums.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/checksums.py) | Stores official SHA-256 checksums used to verify downloaded SONICOM resources. |
| Download planning and verification | [`src/hrtfpykit/datasets/download.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/download.py) | Expands dataset resource configs into download jobs and verifies file checksums. |
| SONICOM tests | [`tests/test_sonicom.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/tests/test_sonicom.py) | Checks the configured subject range, resource variants, download plans, and dataset behavior. |
| SONICOM docs | [`docs/datasets/sonicom.rst`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/docs/datasets/sonicom.rst) | Documents the SONICOM snapshot currently supported by hrtfpykit. |
| Changelog | [`CHANGELOG.md`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/CHANGELOG.md) | Records dataset support changes for users and releases. |

When these tools find new SONICOM resources, hrtfpykit still needs an explicit
code update. Checksums alone are not enough: `SONICOMConfig.subject_ids` must be
extended, tests must reflect the new range, and the public docs/changelog must
state the supported SONICOM snapshot.

## hrtfpykit Contribution Workflow

This workflow assumes you want to update hrtfpykit after SONICOM publishes new
subjects. Keep the hrtfpykit repository and this tools repository beside each
other so the commands stay simple:

```text
projects/
  hrtfpykit/
  sonicom_resource_tools/
```

### 1. Clone hrtfpykit

```bash
mkdir -p projects
cd projects
git clone https://github.com/ArielAlvarez-Martinez/hrtfpykit.git
```

### 2. Get the tools

Clone this repository next to hrtfpykit:

```bash
git clone https://github.com/ArielAlvarez-Martinez/sonicom_resource_tools.git
```

Or download the ZIP from GitHub, extract it, and rename the extracted folder to
`sonicom_resource_tools`:

```text
projects/
  hrtfpykit/
  sonicom_resource_tools/
```

### 3. Work from the hrtfpykit root

All hrtfpykit update commands below are run from the hrtfpykit repository root:

```bash
cd hrtfpykit
mkdir -p outputs
```

The `outputs/` folder is only a temporary working folder for generated JSON reports.
It does not need to be committed.

### 4. Discover or confirm the new subject range

Probe candidate subject IDs with the default measured `FreeFieldComp` 44.1 kHz
sentinel file:

```bash
python ../sonicom_resource_tools/sonicom_discover_subjects.py \
  --subject-start 406 \
  --subject-end 450 \
  --output outputs/sonicom_subject_discovery.json
```

Read the `found` list in the JSON output and decide which subject range should
be added.

### 5. Check which resources exist

Check all supported resource families for the new range:

```bash
python ../sonicom_resource_tools/sonicom_check_resources.py \
  --subject-start 406 \
  --subject-end 410 \
  --resources all \
  --output outputs/sonicom_p0406_p0410_resource_check.json
```

If you only need measured `FreeFieldComp` at 44.1 kHz, run a narrow check:

```bash
python ../sonicom_resource_tools/sonicom_check_resources.py \
  --subject-start 406 \
  --subject-end 410 \
  --resources measured-hrtf \
  --measured-versions FreeFieldComp \
  --measured-sample-rates 44100 \
  --output outputs/sonicom_p0406_p0410_freefieldcomp_44k_check.json
```

Use the check report to avoid generating checksums for resources that are not
published yet.

### 6. Generate checksums

Generate checksums only for the resources that exist. For example, measured
HRTFs and scanned meshes:

```bash
python ../sonicom_resource_tools/sonicom_generate_checksums.py \
  --subject-start 406 \
  --subject-end 410 \
  --resources measured-hrtf,scanned-mesh \
  --workers 4 \
  --timeout 120 \
  --output outputs/sonicom_p0406_p0410_checksums.json
```

For a narrow measured HRTF update:

```bash
python ../sonicom_resource_tools/sonicom_generate_checksums.py \
  --subject-start 406 \
  --subject-end 410 \
  --resources measured-hrtf \
  --measured-versions FreeFieldComp \
  --measured-sample-rates 44100 \
  --workers 4 \
  --timeout 120 \
  --output outputs/sonicom_p0406_p0410_freefieldcomp_44k_checksums.json
```

### 7. Preview the hrtfpykit checksum update

Run the apply helper in dry-run mode first:

```bash
python ../sonicom_resource_tools/sonicom_apply_generated_checksums.py \
  --checksums-file src/hrtfpykit/datasets/checksums.py \
  --dry-run \
  outputs/sonicom_p0406_p0410_checksums.json
```

The dry run prints how many checksum entries would be inserted, updated, or
skipped.

### 8. Apply generated checksums

When the dry run looks correct, update [`src/hrtfpykit/datasets/checksums.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/checksums.py):

```bash
python ../sonicom_resource_tools/sonicom_apply_generated_checksums.py \
  --checksums-file src/hrtfpykit/datasets/checksums.py \
  outputs/sonicom_p0406_p0410_checksums.json
```

You can also write the updated checksum file to a separate path for review:

```bash
python ../sonicom_resource_tools/sonicom_apply_generated_checksums.py \
  --checksums-file src/hrtfpykit/datasets/checksums.py \
  --output outputs/checksums_updated.py \
  outputs/sonicom_p0406_p0410_checksums.json
```

The apply helper does not use fixed subject anchors. It finds the existing
checksum block for each generated resource group, merges the generated entries,
and rewrites that block in sorted order. It can therefore be reused for future
ranges such as `P0406` to `P0410`, `P0411` to `P0420`, and so on.

### 9. Finish the hrtfpykit code update

The apply helper updates checksum entries only. After applying checksums, update
hrtfpykit manually:

- [`src/hrtfpykit/datasets/config.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/src/hrtfpykit/datasets/config.py): extend `SONICOMConfig.subject_ids` to the
  new supported subject range.
- [`tests/test_sonicom.py`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/tests/test_sonicom.py): update expected subject counts and resource coverage
  checks.
- [`docs/datasets/sonicom.rst`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/docs/datasets/sonicom.rst): update the documented supported SONICOM range
  and date.
- [`CHANGELOG.md`](https://github.com/ArielAlvarez-Martinez/hrtfpykit/blob/main/CHANGELOG.md): record the SONICOM dataset update.

### 10. Run hrtfpykit checks

From the hrtfpykit root:

```bash
PYTHONPATH=src python -m pytest tests/test_sonicom.py -q
```

Useful apply options:

| Option | Description |
| --- | --- |
| `--dry-run` | Print the update summary without writing the checksum file. |
| `--output` | Write the updated checksum file to a separate path instead of modifying the input file. |
| `--replace-existing` | Replace existing checksum values if generated values differ. Without this option, conflicts raise an error. |
| `--allow-missing-groups` | Skip generated groups that do not already exist in the target checksum file. |

## Notes

The SONICOM transfer server can occasionally return transient failures during
large checksum runs. When that happens, rerun the failed subset with a narrower
selection, for example one subject, one version, and one sample rate.

The scripts check and hash official remote files. They do not modify or
redistribute SONICOM data.
