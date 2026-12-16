---
name: dicom-to-nifti
description: "Convert DICOM images to NIfTI and organize them into a strict BIDS structure. Trigger phrases: DICOM conversion, dcm2niix, dcm2bids, convert to nii/nifti, BIDS-ify, organize raw scan data, import patient images, de-identification/PHI. Uses dcm2bids (dcm2niix underneath), supports single/multi-session, includes PHI de-identification, and determines modality from the DICOM header (not file names). This is the upstream normalization step for all downstream modality processing (structural, DWI, PET, fMRI): even if the user does not say \"BIDS/conversion\", use this skill whenever they mention turning raw DICOM/scan data into an analyzable format. Note the distinction: this skill handles only the conversion itself; orchestrating and scheduling the whole processing chain across a batch of patients is the job of batch-queue-management."
---

# DICOM to NIfTI (BIDS normalization)

This skill converts DICOM data with messy naming and heterogeneous sources into a NIfTI dataset that strictly follows the BIDS specification. It is the **upstream boundary** of the whole neuroimaging pipeline: once this step is done, all downstream skills (`t1-t2-structural-processing`, `dwi-processing`, `pet-processing`, `fmri-processing`, `cross-modal-registration`) can assume their input is clean, standardized and predictable, and no longer need to care how messy the original naming was.

## Core principles (must follow)

1. **Determine modality from the header, not from file names or paths**. File and directory names in real clinical data are almost never consistent (`patient3_2023exam`, `Ax_T1_BRAVO`, flat directories, etc.); judging by file name alone leads to misclassification. Always read the DICOM tags `Modality`, `SeriesDescription`, `ProtocolName`, `ImageType` to determine the sequence type. File names serve only as auxiliary clues.
2. **Output must be strict BIDS**. No matter how messy the input, what is handed downstream is always standard BIDS naming and directory structure. See "Output contract" below.
3. **Ask when you cannot determine reliably; never guess silently**. If neither the header nor the file name can establish which modality a sequence belongs to, list that sequence's key header fields (`SeriesDescription`, `TR`, `TE`, `Modality`, number of frames) to the user and ask, rather than guessing and continuing. In batch scenarios, a single misclassification can contaminate the data of dozens of patients.
4. **De-identify first, then deliver**. No data leaving this pipeline may contain PHI. See "De-identification" below.
5. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->

## Long-task monitoring

<!-- CONVENTIONS:long-task-monitoring:START -->
For very long processing steps (e.g. recon-all, fMRIPrep, eddy, tractography, which often take tens of minutes to hours), do not start them and walk away, only discovering errors at the end. Perform periodic checks while running (heartbeat/progress monitoring) to catch hangs or anomalies promptly: regularly check whether the step's log/outputs are still progressing (e.g. new log lines, growing temporary outputs, process alive), rather than judging success only at the end. When there is no progress for a long time (outputs/logs stalled beyond what is reasonable for that step), treat it as a suspected hang, record it in `*_status.tsv` (e.g. mark `stalled` or `needs_review`) and notify the user, instead of waiting indefinitely. Set the check interval threshold according to the step's reasonable runtime; when there is no basis for it, ask the user or use a conservative value and note it. In batch scenarios `batch-queue-management` monitors the liveness and progress of all jobs centrally; within a single skill, do basic progress checks on its long-task steps.
<!-- CONVENTIONS:long-task-monitoring:END -->

## Toolchain check and project configuration

<!-- CONVENTIONS:toolchain-check:START -->
**The first time each skill runs the relevant processing on a project, first confirm with the user the toolchain to be used, and persist the confirmed result as a project configuration file, so all later conversations can look it up instead of asking again.**

Whether it is the "first time" is determined by whether the configuration file `.neuroimaging-tools.yaml` exists in the project root and contains entries for the tools this skill needs:
- **Exists and complete** → read and use the environment and tool paths recorded there directly; do not ask again.
- **Missing, or lacking entries this skill needs** → enter the first-time confirmation flow (below), and after confirmation write/complete the file.

