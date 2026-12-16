<!--
This file is the "single source of conventions" for the whole neuroimaging skill suite.

Purpose: day to day, edit only this one place; after editing, run scripts/sync_conventions.py
to sync each section inline into the corresponding markers in each skill's SKILL.md.

Important: this file itself is not part of any skill's distribution package; do not pack
the _shared/ directory into any skill's zip. Every skill must be distributed in its
synced, self-contained state and must not depend on this file existing.

How to add a new convention:
1. Add a "## <section-id>" section below and write the body.
2. Insert a pair of markers into each SKILL.md that needs to reference it:
   <!-- CONVENTIONS:<section-id>:START -->
   <!-- CONVENTIONS:<section-id>:END -->
3. Run sync_conventions.py; the content between the markers is automatically replaced with the latest body.
-->

## missing-parameter-principle

**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".

## bids-output-contract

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

## bids-input-contract

**The raw input of processing skills (`t1-t2-structural-processing` / `dwi-processing` / `pet-processing` / `fmri-processing` / `cross-modal-registration`) must come from the BIDS raw produced by `dicom-to-nifti`; a skill must not privately convert DICOM to NIfTI itself and bypass the BIDS layer.** This pairs with `bids-output-contract`: one is responsible for producing well-formed raw data, the others consume only from well-formed raw data.

**Scope (important, so lightweight use is not blocked)**: this convention targets cases that **start from DICOM** or where **an existing BIDS dataset flows across multiple skills** -- in those cases conversion must go through `dicom-to-nifti`, and you must not process only the modalities at hand while leaving others outside BIDS. The criterion is "**is there DICOM to convert / is this inside a BIDS pipeline**", not "does the filename look like BIDS". If the user just **ad hoc** hands over one (or a few) existing NIfTI files for a single skill to run on (e.g. "parcellate this T1", "register these two images"), involving neither DICOM conversion nor inclusion in a BIDS dataset, then **just process them directly -- this is normal lightweight use, and the full dcm2bids/conversion_status ritual need not be forced on it**; only make sure to: (a) not fabricate missing metadata (if missing, ask or flag it as missing; see `missing-parameter-principle`), and (b) note in the output that the input did not come from standard BIDS raw. In other words, this rule blocks "privately bypassing when there is DICOM/a pipeline", not imposing process overhead on one-off small tasks.

**Input precondition checks** before starting (stop on anything missing; do not skip):
1. Confirm the BIDS raw for the modalities this skill needs exists: under `<BIDS root>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/` there are the corresponding `*.nii.gz` files and their sidecars (DWI also needs `.bval/.bvec`), and check that the status of this subject/modality in `sourcedata/conversion_status.tsv` is `done`.
2. **If the raw data for a needed modality is not in BIDS**: go back to `dicom-to-nifti` to convert that modality into BIDS (updating `conversion_status.tsv`), then come back to process. **Strictly forbidden**: converting DICOM directly into the working area with ad hoc `dcm2niix`/home-made scripts just to "get it running first" -- this leaves only some modalities of the raw data in BIDS, making the dataset inconsistent and unverifiable. Also do not process only the modalities already at hand while silently leaving the missing ones outside BIDS.
3. Handle modalities whose status is `needs_review`/`failed` according to their nature (manual confirmation / troubleshoot and reconvert); do not push half-finished or questionable data downstream.

**Output layout**: processing outputs always go to `derivatives/<skill-name>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/` (BIDS-Derivatives naming; the derivatives root contains a `dataset_description.json` with `GeneratedBy`). Do not mix raw, intermediate and final outputs in one flat `work/` directory, and do not write derived NIfTI back into the raw `sub-` directories, polluting the raw data. Pure intermediate/temporary files go in the skill's own `derivatives/<skill>/sub-.../work/` (or a separate scratch area); final deliverables use BIDS-Derivatives naming and directories.

**Deviations require explicit approval**: in special cases such as having no DICOM at all, only loose third-party NIfTI, if you need to deviate from this convention, first explain to the user and get consent, and record the data source and the reason for the deviation in the status file under `sourcedata/`; do not silently take shortcuts.

## registration-derivatives-contract

This skill's outputs follow the BIDS Derivatives specification and are placed under `derivatives/cross-modal-registration/`:

```
<BIDS root>/derivatives/cross-modal-registration/
├── dataset_description.json        ← includes a GeneratedBy field describing the processing chain
└── sub-<label>/
    └── [ses-<label>/]
        ├── anat/
        │   sub-..._from-T1w_to-MNI152NLin2009cAsym_mode-image_xfm.h5   ← T1↔MNI (includes inverse)
        ├── dwi/
        │   sub-..._from-T1w_to-dwi_mode-image_xfm.txt
        │   sub-..._from-dwi_to-T1w_mode-image_xfm.txt                  ← inverse
        │   sub-..._space-dwi_desc-<atlas>_dseg.nii.gz
        ├── pet/
        │   sub-..._from-T1w_to-pet_mode-image_xfm.txt
        │   sub-..._from-pet_to-T1w_mode-image_xfm.txt                  ← inverse
        │   sub-..._space-pet_desc-<atlas>_dseg.nii.gz
        └── func/
            (fMRI BOLD↔T1↔MNI transforms reuse fMRIPrep outputs and are not regenerated here; see below)
            sub-..._space-bold_desc-<atlas>_dseg.nii.gz                 ← parcellation in BOLD native space, if needed
```

