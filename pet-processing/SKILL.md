---
name: pet-processing
description: "Process PET images for regional quantification of pathological proteins (tau, amyloid). Triggers: PET processing, SUVR, tau/amyloid quantification, tracer uptake, reference region normalization, partial volume correction/PVC, pathological protein distribution, FDG/PIB/AV45/AV1451. Static SUVR is the main line (frame alignment/averaging, reference region normalization, per-region uptake extraction); dynamic acquisition is an optional branch (average the equilibrium window to reduce to static, or reference tissue models on demand); PVC is an optional switch; the reference region is chosen by tracer (tau/amyloid) and the user's protocol. Consumes the parcellation propagated into PET space by cross-modal-registration to extract SUVR. Round-trip relationship with cross-modal-registration: this skill first produces the PET reference image for registration; after registration returns the parcellation, this skill extracts regional SUVR."
---

# PET Processing (SUVR and Regional Quantification of Pathological Proteins)

Process PET for regional quantification of pathological proteins such as tau/amyloid. The main line is static SUVR; dynamic acquisition is an optional branch.

## Sequencing with cross-modal-registration (critical, read first)

As with DWI, this skill has a **round-trip** relationship with `cross-modal-registration`, in this order:

1. **This skill, Stage 1 · Preprocessing**: frame alignment (for multi-frame data); generate the static PET reference image for registration (equilibrium-window average image).
2. **cross-modal-registration**: use that PET reference image for T1→PET rigid registration (mutual information cost function), propagate the parcellation into PET space, and produce `space-pet_desc-<atlas>_dseg.nii.gz`.
3. **This skill, Stage 2 · Quantification**: use the returned parcellation to extract per-region uptake, normalize by the reference region to get SUVR, optionally apply PVC.

