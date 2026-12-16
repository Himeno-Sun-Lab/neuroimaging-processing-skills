---
name: cross-modal-registration
description: "Register and propagate T1 anatomical parcellations (native FreeSurfer parcellations, or standard-space atlases such as Schaefer/AAL) into the DWI/PET/fMRI modality spaces, and provide bidirectional subject-space↔MNI transforms. Trigger phrases: cross-modal registration, register T1 to DWI/PET/fMRI, ROI/atlas propagation, deformation field, spatial alignment, preparing joint structure-function/structure-metabolism analysis, applying parcellation/segmentation results to a modality; trigger even when the user does not say the word \"registration\". Combines ANTs and FSL, choosing the registration strategy by target space (rigid/BBR/nonlinear); fMRI transforms are reused from fMRIPrep, not recomputed. This skill is the hub between t1-t2-structural-processing and dwi/pet/fmri-processing, producing strictly BIDS Derivatives bidirectional transforms and propagated ROIs."
---

# Cross-Modal Registration (hub skill)

Register T1 anatomical parcellation results and propagate them into the respective spaces of DWI, PET and fMRI. This is the step shared by every analysis that needs "structural ROIs + signal from another modality" (structural/functional connectivity, regional distribution of pathological proteins, localization of functional activity). Upstream dependencies: `dicom-to-nifti` (provides BIDS raw data) and `t1-t2-structural-processing` (provides T1 segmentation/parcellation results); downstream consumers: `dwi-processing`, `pet-processing`, `fmri-processing`.

## Core principles (mandatory)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **Do not guess the atlas choice.** Native FreeSurfer parcellations (Desikan-Killiany/Destrieux) and standard-space atlases (Schaefer/AAL, etc.) suit different use cases and require different pipeline steps (whether a T1→MNI nonlinear registration is needed first). If the user has not explicitly specified which atlas the analysis should use, you must ask; do not pick one by default - the wrong atlas makes the ROI definitions of all downstream connectivity/quantitative analyses wrong. See `references/atlas-selection.md`.
3. <!-- CONVENTIONS:interpolation-methods:START -->
**The interpolation method is determined by the type of the data being resampled, independent of the target space (DWI/PET/fMRI/standard space).** The target space only affects which registration is used, not the interpolation method. Before resampling any data, first determine which category it belongs to:
- **Discrete label maps/parcellations, binary masks/ROIs** (e.g. `aparc+aseg`, propagated dseg, lesion masks, fiber bundle ROIs): use **nearest neighbor** (ANTs `NearestNeighbor` / FSL `nearestneighbour`). Linear/spline interpolation produces nonexistent intermediate label values at boundaries, destroying discreteness.
- **Continuous intensity images** (T1, mean b0, mean BOLD, etc.): use **linear or spline** (`Linear`/`BSpline` / `trilinear`/`spline`); do not use nearest neighbor (it produces staircase artifacts).
- **Tissue probability maps** (GM/WM/CSF probabilities): use linear/spline, and **renormalize after resampling** so the class probabilities sum to 1.
- **PET quantitative maps** (SUVR, etc.): use **linear**, to avoid BSpline overshoot affecting quantification.
Neither tool's default interpolation is nearest neighbor, so it **must be specified explicitly**; do not rely on defaults. Deliberately using "linear + threshold" on a binary mask to smooth its boundary for downstream needs is an analysis choice requiring user confirmation, not default behavior, and must be noted in the log.
<!-- CONVENTIONS:interpolation-methods:END -->
   The full reference table (including the exact parameter syntax for each tool, the binary-mask special case, the ANTs MultiLabel option, and the pre-resampling checklist) is in `references/interpolation.md`; check it before you start.