- **Transforms are available in both directions**: for registrations between each native modality (DWI/PET) and T1, and between T1 and MNI, both forward and inverse transforms are saved. ANTs `.h5` composite transforms contain both directions themselves; for FSL linear transforms the inverse `.txt` obtained with `-inverse` is stored additionally. Naming follows `from-<source>_to-<target>_mode-image_xfm`; the inverse simply swaps source and target. This lets data flow in both directions between native space and MNI space as needed (native results→MNI for cross-modal comparison, MNI atlases→native space for structural connectivity).
- **fMRI transforms reuse fMRIPrep and are not regenerated**: fMRIPrep already produces high-quality BOLD↔T1w and T1w↔MNI152NLin2009cAsym transforms (`*_from-*_to-*_mode-image_xfm.h5`/`.txt` in its derivatives). This skill does not recompute registration for fMRI; instead it records/references fMRIPrep's transform paths for cross-modal data flow. Only when a parcellation is needed in BOLD native space (e.g. native-space functional connectivity) is fMRIPrep's MNI→BOLD or T1→BOLD transform used to propagate the parcellation there.
- **Composite transforms for cross-modal data flow**: to move native-space results (e.g. DWI FA, PET SUVR) to MNI, chain `from-<modality>_to-T1w` with `from-T1w_to-MNI`; to move MNI-space results (e.g. fMRI atlases or statistical maps) to a native modality, compose in the reverse direction. Multi-step transforms should be composed into a single resampling to avoid repeated interpolation (see the interpolation convention and this skill's core principles).
- Propagated discrete atlases are named `space-<target space>_desc-<atlas label>_dseg.nii.gz`, where `<atlas>` names the specific atlas (e.g. `aparcaseg`, `schaefer400`); if one analysis uses several atlases there are several `desc-` files, which do not overwrite each other.
- `desc-` label values must stay consistent with the modality naming in the `dicom-to-nifti` output contract and with the patient/session codes recorded in `sourcedata/conversion_status.tsv`, so downstream steps can align directly by `sub-`/`ses-`.
- Only registration results that pass QC are written to the official derivatives directory; failures are recorded and flagged in `sourcedata/registration_status.tsv`, and the corresponding `_dseg.nii.gz` is not generated or not used.


## interpolation-methods

**The interpolation method is determined by the type of the data being resampled, independent of the target space (DWI/PET/fMRI/standard space).** The target space only affects which registration is used, not the interpolation method. Before resampling any data, first determine which category it belongs to:
- **Discrete label maps/parcellations, binary masks/ROIs** (e.g. `aparc+aseg`, propagated dseg, lesion masks, fiber bundle ROIs): use **nearest neighbor** (ANTs `NearestNeighbor` / FSL `nearestneighbour`). Linear/spline interpolation produces nonexistent intermediate label values at boundaries, destroying discreteness.
- **Continuous intensity images** (T1, mean b0, mean BOLD, etc.): use **linear or spline** (`Linear`/`BSpline` / `trilinear`/`spline`); do not use nearest neighbor (it produces staircase artifacts).
- **Tissue probability maps** (GM/WM/CSF probabilities): use linear/spline, and **renormalize after resampling** so the class probabilities sum to 1.
- **PET quantitative maps** (SUVR, etc.): use **linear**, to avoid BSpline overshoot affecting quantification.
Neither tool's default interpolation is nearest neighbor, so it **must be specified explicitly**; do not rely on defaults. Deliberately using "linear + threshold" on a binary mask to smooth its boundary for downstream needs is an analysis choice requiring user confirmation, not default behavior, and must be noted in the log.

## methods-text-prompt

After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.

## long-task-monitoring

For very long processing steps (e.g. recon-all, fMRIPrep, eddy, tractography, which often take tens of minutes to hours), do not start them and walk away, only discovering errors at the end. Perform periodic checks while running (heartbeat/progress monitoring) to catch hangs or anomalies promptly: regularly check whether the step's log/outputs are still progressing (e.g. new log lines, growing temporary outputs, process alive), rather than judging success only at the end. When there is no progress for a long time (outputs/logs stalled beyond what is reasonable for that step), treat it as a suspected hang, record it in `*_status.tsv` (e.g. mark `stalled` or `needs_review`) and notify the user, instead of waiting indefinitely. Set the check interval threshold according to the step's reasonable runtime; when there is no basis for it, ask the user or use a conservative value and note it. In batch scenarios `batch-queue-management` monitors the liveness and progress of all jobs centrally; within a single skill, do basic progress checks on its long-task steps.

## prefer-local-tool-docs

When an existing tool cannot be used as needed (errors, version mismatch, missing dependencies, unrecognized parameters, etc.), **first consult the tool's local help docs and built-in information** (e.g. `--help`/`-h`, `man`, `--version`, the tool's own usage/docs, installed READMEs), and use them to determine the correct usage and the actual capabilities in the current environment -- **do not rely on training knowledge or web searches to guess** a parameter, version behavior or usage (training knowledge may be outdated, web information may not match the locally installed version, and guessing leads to wrong parameters or misjudged capabilities). Only after confirming through the local help docs that the tool **really cannot** meet the need in the current environment, report to the user: explain the specific problem (which tool, which version, which dependency is missing, which feature is unavailable) and give a recommended solution (e.g. upgrade to a certain version, install a certain dependency, switch to a certain alternative) for the user to decide. Do not force a run with guessed usage, and do not silently downgrade.