Data are passed via BIDS derivatives files. When the user asks for "PET to SUVR in one go", explain that registration must be interleaved and proceed in three stages.

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **Choose the reference region by tracer and study protocol; do not hard-code it.** Standard reference regions differ between tau (e.g. AV1451) and amyloid (e.g. PIB/AV45) (amyloid commonly uses cerebellar gray matter; tau commonly uses cerebellar gray matter or pons/white matter), and different studies may use different reference regions for the same tracer. Choose according to the data's `trc-` label and the user's specification; if the user has not specified one, present the common options for that tracer and ask them to confirm; do not apply one by default. A wrong reference region systematically shifts every SUVR. See `references/suvr.md`.
3. **Determine static vs. dynamic from frame information; do not guess.** Use the frame information recorded at the `dicom-to-nifti` stage (`FrameTimesStart`/`FrameDuration`) to determine whether the acquisition is static or dynamic. For dynamic data, the default is to average the frames in the tracer equilibrium window, reducing it to static SUVR (most common); fit reference tissue models only when the user explicitly needs dynamic modeling (DVR/BP). If frame information is missing, ask per core principle 1; do not assume the acquisition type. See `references/dynamic.md`.
4. **PVC is an optional analysis step: off by default, decided by the user after assessment.** At PET's low resolution, partial volume effects affect SUVR in small ROIs and thin cortex, but PVC itself introduces assumptions and errors, can make things worse if done poorly, and conventions differ between studies. Do not enable or disable it on the user's behalf by default: explain to the user whether their data are likely to be noticeably affected by partial volume (small ROIs, thin cortical ribbon for tau, etc.), recommend an assessment, and let the user decide whether to apply it and which method to use; when enabled, record the method. See `references/pvc.md`.
5. **This skill does not adjust ROI boundaries to "improve" quantification.** If a propagated parcellation crosses tissue boundaries because of PET's low resolution, the correct response is PVC (optional) or honestly reporting the limitation; **do not** erode/smooth ROIs or cherry-pick voxels on your own initiative—that masks the problem and introduces selection bias. ROI boundaries are accurately propagated by `cross-modal-registration`; this skill uses them as-is.
6. **Nothing passes without QC.** Registration alignment (QC'd by the registration skill), whether the reference region delineation falls in the correct tissue, and whether SUVR values are in a physiologically plausible range all require QC; do not deliver anything that fails. Beyond numeric/threshold checks, also generate a multi-slice visualization of SUVR overlaid on T1 for visual inspection (see below)—values within a "plausible range" do not mean the spatial distribution is correct; problems such as registration offsets or wrong reference region delineation often only show up on the image.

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

## Prerequisites check

```bash
# Requires the tracer quantification toolchain, e.g. PETPVC (for PVC), FSL/ANTs (frame alignment, image operations)
fslmaths           # image arithmetic
# If PVC is enabled: PETPVC toolkit
```

Confirm the upstream input: BIDS PET produced by `dicom-to-nifti` (`sub-..._trc-<full compound name>_pet.nii.gz` + `.json`, containing tracer information, frame timing, and whether decay correction was applied). **Check `ImageDecayCorrected` in the `.json` first**—SUVR assumes the data are decay-corrected; uncorrected data cause systematic bias. If it is missing or the data are uncorrected, handle per core principle 1; do not assume the data are corrected.

## Standard workflow

### Stage 1: Preprocessing (generate the registration reference image)
- Multi-frame data: first align frames (remove inter-frame head motion), then average the frames in the tracer equilibrium window to get the static PET reference image.
- Single-frame static data: use directly as the reference image (still check decay correction).
- For static/dynamic determination and window selection, see `references/dynamic.md`.
The resulting static PET reference image is used by `cross-modal-registration` for T1→PET registration.

### (Interleaved) cross-modal-registration
The registration skill uses the PET reference image to perform T1→PET registration and parcellation propagation, producing `space-pet_desc-<atlas>_dseg.nii.gz`. This skill continues once that is done.

### Stage 2: SUVR quantification
1. **Reference region**: choose the reference region by `trc-` and the user's specification, take the corresponding ROI from the propagated parcellation, and compute the mean reference region uptake. See `references/suvr.md`.
2. **Regional SUVR**: mean uptake in each target region ÷ mean reference region uptake = SUVR. Extract using the propagated parcellation as-is (core principle 5). Once the voxel-wise SUVR image is available, use `scripts/extract_roi_suvr.py` to aggregate per ROI over the parcellation and output a **CSV of mean SUVR per ROI** (with voxel count/mean/SD/median)—this is this skill's core quantitative output for downstream statistics.

   ```bash
   python scripts/extract_roi_suvr.py <suvr.nii.gz> <dseg.nii.gz> <suvr_by_region.csv> \
       --labels <labels.tsv> [--min-voxels 10] \
       [--composite <composite.json> --composite-out <suvr_composite.csv>]
   ```

   `<dseg.nii.gz>` is the parcellation returned by `cross-modal-registration`, already in the same space as the SUVR image (`space-pet_desc-<atlas>_dseg.nii.gz`); the script **does not resample** (resampling labels is the registration skill's responsibility): a shape mismatch is an error, an affine mismatch is a warning. `--labels` maps integer labels to region names (auto-detects three formats: BIDS `dseg.tsv` / FreeSurferColorLUT / JSON; label values refer to the integer voxel values in the parcellation image—note that for some atlases image value = XML index+1); if omitted, numeric label names are used. Optional `--composite` (JSON: `{"composite name": ["member region name", ...]}`) matches by region_name and merges member ROIs **voxel-weighted** (equivalent to the mean over the union, not an average of per-ROI means, which avoids bias from ROI size); missing members trigger a warning and are skipped. Sanity check: SUVR in the subregions of the reference region (e.g. cerebellum) should cluster around ~1.0.
3. **Optional PVC**: if the user decides to apply it, apply the chosen method before extraction. See `references/pvc.md`.
4. **Optional dynamic modeling**: only when explicitly needed. See `references/dynamic.md`.
5. **QC visualization**: use `scripts/plot_suvr_overlay.py` to generate a sagittal/coronal/axial multi-slice PNG of the SUVR image overlaid on T1, **with a full-width voxel value distribution histogram below** (marking the whole-brain mean and the positivity threshold), for visual inspection of whether the spatial distribution is plausible, registration is aligned, and the reference/target regions fall in the correct tissue.

   ```bash
   python scripts/plot_suvr_overlay.py <t1.nii.gz> <suvr.nii.gz> <output.png> \
       --brain-mask <brain_mask.nii.gz> \
       --suvr-label "SUVR (<reference region name>)" [--threshold 1.11] [--cmap PET|RdYlBu_r]
   ```

   `--cmap` selects the SUVR colormap, two choices (shared by overlay/colorbar/histogram so they can be read against each other): `PET` (default, nuclear-medicine rainbow scale black→blue→green→yellow→red→white, emphasizing high uptake) and `RdYlBu_r` (blue→yellow→red diverging scale centered at ~1.0, below the reference region trends blue, above trends red).

   **Default approach (recommended): pass the original whole-head T1 as the underlay (not skull-stripped, keeping skull/scalp as anatomical reference) and pass a separate brain mask via `--brain-mask`**—the underlay shows the whole head, making it easy to check registration and anatomical localization, while the SUVR overlay, colormap window, slice range and histogram statistics are **all restricted to the brain mask**, so registration/interpolation noise outside the brain is neither colored in the overlay nor allowed to skew the colormap range. If you only have a skull-stripped T1 (voxels outside the brain = 0) and no separate mask, you may omit `--brain-mask`; the script then falls back to using the "nonzero T1 region" as the brain mask (the underlay looks skull-stripped). Both approaches use the same overlay/statistics definitions; the only difference is whether the underlay includes extracranial structures. Internally, the script first reorients images to the standard orientation with `nib.as_closest_canonical` before cutting the three views, to avoid sagittal/axial views being swapped because files are stored in different orientations; the colormap range and slice positions are both computed from the actual data inside the brain mask, not guessed from fixed fractions of the whole image.

   **Bottom histogram**: bars are colored by SUVR value using the **same colormap and same normalization** as the overlay/colorbar above (all three consistent and readable against each other); a **solid yellow line** marks the whole-brain mean (`mean`, always computed from the actual voxels inside the brain mask and annotated), a **dashed white line** marks the positivity threshold (`--threshold`), and the title gives the fraction of suprathreshold voxels and the positive/negative call. `--threshold` **has no default**: the threshold varies with tracer/reference region/cohort; if not passed, only the mean line is drawn and no threshold is invented (core principle 1). The output figure is saved as `sub-..._trc-<tracer>_desc-<atlas>_suvroverlay.png`, delivered together with the SUVR results, and included in the QC record.

### Run log and resume
Maintain `<BIDS root>/derivatives/pet-processing/sourcedata/pet_status.tsv` (`status`: `in_progress`/`done`/`needs_review`/`failed`, distinguished by stage), and record key parameters: tracer, reference region, whether PVC was applied and which method, static/dynamic and window. Checkpoint resume works the same as in the preceding skills. Cross-subject scheduling belongs to `batch-queue-management`.

## Outputs (BIDS Derivatives)

Placed under `derivatives/pet-processing/`:

```
<BIDS root>/derivatives/pet-processing/
├── dataset_description.json
├── sourcedata/pet_status.tsv
└── sub-<label>/[ses-<label>/]pet/
    sub-..._trc-<tracer>_space-pet_desc-ref_pet.nii.gz      ← static reference image for registration
    sub-..._trc-<tracer>_desc-suvr_pet.nii.gz               ← SUVR image (voxel-wise)
    sub-..._trc-<tracer>_desc-<atlas>_suvr.tsv              ← per-region SUVR table (from extract_roi_suvr.py; per-ROI mean/SD/median/voxel count)
    sub-..._trc-<tracer>_desc-<atlas>_suvrcomposite.tsv     ← composite ROI SUVR table (optional, voxel-weighted merge)
    sub-..._trc-<tracer>_desc-<atlas>_meta.json             ← reference region, PVC, window and other parameters
    sub-..._trc-<tracer>_desc-<atlas>_suvroverlay.png       ← SUVR-on-T1 QC figure (three views + distribution histogram)
```

- `trc-<tracer>` matches the full-compound-name naming used by `dicom-to-nifti` (e.g. `trc-tau18FAV1451`, `trc-beta18FAV45`).
- Multiple tracers for the same subject: each tracer is processed and output independently, distinguished by `trc-`, never mixed. **Tracer-matching applies on the input side too**: each tracer lives in its own PET space, and SUVR must consume the reference image, T1→PET transform and `space-pet` parcellation from `cross-modal-registration` **for the corresponding `trc-`**; never use another tracer's registration outputs. A batch script that assumes "one PET per subject" and uses generic input/output names without `trc-` will **silently overwrite or mismatch** the first tracer's results when processing the second—always verify that read and write paths include `trc-` (see `cross-modal-registration/references/pet-space.md`).
- Each SUVR result comes with a `meta.json` recording the reference region, whether PVC was applied, the static/dynamic window, etc., for `neuroimaging-methods-text`.
- Regions flagged as unreliable (lesions) by `t1-t2-structural-processing` have their SUVR flagged as well, so downstream users interpret them with caution.
- Only results that pass QC are written.

## Hand-off to downstream skills
- `neuroimaging-methods-text` reads `meta.json`/`pet_status.tsv` to generate the methods description (tracer, reference region, PVC or not, window, etc.); parameter records must be complete and accurate.
- The regional SUVR table is for the user's subsequent statistics; this skill does not do group-level statistics.

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting
- Global SUVR shift: first check whether the reference region is the right choice and whether the reference region ROI falls accurately in the intended tissue (e.g. cerebellar gray matter not including white matter/venous sinuses).
- Low SUVR in small ROIs or cortex: partial volume effect; assess whether PVC is needed (core principle 4).
- Non-quantitative/abnormal intensities: check decay correction and whether the frame-averaging window is correct.
- Parcellation grossly misaligned in PET space: a registration problem; go back to the registration step and check.
