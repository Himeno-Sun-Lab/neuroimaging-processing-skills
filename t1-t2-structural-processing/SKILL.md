---
name: t1-t2-structural-processing
description: "Cortical reconstruction and anatomical parcellation of structural images with FreeSurfer recon-all. Triggers: T1/T2 segmentation, cortical reconstruction, recon-all, FreeSurfer, brain parcellation, aparc/aseg, Desikan-Killiany/Destrieux, extracting anatomical ROIs, structural preprocessing, T2/FLAIR pial refinement, lesion delineation/lesion mask; should also trigger when the user simply says \"parcellate the structural image\". T1 is the primary sequence, with T2/FLAIR as routine auxiliary input to improve the pial surface; produces parcellations in the subject's native T1 space for propagation by cross-modal-registration. Specifically handles interference with segmentation from lesions (tumors, stroke lesions, white matter lesions) and malformations of cortical development (e.g. polymicrogyria) in clinical/patient data, and supports T2/FLAIR-based lesion mask delineation. This skill is the upstream source of all ROI analyses; segmentation quality determines all downstream results. (Standalone WMH quantification from T2/FLAIR is not done for now.)"
---

# T1-T2 Structural Processing (Segmentation and Parcellation)

Use FreeSurfer recon-all to reconstruct cortical surfaces from structural images and perform anatomical parcellation, producing parcellations in the subject's native T1 space. T1 is the primary sequence; T2/FLAIR is a routine auxiliary input to improve pial surface reconstruction. **This is the sole source of all anatomical ROIs in the entire pipeline** -- once this skill's parcellation is wrong, the ROIs propagated by `cross-modal-registration`, and all DWI/PET/fMRI quantification based on those ROIs, will be wrong too, and this is hard to detect downstream. This skill therefore has especially high requirements for QC and for handling abnormal anatomy.

Upstream dependency: `dicom-to-nifti` (provides T1w, T2w/FLAIR under BIDS anat); consumed downstream by `cross-modal-registration`.

**Scope**: this skill does T1-driven, T2/FLAIR-assisted segmentation and parcellation. Standalone white matter hyperintensity (WMH) quantification from T2/FLAIR is currently out of scope -- if needed in the future, it will be added as a separate output line parallel to the T1 parcellation, without affecting the current workflow.

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **Segmentation is the source of everything downstream; nothing passes without QC.** Do not assume the segmentation is correct just because recon-all finished without errors -- FreeSurfer is usually reliable on normal brains, but on clinical/patient data it often produces segmentations that are wrong without any visible error. Every subject must pass visual QC (see `references/qc.md`); subjects that fail are not written to the official derivatives and are not handed downstream.
3. **Regions of abnormal anatomy must be explicitly flagged and must not be delivered as normal parcels.** Lesions (tumor/stroke/white matter lesions) and malformations of cortical development make FreeSurfer's segmentation unreliable in those regions. If a region's segmentation is untrustworthy and cannot be fixed by manual editing, flag the region as unreliable and inform the user, so downstream analyses can exclude or treat that ROI with caution -- never silently deliver an unreliable parcellation as a normal result (this extends core principle 1 to the abnormal-anatomy case: when uncertain, flag/ask; do not pretend it is normal). See `references/lesion-handling.md`.
4. **Choose the interpolation method for resampling by data type.**
<!-- CONVENTIONS:interpolation-methods:START -->
**The interpolation method is determined by the type of the data being resampled, independent of the target space (DWI/PET/fMRI/standard space).** The target space only affects which registration is used, not the interpolation method. Before resampling any data, first determine which category it belongs to:
- **Discrete label maps/parcellations, binary masks/ROIs** (e.g. `aparc+aseg`, propagated dseg, lesion masks, fiber bundle ROIs): use **nearest neighbor** (ANTs `NearestNeighbor` / FSL `nearestneighbour`). Linear/spline interpolation produces nonexistent intermediate label values at boundaries, destroying discreteness.
- **Continuous intensity images** (T1, mean b0, mean BOLD, etc.): use **linear or spline** (`Linear`/`BSpline` / `trilinear`/`spline`); do not use nearest neighbor (it produces staircase artifacts).
- **Tissue probability maps** (GM/WM/CSF probabilities): use linear/spline, and **renormalize after resampling** so the class probabilities sum to 1.
- **PET quantitative maps** (SUVR, etc.): use **linear**, to avoid BSpline overshoot affecting quantification.
Neither tool's default interpolation is nearest neighbor, so it **must be specified explicitly**; do not rely on defaults. Deliberately using "linear + threshold" on a binary mask to smooth its boundary for downstream needs is an analysis choice requiring user confirmation, not default behavior, and must be noted in the log.
<!-- CONVENTIONS:interpolation-methods:END -->
   Application in this skill: when converting parcellations from FreeSurfer conformed space (256³, 1mm) back to the BIDS raw T1w space, parcellations are discrete labels and nearest neighbor must be used. See `references/freesurfer-outputs.md`.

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