First-time confirmation flow:
1. List the toolchain this skill will use (e.g. FreeSurfer, MRtrix3, ANTs, FSL, fMRIPrep, dcm2niix, Snakemake, Nilearn, etc., depending on the skill) and confirm their locations/versions with the user. Verify actual availability following the "tool availability and local docs" principle (check `--version`/`--help`; do not guess).
2. **Specifically confirm the location of the Python environment**: make explicit which Python environment is used; **by default use a dedicated conda/mamba environment**; **do not run** this pipeline's Python code **under the system Python, Homebrew Python, or FSL's bundled Python** (package versions in those environments may conflict with the pipeline's requirements, or pollute FSL's own dependencies), unless the user explicitly asks for a specific interpreter. If the current default python is detected to point to a system/brew/FSL interpreter, warn the user and ask them to specify a dedicated conda/mamba environment.
3. Write the confirmed environment and tool settings shared across skills into `.neuroimaging-tools.yaml` in the project root (conda environment name/path, executable location and version of each tool, container images, hardware/resource settings, etc.), and add a short note to the project's `CLAUDE.md` (or `AGENT.md`, if the project uses that convention) pointing to this yaml and stating "do not ask again about the confirmed toolchain", so any later new conversation picks it up automatically.

The configuration file is the single source of truth shared across skills: once one skill has confirmed and written it for the first time, other skills directly reuse the shared entries (e.g. Python environment, FSL/ANTs paths) and only need to add their own specific tools. Whenever any item does not match the record or a tool is actually unavailable, handle it following the "tool availability and local docs" principle and prompt the user to update the configuration; do not silently use a mismatched environment.
<!-- CONVENTIONS:toolchain-check:END -->

## Tool availability and local documentation

<!-- CONVENTIONS:prefer-local-tool-docs:START -->
When an existing tool cannot be used as needed (errors, version mismatch, missing dependencies, unrecognized parameters, etc.), **first consult the tool's local help docs and built-in information** (e.g. `--help`/`-h`, `man`, `--version`, the tool's own usage/docs, installed READMEs), and use them to determine the correct usage and the actual capabilities in the current environment -- **do not rely on training knowledge or web searches to guess** a parameter, version behavior or usage (training knowledge may be outdated, web information may not match the locally installed version, and guessing leads to wrong parameters or misjudged capabilities). Only after confirming through the local help docs that the tool **really cannot** meet the need in the current environment, report to the user: explain the specific problem (which tool, which version, which dependency is missing, which feature is unavailable) and give a recommended solution (e.g. upgrade to a certain version, install a certain dependency, switch to a certain alternative) for the user to decide. Do not force a run with guessed usage, and do not silently downgrade.
<!-- CONVENTIONS:prefer-local-tool-docs:END -->

## Prerequisite checks

Before starting, confirm the tools are available (if missing, prompt the user to install them):

```bash
dcm2niix --version      # underlying converter
dcm2bids --version      # BIDS organization layer
```

De-identification additionally requires `pydicom` (Python) or tools such as `deid`/`gdcm`; see the "De-identification" section.

## Standard workflow

### Step 1: Inspect the DICOM structure

Do not assume a directory layout. First use the dcm2bids helper to scan and list all sequences:

```bash
dcm2bids_helper -d <raw_DICOM_dir> -o <temp_inspection_dir>
```

This converts each sequence into a temporary NIfTI + JSON, so you can see each sequence's actual header fields such as `SeriesDescription` and `ProtocolName`. **Plan which BIDS modality each sequence maps to based on these headers (not file names).**