4. **Registration results must pass QC before release.** Do not assume a registration is correct just because the pipeline finished without errors. At minimum, visually inspect the post-registration edge alignment once (overlay contour lines) and record it in the log (see "Run log and QC"). Registration is the step in this pipeline most prone to "looks right, actually off by a few millimetres"; silent errors contaminate every downstream ROI result.
5. **Compose deformation fields into a single step; avoid repeated resampling.** When the atlas is in standard space and the target is a target-modality space, compose the T1→standard-space deformation field and the T1→target-space transform into a single composite transform and resample the atlas once, rather than resampling to T1 space first and then to the target space - repeated resampling accumulates interpolation error and visibly blurs boundaries. See `references/atlas-selection.md`.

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
antsRegistration --version
flirt -version   # FSL
epi_reg           # FSL, for T1-to-EPI boundary-based registration
```

**Multithreading**: ANTs controls the thread count via the environment variable `ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=<N>`; nonlinear registration (SyN, the `-n` option of `antsRegistrationSyN.sh`) is the most time-consuming step and benefits most from parallelism. The actual options are whatever the local tool's `--help` says (per the "Tool availability and local documentation" principle).

Confirm the upstream dependencies are ready: has `t1-t2-structural-processing` produced segmentation/parcellation results (FreeSurfer `aparc+aseg` or equivalent)? Has the target-modality data completed the necessary preprocessing (DWI must already be eddy-current/field corrected; otherwise registration will try to compensate for deformations that preprocessing should have fixed, and the result is unreliable)? If these prerequisite steps are not done, explain the dependency to the user; do not register uncorrected data directly. fMRI is not registered separately in this skill (fMRIPrep transforms are reused, see the section on bidirectional transforms), but confirm that fMRIPrep has finished and its registration QC passed.

## Tool assignment (by target space)

Registration to different target spaces differs in nature and uses different tools and strategies; this is not an arbitrary choice:

| Target space | Registration type | Tool | Rationale |
|---|---|---|---|
| T1 → PET | Rigid (6 DOF) | FSL FLIRT (mutual-information cost function) | Same-subject anatomy does not deform; PET and structural intensity relationships differ greatly, and a mutual-information cost function suits cross-modal registration |
| T1 → DWI | Boundary-based registration (BBR), affine | FSL `epi_reg` or ANTs | DWI (especially b0) has EPI susceptibility distortion; boundary-based registration aligns using tissue boundaries and is more robust than pure intensity-based registration |
| T1 → fMRI (BOLD) | Reuse fMRIPrep transforms; not recomputed in this skill | fMRIPrep outputs | fMRIPrep has already computed BOLD↔T1↔MNI transforms with BBR; recomputing is wasteful and may be inconsistent |
| T1 → standard space (MNI) | Nonlinear (SyN) | ANTs `antsRegistrationSyN.sh` | Only needed when a standard-space atlas (e.g. Schaefer) is required; inter-individual anatomical differences are large, requiring a nonlinear deformation field |

Specific commands, parameters and pitfalls are in the corresponding `references/*.md`. Which registrations to run depends on which target spaces and which atlas this analysis needs (see the next section); do not blindly run every registration.

**Bidirectional transforms and fMRI special handling**: every registration saved by this skill is usable in both directions (forward + inverse), allowing data to flow between subject space and MNI space as needed - subject-space results (DWI FA, PET SUVR) can be moved to MNI for comparison with fMRI, and MNI-space results (fMRI atlases, statistical maps) can be moved back to subject space for comparison with DWI/PET. fMRI BOLD↔T1↔MNI transforms are **reused from fMRIPrep's outputs**; this skill does not recompute them. For the details of bidirectional transforms, fMRIPrep reuse and cross-space composite transforms, see `references/bidirectional.md`.

## Standard workflow

### Step 1: Confirm analysis requirements

Ask (or extract from context / the user's earlier statements) what this run needs:
- Which target spaces to propagate to (DWI / PET / fMRI, multiple allowed)
- Which atlas to use (native FreeSurfer parcellation, or a standard-space atlas such as Schaefer; use `references/atlas-selection.md` to help the user decide, but the final choice must be confirmed by the user - do not decide for them)

This step directly determines which registrations will be run later; if missing, ask per core principle 2, do not guess.

### Step 2: Register to the required target spaces

Following the "Tool assignment" table, run the corresponding registration for each target space this analysis actually needs. If the atlas is a standard-space atlas, additionally run the T1→MNI nonlinear registration (see `references/atlas-selection.md`).

### Step 3: Propagate the atlas

Using the transform (or composite transform) from step 2, resample the selected atlas into the target space. **Nearest-neighbour interpolation is mandatory** (core principle 3).

### Step 4: QC

- Visually inspect the registration overlay (structural contours over the target modality; check whether the ventricle and cortical edges align).
- Check whether the propagated ROI mask falls within the brain tissue of the target image (large portions of ROIs falling outside the skull or at the image edge indicate registration failure).
- <!-- CONVENTIONS:registration-similarity-qc-alert:START -->
After registration completes, in addition to visually checking edge alignment, also compute a quantitative similarity metric matching the cost function/registration method used (e.g. the FSL FLIRT cost function value, the final metric value in the ANTs registration convergence log, or normalized mutual information/correlation ratio independently recomputed on the registered images as a cross-check), and compare it with the distribution of that metric over known-good results of the same kind of registration in this project (same tool, same target space, same cost function). **When the metric is clearly below that distribution (indicating abnormal alignment)**, besides flagging the registration as `needs_review` under "do not pass what fails QC", also **generate a three-view (axial/sagittal/coronal) overlay figure** (target-space image as the background, source image as contour lines or a semi-transparent overlay) and provide it to the user together with the anomaly record. An abnormally low similarity metric often has its root cause **not in the registration algorithm itself but in the raw data** (subject positioning/coverage problems, motion or other artifacts, a misused sequence, even a subject/session mismatch); the user needs to judge the root cause visually from the three-view figure, rather than assuming by default that "rerun with a different cost function/initialization" will solve it -- blind reruns cannot hide raw data problems, and may even "register" a data error into a seemingly passing result. There is no universal fixed cutoff value (value ranges of different metrics/tools are not comparable); refer to the empirical distribution of the metric over known-good registrations in this project; when no reference is available, confirm with the user or clearly mark it as "assumed empirically" (in line with the "missing key parameters" principle); never make up a number and judge hastily.
<!-- CONVENTIONS:registration-similarity-qc-alert:END -->
- Record the QC result, see the next section. **A registration that fails QC must not be released to downstream skills**; rerun it (change the cost function, check input quality) or mark it as failed and ask the user.

### Step 5: Write the run log

Maintain `<BIDS root>/derivatives/cross-modal-registration/sourcedata/registration_status.tsv`, in the same format as `dicom-to-nifti`'s `conversion_status.tsv` (`status` values: `in_progress`/`done`/`needs_review`/`failed`), with two extra columns `target_space` and `atlas` to distinguish which registration was run. It is likewise used for checkpoint resume after interruption, in the same way as the "Interruption and resume" section of `dicom-to-nifti`: skip done, clean up and rerun in_progress, do not silently skip failed/needs_review. When marking `needs_review` because the similarity metric is too low, write the trigger reason in the tsv notes column ("similarity below empirical distribution"), save the three-view image as `sub-..._from-<source>_to-<target>_desc-lowsim_qc.png`, and record its path in that row too so the user can open it directly for review.

## Outputs (BIDS Derivatives)

<!-- CONVENTIONS:registration-derivatives-contract:START -->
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
<!-- CONVENTIONS:registration-derivatives-contract:END -->

## Hand-off to downstream skills

- `dwi-processing`: reads `dwi/*_space-dwi_desc-<atlas>_dseg.nii.gz` directly as the ROI definition for tractography and builds the structural connectivity matrix.
- `pet-processing`: reads `pet/*_space-pet_desc-<atlas>_dseg.nii.gz` to extract regional SUVR. Note that PET resolution is low; partial volume effects in small ROIs are handled by `pet-processing` - this skill is only responsible for propagating ROI boundaries accurately.
- `fmri-processing`: functional connectivity is mainly done in MNI space (the fMRIPrep output space) using standard MNI-space atlases (e.g. Schaefer) directly, with no propagation needed from this skill; only subject-space functional connectivity requires propagating the parcellation into BOLD space (using fMRIPrep transforms). Cross-modal comparisons (structural vs functional connectivity, tau distribution vs function) move data via bidirectional transforms, see `references/bidirectional.md`.

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting

- The registration result is shifted as a whole in a fixed direction: check whether the orientation labels of the input images are consistent (RAS/LAS, etc.); a wrong orientation label makes the registration "converge" under a wrong coordinate assumption to a plausible-looking but globally misaligned result.
- Poor DWI/fMRI boundary-based registration: first suspect whether the input has been distortion corrected; boundary-based registration cannot replace field correction, as the two have different requirements - BBR assumes distortion has largely been corrected and only handles residual rigid/affine misalignment.
- Propagated ROIs show "checkerboard" or jagged boundaries: confirm that nearest-neighbour interpolation was used rather than the default linear/spline interpolation.
- A standard-space atlas is visibly blurred with unclear boundaries after propagation to the target space: check whether it was resampled multiple times instead of once via a composite transform (core principle 5).