## Prerequisite checks

```bash
recon-all --version
export SUBJECTS_DIR=<directory for FreeSurfer results>
```

Confirm the input is the BIDS anat T1w produced by `dicom-to-nifti` (`sub-..._T1w.nii.gz`). If the same subject has multiple T1s (multiple runs), confirm with the user which one to use or whether to average multiple acquisitions; do not default to the first one.

**T2/FLAIR as routine auxiliary input**: this skill uses T1 as the primary sequence and includes T2/FLAIR as a routine auxiliary input -- whenever `dicom-to-nifti` has produced a matching `sub-..._T2w.nii.gz` or `sub-..._FLAIR.nii.gz`, use it for pial surface refinement (see Step 1). This is no longer limited to lesion data: T2/FLAIR pial refinement also improves the pial boundary on ordinary data and is a routinely recommended step. Use FLAIR or T2 according to the sequences actually acquired for this subject; when both are available, choose the one with better quality and more accurate registration to T1. Fall back to the T1-only workflow only when no usable T2/FLAIR exists or its quality is poor enough to degrade the refinement, and note this in the log. For lesion data, T2/FLAIR is additionally used to localize lesion mask delineation (see `references/lesion-handling.md`).

## Standard workflow

### Step 1: Run recon-all

```bash
recon-all -s <FreeSurfer subject id, use the de-identified code e.g. sub-001[_ses-01]> \
  -i <sub-..._T1w.nii.gz> -all
```

- Use the same de-identified code as BIDS for the subject id; for multi-session data, merge the session into the id (e.g. `sub-001_ses-01`), keeping it aligned with the patient/session coding of `dicom-to-nifti` so downstream steps can match by `sub-`/`ses-`.
- recon-all `-all` usually takes several hours per subject. In batch scenarios, always pair it with checkpoint resume (see "Run log and resume").
- **Multithreading speedup**: recon-all supports `-parallel` (both hemispheres in parallel) and `-openmp <N>` (N threads per stage), which can significantly shorten per-subject runtime. The actually supported options and thread limits are whatever the local `recon-all --help` says (per the "tool availability and local documentation" principle; do not assume parameters from memory). In batch runs, make sure threads per subject × parallel subjects does not exceed the machine's cores/memory; see `batch-queue-management` for the trade-offs.

**T2/FLAIR pial refinement (routine step; use when available)**: if the subject has a matching T2/FLAIR, add the corresponding options so recon-all uses it to refine the pial surface:

```bash
# Refine with FLAIR
recon-all -s <id> -i <T1w.nii.gz> -FLAIR <sub-..._FLAIR.nii.gz> -FLAIRpial -all
# Or refine with T2
recon-all -s <id> -i <T1w.nii.gz> -T2 <sub-..._T2w.nii.gz> -T2pial -all
```

Choose only one (FLAIR or T2): the one actually acquired for this subject with the better quality. After refinement, QC must compare the pial surface before and after refinement (see `references/qc.md`): in the vast majority of cases refinement improves the boundary, but if the T2/FLAIR itself is of poor quality or poorly registered, it may pull the pial surface off; in that case fall back to the T1-only result and note it in the log. Decisions such as whether to fall back follow core principle 1: when uncertain, go by the QC result and ask the user if necessary; do not force-adopt the refined result by default.

### Step 2: QC and abnormal-anatomy check

After recon-all completes, visual QC is **mandatory**, focusing on whether the cortical surfaces fit and whether aseg has obvious misclassifications. For clinical data, additionally check lesion/malformation regions. See `references/qc.md` for QC points and `references/lesion-handling.md` for identifying and handling abnormal anatomy.

Problems found in QC fall into two categories:
- Fixable by manual editing (control points, wm.mgz/brainmask edits) -> after editing, rerun the corresponding stages and QC again.
- Not reliably fixable -> per core principle 3, flag the region/subject as unreliable, record it in the log, and inform the user.

### Step 3: Export parcellations to native T1 space