Common but non-standard naming clues (for identification reference only; the final decision rests on an overall judgment of the header):
- Structural T1: `MPRAGE`, `BRAVO`, `SPGR`, `3D_T1`, `T1w`, `FSPGR`
- Structural T2: `T2w`, `SPACE`, `CUBE_T2`, `FLAIR` (FLAIR is T2-weighted but is named separately as `FLAIR` in BIDS)
- DWI: `DTI`, `DWI`, `b1000`, `ep2d_diff`, multiple b-values/directions
- PET: `Modality` tag is `PT`; the sequence name often contains the tracer name (e.g. `FDG`, `PIB`, `AV1451`, `Tau`, `Amyloid`)
- fMRI: `BOLD`, `rest`, `task`, `ep2d_bold`; `Modality` is `MR` and it is a long-duration 4D sequence

### Step 2: De-identification (PHI)

Remove protected health information before conversion or immediately after it. Key DICOM tags include patient name, ID, date of birth, study date, institution information, etc., as well as information that may be hidden in the `(0008,xxxx)` and `(0010,xxxx)` groups and in private tags.

- For **structural images (T1/T2)**, the pixel data itself can reveal identity via facial reconstruction; consider **defacing** (face removal), see `references/anat.md`.
- For the specific tag list, private-tag handling and defacing tools, see `references/deidentify.md`.

**In batch scenarios, cases where de-identification fails must be recorded in the manual-review list; never skip them silently or continue with PHI.**

### Step 3: Write the dcm2bids configuration

dcm2bids uses a JSON configuration to map sequences (by `SeriesDescription`/`criteria` in the header) to BIDS entities. A configuration template is provided at `assets/dcm2bids_config_template.json`; modify `criteria` to match the actual sequence descriptions in your data.

The core of the configuration: use header fields (not file names) as matching criteria, and output to the correct `datatype` (anat/dwi/func/pet) and `suffix` (T1w/T2w/dwi/bold/pet).

### Step 4: Convert

**Single session**:

```bash
dcm2bids -d <raw_DICOM_dir> -p <participant_ID> \
  -c <config_file.json> -o <BIDS_output_root>
```

**Multi-session** (the same patient scanned multiple times, longitudinal/follow-up): add `-s`:

```bash
dcm2bids -d <DICOM_dir_for_this_scan> -p <participant_ID> -s <sessionID> \
  -c <config_file.json> -o <BIDS_output_root>
```

Participant IDs and session IDs use de-identified codes (e.g. `sub-001`, `ses-01`, `ses-baseline`, `ses-followup`); **never** use the original patient name or hospital ID. Maintain an "original ID <-> de-identified ID" mapping table, stored separately and securely, outside the BIDS dataset.

### Step 5: Modality-specific metadata checks

Each modality has its own metadata that is easily lost but required downstream. After conversion, consult and check as needed:
- DWI: whether bval/bvec were extracted correctly and directions match the protocol -> `references/dwi.md`
- PET: decay correction, frame timing, tracer information -> `references/pet.md`
- fMRI: slice timing, multiband, TR, task events -> `references/fmri.md`
- Structural: generally no extra items, but mind defacing -> `references/anat.md`

### Step 6: Validate the output

- Confirm the directory structure conforms to BIDS: every NIfTI has a matching JSON sidecar, and DWI has bval/bvec.
- Run the BIDS validator (if available): `bids-validator <BIDS_output_root>`.
- Check that the JSON sidecars contain the fields required downstream (see the corresponding reference for each modality).
- Produce a conversion summary: which sequences were converted for each patient, which modality each maps to, and whether any sequences are missing or questionable.

### Step 7: Write the run log (doubles as checkpoint state)

Maintain a structured status file `<BIDS_root>/sourcedata/conversion_status.tsv`, appending/updating one row each time a patient/session is finished. It serves two purposes at once: **run-progress inspection** and **the state source for checkpoint resume after an interruption**. Suggested columns:

```
participant_id  session_id  status         modalities_out              timestamp            note
sub-001         ses-01      done           T1w,T2w,dwi,bold,pet        2026-07-01T09:12:03
sub-002         ses-01      needs_review    T1w,dwi                     2026-07-01T09:15:41  PET sequence tracer label missing, pending confirmation
sub-003         ses-02      failed          -                          2026-07-01T09:18:10  bval/bvec extraction empty
```

`status` value convention: `in_progress` (started but not finished), `done` (conversion + validation passed), `needs_review` (questionable sequence awaiting manual confirmation), `failed` (failed; note records the reason). Keep the format simple and directly viewable with text or spreadsheet tools.

## Interruption and resume

Batch conversion can run for a long time (tens to hundreds of patients) and may be interrupted midway by timeouts, errors or the session ending. When resuming, **do not rerun from scratch**; continue as follows:

1. Read `sourcedata/conversion_status.tsv`.
2. Skip patients/sessions with `status=done`.
3. For entries with `status=in_progress`: the previous run was interrupted here before finishing, so its BIDS output may be partial — first delete or check the incomplete output for that patient/session, then reconvert, to avoid contamination by leftover files.
4. Handle `status=needs_review` and `failed` entries according to their nature (manual confirmation / debug and retry); do not skip them silently.
5. Before starting a new patient/session, first mark its status as `in_progress`, then update it to a terminal state when done — this way, an interruption at any moment can be resumed with progress determined precisely from the status file.

Overall cross-patient scheduling, parallelism and failure-retry strategy are the responsibility of the `batch-queue-management` skill; this skill only guarantees that the status file is sufficient for the upper layer to resume from it.

## Output contract (guarantees to downstream skills)

<!-- CONVENTIONS:bids-output-contract:START -->
Within this skill suite, every skill that consumes or produces BIDS data follows the directory and naming conventions below (produced by the `dicom-to-nifti` skill, consumed by the other skills):

```
<BIDS root>/
├── dataset_description.json
├── sub-<label>/
│   └── [ses-<label>/]              ← present when there are multiple sessions
│       ├── anat/  sub-..._T1w.nii.gz (+ .json), sub-..._T2w.nii.gz
│       ├── dwi/   sub-..._dwi.nii.gz (+ .json/.bval/.bvec)
│       ├── func/  sub-..._task-<x>_bold.nii.gz (+ .json)
│       └── pet/   sub-..._trc-<full compound name>_pet.nii.gz (+ .json)
└── sourcedata/
    └── conversion_status.tsv       ← run log doubling as checkpoint state
```

- All filenames follow BIDS naming and contain no PHI.
- Every image has a complete JSON sidecar.
- The PET `trc-` label uses the full compound name (e.g. `trc-tau18FAV1451`, `trc-beta18FAV45`); the label contains no hyphens.
- `sourcedata/conversion_status.tsv` records the conversion status of each patient/session (in_progress/done/needs_review/failed), used for batch scheduling and checkpoint resume.
- Modality detection is based on the DICOM header; questionable sequences have been manually confirmed or listed, without relying on file/path naming.
<!-- CONVENTIONS:bids-output-contract:END -->

## Integration with batch processing

Large batches of patients are scheduled by the `batch-queue-management` skill; this skill handles the conversion logic for a single subject (or single scan). Any sequence where automatic modality classification fails or has low confidence goes to a "pending manual confirmation" list for the user to review, rather than being skipped or misclassified without notice — silent failures are the hardest to detect in large batches.

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting

- The converted NIfTI has only one frame / a 4D sequence is split into multiple 3D volumes: usually enhanced DICOM (multi-frame single file) or an interrupted series; check dcm2niix's merge options and `SeriesInstanceUID`.
- DWI has no bval/bvec: vendor private tags were not recognized; see `references/dwi.md`.
- Abnormal PET intensities: usually decay/frame correction was not applied correctly; see `references/pet.md`.
- Conflicting names for multiple sequences of the same modality: distinguish them with the BIDS `run-`, `acq-`, `echo-` entities, specified in the dcm2bids configuration.
