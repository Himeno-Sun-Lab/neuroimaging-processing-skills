---
name: fmri-processing
description: "fMRI preprocessing with fMRIPrep + functional connectivity analysis with Nilearn (MATLAB-free), primarily resting-state. Triggers: fMRI processing, fMRIPrep, functional connectivity, resting-state, BOLD, confound regression/denoising, Nilearn, structure-function comparison, task-fMRI preprocessing. fMRIPrep is a reproducible glass box, takes native BIDS input and outputs in MNI space; denoising uses aCompCor + 24 motion parameters + censoring of high-motion frames, no GSR by default (optional); functional connectivity uses the same atlas as the structural analysis to enable structure-function comparison, and cross-modal comparison goes through the bidirectional transforms of cross-modal-registration. Task-fMRI data can also be preprocessed, but the main downstream analysis line is resting-state functional connectivity."
---

# fMRI Processing (Preprocessing and Functional Connectivity)

Preprocess with fMRIPrep and compute functional connectivity with Nilearn; the main line is resting-state, ROI/network-based. MATLAB-free throughout.

## Tools and space route (read first)

- **Preprocessing: fMRIPrep.** It combines the best implementations of each stage from FSL/ANTs/FreeSurfer/AFNI, is pure Python + container (Docker/Singularity), consumes BIDS and produces BIDS derivatives, outputs to MNI152NLin2009cAsym space by default, and provides BOLD↔T1↔MNI transforms and a confound-regressor table. It is a "glass box": every step produces a visual report for QC.
- **Functional connectivity: Nilearn (Python)**, done in MNI space (fMRIPrep's output space), with ROIs defined by the same atlas as the structural analysis.
- **Registration is not done in this skill**: fMRI's BOLD↔T1↔MNI transforms are reused from fMRIPrep, and cross-modal comparison goes through the bidirectional transforms of `cross-modal-registration` (see the "Structure-function comparison" section).

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **The denoising strategy is fixed as aCompCor + 24 motion parameters + censoring; no GSR by default.** This is a robust, mainstream combination suited to patient data (large head motion). Global signal regression (GSR) introduces artificial negative correlations and distorts the connectivity distribution, and its use is controversial. It is off by default and is an option the user must explicitly decide on; either way, state it truthfully in the methods record. For confound-regressor selection see `references/denoising.md`. Never add GSR or change the denoising scheme on your own to "make the connectivity cleaner" without telling the user.
3. **Functional connectivity uses the same atlas as the structural analysis, so ROIs match for structure-function comparison.** For functional connectivity (MNI space) and structural connectivity (individual DWI space) to be comparable, they must use the same atlas definition, with ROI correspondence ensured via the bidirectional transforms; never use Schaefer on one side and something else on the other. For atlas and space placement see `references/connectivity.md`.
4. **High-motion subjects/frames must be assessed and handled, never silently included.** Head motion is common in patient data, and motion is the largest artifact source in functional connectivity. Assess with fMRIPrep motion metrics (FD, etc.) and censor high-motion frames at a preset threshold; subjects with excessive overall motion must be assessed for exclusion, logged, and reported to the user. Never include high-motion data as if it were normal. See `references/denoising.md`.
5. **Nothing passes without QC.** fMRIPrep's glass-box reports (registration, before/after denoising) must be checked manually; the plausibility of the functional connectivity matrices (anomalies, distance-dependent artifacts from residual motion) must also be QC'd. Do not deliver anything that fails.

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

## Input contract (BIDS raw)

<!-- CONVENTIONS:bids-input-contract:START -->
**The raw input of processing skills (`t1-t2-structural-processing` / `dwi-processing` / `pet-processing` / `fmri-processing` / `cross-modal-registration`) must come from the BIDS raw produced by `dicom-to-nifti`; a skill must not privately convert DICOM to NIfTI itself and bypass the BIDS layer.** This pairs with `bids-output-contract`: one is responsible for producing well-formed raw data, the others consume only from well-formed raw data.

**Scope (important, so lightweight use is not blocked)**: this convention targets cases that **start from DICOM** or where **an existing BIDS dataset flows across multiple skills** -- in those cases conversion must go through `dicom-to-nifti`, and you must not process only the modalities at hand while leaving others outside BIDS. The criterion is "**is there DICOM to convert / is this inside a BIDS pipeline**", not "does the filename look like BIDS". If the user just **ad hoc** hands over one (or a few) existing NIfTI files for a single skill to run on (e.g. "parcellate this T1", "register these two images"), involving neither DICOM conversion nor inclusion in a BIDS dataset, then **just process them directly -- this is normal lightweight use, and the full dcm2bids/conversion_status ritual need not be forced on it**; only make sure to: (a) not fabricate missing metadata (if missing, ask or flag it as missing; see `missing-parameter-principle`), and (b) note in the output that the input did not come from standard BIDS raw. In other words, this rule blocks "privately bypassing when there is DICOM/a pipeline", not imposing process overhead on one-off small tasks.

**Input precondition checks** before starting (stop on anything missing; do not skip):
1. Confirm the BIDS raw for the modalities this skill needs exists: under `<BIDS root>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/` there are the corresponding `*.nii.gz` files and their sidecars (DWI also needs `.bval/.bvec`), and check that the status of this subject/modality in `sourcedata/conversion_status.tsv` is `done`.
2. **If the raw data for a needed modality is not in BIDS**: go back to `dicom-to-nifti` to convert that modality into BIDS (updating `conversion_status.tsv`), then come back to process. **Strictly forbidden**: converting DICOM directly into the working area with ad hoc `dcm2niix`/home-made scripts just to "get it running first" -- this leaves only some modalities of the raw data in BIDS, making the dataset inconsistent and unverifiable. Also do not process only the modalities already at hand while silently leaving the missing ones outside BIDS.
3. Handle modalities whose status is `needs_review`/`failed` according to their nature (manual confirmation / troubleshoot and reconvert); do not push half-finished or questionable data downstream.

**Output layout**: processing outputs always go to `derivatives/<skill-name>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/` (BIDS-Derivatives naming; the derivatives root contains a `dataset_description.json` with `GeneratedBy`). Do not mix raw, intermediate and final outputs in one flat `work/` directory, and do not write derived NIfTI back into the raw `sub-` directories, polluting the raw data. Pure intermediate/temporary files go in the skill's own `derivatives/<skill>/sub-.../work/` (or a separate scratch area); final deliverables use BIDS-Derivatives naming and directories.

**Deviations require explicit approval**: in special cases such as having no DICOM at all, only loose third-party NIfTI, if you need to deviate from this convention, first explain to the user and get consent, and record the data source and the reason for the deviation in the status file under `sourcedata/`; do not silently take shortcuts.
<!-- CONVENTIONS:bids-input-contract:END -->

## Pre-flight checks

```bash
# fMRIPrep runs via a container
docker --version    # or singularity/apptainer
# functional connectivity
python -c "import nilearn; print(nilearn.__version__)"
```

Confirm the input: BIDS fMRI produced by `dicom-to-nifti` (`func/sub-..._task-<x>_bold.nii.gz` + `.json`, including `RepetitionTime`, `SliceTiming`, multiband information, etc.; task-fMRI additionally needs `events.tsv`). fMRIPrep needs a complete BIDS dataset and FreeSurfer (the results of `t1-t2-structural-processing` can be reused to avoid a duplicate reconstruction).

**Multithreading/resources**: fMRIPrep supports `--nprocs <N>` (total processes) and `--omp-nthreads <N>` (OpenMP threads per process), plus `--mem-mb` to limit memory. Sensible settings speed up a single subject, but fMRIPrep is already memory-hungry per subject, and too large a `--nprocs` easily causes OOM. The local `fmriprep --help` is authoritative for the actual options (per the "Tool availability and local documentation" principle). For parallelism trade-offs in batch runs see `batch-queue-management`.

## Standard workflow

### Step 1: fMRIPrep preprocessing
Run fMRIPrep on the BIDS dataset with output in MNI152NLin2009cAsym space, producing preprocessed BOLD, the confound-regressor table, BOLD↔T1↔MNI transforms, and visual reports. For the command, key options, and FreeSurfer reuse see `references/fmriprep.md`. **Check the glass-box report for each subject** (registration, brain extraction, denoising preparation); subjects that fail are flagged and do not enter the connectivity analysis.

### Step 2: Denoising (confound regression)
Use the aCompCor components + 24 motion parameters from the fMRIPrep confounds table, together with high-pass filtering and censoring of high-motion frames. No GSR by default. See `references/denoising.md`. Denoising is usually applied together with time-series extraction in Nilearn (the `clean` parameters).

### Step 3: Functional connectivity (Nilearn)
Using the same atlas as the structural analysis (in MNI space), extract the mean time series of each ROI and compute the ROI×ROI connectivity matrix (usually Pearson or partial correlation). See `references/connectivity.md`.

### Step 4: Structure-function comparison (if needed)
Functional connectivity is in MNI and structural connectivity is in individual space; align them to a common space for comparison via the bidirectional transforms of `cross-modal-registration`. See the comparison section of `references/connectivity.md`.

### Run log and resume
Maintain `<BIDS root>/derivatives/fmri-processing/sourcedata/fmri_status.tsv` (`status`: `in_progress`/`done`/`needs_review`/`failed`, per stage), recording the key parameters: denoising scheme (GSR or not), censoring threshold, atlas, task/rest. fMRIPrep is slow and supports continuing from where it was interrupted; checkpoint resume works the same as in the upstream skills. Cross-subject scheduling belongs to `batch-queue-management`.

## Outputs (BIDS Derivatives)

```
<BIDS root>/derivatives/fmri-processing/
├── dataset_description.json
├── sourcedata/fmri_status.tsv
└── sub-<label>/[ses-<label>/]func/
    sub-..._task-<x>_desc-denoised_bold.nii.gz             ← denoised BOLD (MNI space)
    sub-..._task-<x>_desc-<atlas>_timeseries.tsv           ← per-ROI time series
    sub-..._task-<x>_desc-<atlas>_connectome.tsv           ← functional connectivity matrix
    sub-..._task-<x>_desc-<atlas>_meta.json                ← denoising/atlas/parameter record
```

- fMRIPrep's original preprocessing outputs stay in its own derivatives directory (`derivatives/fmriprep/`); this skill's connectivity results go in `derivatives/fmri-processing/`.
- `desc-<atlas>` matches the atlas label used in the structural analysis (prerequisite for structure-function comparison).
- Each connectivity matrix comes with a `meta.json` recording the denoising scheme (especially whether GSR was used), censoring, atlas, etc., for `neuroimaging-methods-text`.
- Flags for high-motion subjects and annotations of nodes corresponding to lesioned regions (flagged by `t1-t2-structural-processing`) are recorded as well.
- Only results that pass QC are written.

## Handoff to downstream skills
- `neuroimaging-methods-text` reads `meta.json`/`fmri_status.tsv` to generate the methods description (fMRIPrep version and options, denoising scheme, atlas, censoring, etc.); the parameter record must be complete.
- The functional connectivity matrices are for the user's subsequent statistics; this skill does not do group-level statistics.

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting
- Connectivity matrix shows clear distance-dependent artifacts (correlations between nearby ROIs generally elevated): residual motion; check whether censoring is sufficient and denoising is adequate.
- ROIs of the two matrices do not match in structure-function comparison: confirm the same atlas was used and the bidirectional transform direction is correct; see `references/connectivity.md`.
- fMRIPrep errors/hangs: usually non-compliant BIDS or insufficient container resources; check the BIDS validator and memory/disk.
- Task data needs modeling: this skill's main line is resting-state functional connectivity; task GLM is a separate analysis path; if needed, confirm with the user before extending.