Convert FreeSurfer parcellations (`aparc+aseg`, `aparc.a2009s+aseg`, etc.) from conformed space back to the BIDS raw T1w space using nearest-neighbor interpolation (core principle 4). See `references/freesurfer-outputs.md` for the exact commands and spatial alignment details.

### Step 4: Write the run log

Maintain `<BIDS root>/derivatives/t1-structural-processing/sourcedata/recon_status.tsv`, in the same format as the status files of upstream skills (`status`: `in_progress`/`done`/`needs_review`/`failed`), with an additional column recording abnormal-anatomy flags (e.g. which region of a subject was flagged as unreliable). It is used for batch checkpoint resume, in the same way as upstream skills: skip done, clean up and rerun in_progress, and do not silently skip failed/needs_review.

## Run log and resume

recon-all takes several hours per subject, so the risk of interruption in batch runs is high. When resuming: read `recon_status.tsv` and skip `done`; for subjects in `in_progress` (interrupted midway last time), FreeSurfer supports continuing from the interrupted stage (`recon-all -s <id> -make all`, or specify stages as needed), but before continuing, confirm the subject directory is not corrupted; if it is, clean it up and rerun; handle `needs_review`/`failed` manually according to their nature and do not silently skip them. Overall cross-subject scheduling belongs to `batch-queue-management`.

## Outputs (BIDS Derivatives)

This skill's outputs go in `derivatives/t1-structural-processing/`, for consumption by `cross-modal-registration`:

```
<BIDS root>/derivatives/t1-structural-processing/
├── dataset_description.json
├── sourcedata/
│   └── recon_status.tsv
└── sub-<label>/
    └── [ses-<label>/]
        └── anat/
            sub-..._desc-aparcaseg_dseg.nii.gz      ← Desikan-Killiany + subcortical, native T1w space
            sub-..._desc-aparcaseg_dseg.tsv          ← label-to-region-name lookup table
            sub-..._desc-destrieux_dseg.nii.gz       ← Destrieux (a2009s), if needed
            sub-..._desc-aseg_dseg.nii.gz            ← subcortical structures only, if needed
            sub-..._desc-lesion_mask.nii.gz          ← lesion mask (native T1w space), produced only for lesion data with T2/FLAIR assistance enabled
```

- Parcellations are in the subject's **native T1w space** (the same space as the `anat/sub-..._T1w.nii.gz` output by `dicom-to-nifti`), so coordinates are consistent when `cross-modal-registration` uses the raw T1 as reference.
- The `desc-` labels (`aparcaseg`/`destrieux`/`aseg`) match the `desc-` labels used by `cross-modal-registration` for its propagated outputs, so downstream steps can map them directly.
- Each parcellation comes with a `_dseg.tsv` lookup table (BIDS spec) giving the region name for each integer label.
- Regions flagged as unreliable (abnormal anatomy) are recorded in `recon_status.tsv`, and should preferably also be noted in a notes column of the corresponding `_dseg.tsv`, so downstream steps can tell which ROIs need caution.
- Only results that pass QC are written to this directory; failing ones remain flagged in `sourcedata/recon_status.tsv` and no corresponding `_dseg.nii.gz` is produced.

Keep the complete FreeSurfer subject directory (`SUBJECTS_DIR/<id>/`) as sourcedata or archive it separately, for direct use by `cross-modal-registration`'s `bbregister` (which needs FreeSurfer's native conformed-space data), and to make it easy to re-export other parcellations or do surface analyses later.

## Interfacing with downstream skills

- `cross-modal-registration` has two ways of consuming outputs: read this skill's `desc-*_dseg.nii.gz` (native T1w space) as the parcellation to propagate; or use the retained FreeSurfer subject directory directly for `bbregister` (in conformed space). Both depend on this skill's segmentation being correct, so this skill's QC is the first and most critical quality gate of the whole chain.

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting

- Cortical surface "runs off" or clearly deviates from the gray/white boundary in some region: usually a lesion or malformation in that region, see `references/lesion-handling.md`; or the raw T1 has motion artifacts/intensity inhomogeneity there.
- aseg misclassifies a lesion as some normal structure: FreeSurfer's atlas priors do not recognize lesions and force-fit the closest normal label; this must be identified and flagged manually, see `references/lesion-handling.md`.
- Jagged edges/invalid label values after converting parcellations back to T1w space: confirm nearest-neighbor interpolation was used rather than the default interpolation (core principle 4).
- Same subject with multiple sessions: run recon-all independently on each session's T1; do not reuse results across sessions. For longitudinal analysis, the FreeSurfer longitudinal stream can be used separately if needed, but that is an analysis choice and must be confirmed with the user before use.