## registration-similarity-qc-alert

After registration completes, in addition to visually checking edge alignment, also compute a quantitative similarity metric matching the cost function/registration method used (e.g. the FSL FLIRT cost function value, the final metric value in the ANTs registration convergence log, or normalized mutual information/correlation ratio independently recomputed on the registered images as a cross-check), and compare it with the distribution of that metric over known-good results of the same kind of registration in this project (same tool, same target space, same cost function). **When the metric is clearly below that distribution (indicating abnormal alignment)**, besides flagging the registration as `needs_review` under "do not pass what fails QC", also **generate a three-view (axial/sagittal/coronal) overlay figure** (target-space image as the background, source image as contour lines or a semi-transparent overlay) and provide it to the user together with the anomaly record. An abnormally low similarity metric often has its root cause **not in the registration algorithm itself but in the raw data** (subject positioning/coverage problems, motion or other artifacts, a misused sequence, even a subject/session mismatch); the user needs to judge the root cause visually from the three-view figure, rather than assuming by default that "rerun with a different cost function/initialization" will solve it -- blind reruns cannot hide raw data problems, and may even "register" a data error into a seemingly passing result. There is no universal fixed cutoff value (value ranges of different metrics/tools are not comparable); refer to the empirical distribution of the metric over known-good registrations in this project; when no reference is available, confirm with the user or clearly mark it as "assumed empirically" (in line with the "missing key parameters" principle); never make up a number and judge hastily.

## toolchain-check

**The first time each skill runs the relevant processing on a project, first confirm with the user the toolchain to be used, and persist the confirmed result as a project configuration file, so all later conversations can look it up instead of asking again.**

Whether it is the "first time" is determined by whether the configuration file `.neuroimaging-tools.yaml` exists in the project root and contains entries for the tools this skill needs:
- **Exists and complete** → read and use the environment and tool paths recorded there directly; do not ask again.
- **Missing, or lacking entries this skill needs** → enter the first-time confirmation flow (below), and after confirmation write/complete the file.

First-time confirmation flow:
1. List the toolchain this skill will use (e.g. FreeSurfer, MRtrix3, ANTs, FSL, fMRIPrep, dcm2niix, Snakemake, Nilearn, etc., depending on the skill) and confirm their locations/versions with the user. Verify actual availability following the "tool availability and local docs" principle (check `--version`/`--help`; do not guess).
2. **Specifically confirm the location of the Python environment**: make explicit which Python environment is used; **by default use a dedicated conda/mamba environment**; **do not run** this pipeline's Python code **under the system Python, Homebrew Python, or FSL's bundled Python** (package versions in those environments may conflict with the pipeline's requirements, or pollute FSL's own dependencies), unless the user explicitly asks for a specific interpreter. If the current default python is detected to point to a system/brew/FSL interpreter, warn the user and ask them to specify a dedicated conda/mamba environment.
3. Write the confirmed environment and tool settings shared across skills into `.neuroimaging-tools.yaml` in the project root (conda environment name/path, executable location and version of each tool, container images, hardware/resource settings, etc.), and add a short note to the project's `CLAUDE.md` (or `AGENT.md`, if the project uses that convention) pointing to this yaml and stating "do not ask again about the confirmed toolchain", so any later new conversation picks it up automatically.

The configuration file is the single source of truth shared across skills: once one skill has confirmed and written it for the first time, other skills directly reuse the shared entries (e.g. Python environment, FSL/ANTs paths) and only need to add their own specific tools. Whenever any item does not match the record or a tool is actually unavailable, handle it following the "tool availability and local docs" principle and prompt the user to update the configuration; do not silently use a mismatched environment.
