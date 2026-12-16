---
name: dwi-processing
description: "Complete diffusion imaging (DWI/DTI) processing and structural connectivity analysis with MRtrix3. Triggers: DWI/DTI processing, diffusion preprocessing, eddy/topup, denoising, fiber tracking/tractography, CSD/FOD, structural connectivity/connectome, FA/MD/AD/RD, fiber bundle reconstruction, SIFT2. Covers preprocessing (denoising, Gibbs removal, topup/eddy, bias field correction), CSD, probabilistic tractography (iFOD2+ACT+SIFT2), connectivity matrices, tensor scalar maps, and specific fiber bundle quantification. Consumes the parcellation propagated into DWI space by cross-modal-registration as connectome nodes. Round-trip relationship with cross-modal-registration: this skill first preprocesses and produces a mean b0 for registration; after registration returns the parcellation, this skill builds the connectivity matrix. When the user asks to \"take DWI all the way to a connectivity matrix\", a registration step must be inserted in between."
---

# DWI Processing (Preprocessing, Tractography, Connectome, Scalars, and Bundles)

Use MRtrix3 to go from BIDS raw DWI to structural connectivity matrices, tensor scalar maps, and specific fiber bundle quantification.

## Bundled scripts (scripts/)

This skill packages the commands from references into directly callable scripts. Prefer the scripts over typing commands one by one (the scripts already handle ordering, parameter validation, erroring out on missing values, BIDS naming, meta.json recording, and status.tsv). Each script documents its usage via `--help` or in its header.

| Script | Stage | Purpose |
|---|---|---|
| `prepare_pe_params.py` | 1 | Reads `PhaseEncodingDirection`/`TotalReadoutTime` from the BIDS JSON; **errors out on a missing phase-encoding direction instead of guessing** |
| `preprocess_dwi.sh` | 1 | Denoising -> Gibbs removal -> dwifslpreproc (topup/eddy) -> bias field -> brain mask + mean b0 (automatic branching on presence/absence of reverse phase encoding) |
| `estimate_fod.sh` | 2 | Automatically selects tournier+csd (single-shell) or dhollander+msmt_csd+mtnormalise (multi-shell) based on shell structure |
| `run_tractography.sh` | 2 | 5tt (ACT) -> transform to DWI (linear) -> iFOD2 tracking -> SIFT2; `--select N` is required |
| `build_connectome.sh` | 2 | tck2connectome (SIFT2-weighted, symmetric, zero diagonal) + empty-node QC |
| `dwi_scalars.sh` | 2 | Low-b shell -> dwi2tensor -> FA/MD/AD/RD (multi-shell data automatically uses only low b) |

The Python interpreter in the scripts is `$PYTHON` (default `python3`, standard library only); if the project's convention specifies a dedicated environment, point `PYTHON` at that environment's python executable. Bundle extraction is not packaged as a script, because the ROI scheme varies with the target bundle and must be confirmed case by case; do it manually with `tckedit` following `references/bundles.md`.

## Timing relative to cross-modal-registration (critical, read first)

This skill and `cross-modal-registration` are not a simple upstream/downstream pair but a **three-stage round trip**. Always follow this order; do not expect to finish in a single run:

1. **This skill, stage 1 - preprocessing**: from BIDS raw DWI, run denoising -> Gibbs removal -> topup -> eddy -> bias field correction, producing the preprocessed DWI and the **mean b0**.
2. **cross-modal-registration**: use the mean b0 from stage 1 for T1->DWI registration, propagate the `t1-t2-structural-processing` parcellation into DWI space, and produce `space-dwi_desc-<atlas>_dseg.nii.gz`. (Registration must use the preprocessed DWI - registering on uncorrected data would try to compensate for distortions that eddy/topup should have resolved.)
3. **This skill, stage 2 - tractography and connectivity**: use the preprocessed DWI for CSD, tractography, and scalar fitting; use the `space-dwi` parcellation propagated back by registration to build the connectivity matrix.

Data passes between skills via BIDS derivatives files (reading another skill's output data files is the normal data flow). If the user asks in one go to "process DWI to a connectivity matrix", explain that a registration step must be inserted in between, proceed through these three stages, and do not skip registration and use an unaligned parcellation.

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **The preprocessing step order must not be changed.** Denoising (dwidenoise) must come first, before any operation that alters the noise distribution (e.g., Gibbs removal, eddy interpolation); otherwise the noise-model assumptions of denoising are violated. See `references/preprocessing.md` for the full order; do not skip or reorder steps for convenience.
3. **Choose the model according to the data's shell structure; do not guess.** Single-shell and multi-shell data use different response function estimation and CSD (single-shell single-tissue vs multi-shell multi-tissue MSMT-CSD); tensor fitting (FA/MD) is only valid at low b-values, so multi-shell data must have the low-b shell extracted before fitting - never fit the tensor directly to all shells. When the data's b-value structure is unclear, probe and confirm it first; do not default to treating it as single-shell or multi-shell. See `references/tractography.md` and `references/scalar-metrics.md`.
4. **Probabilistic tractography results have inherent randomness; parameters must be recorded in full.** Each probabilistic tractography run gives slightly different results. You must record the streamline count, the tracking algorithm and all its parameters, SIFT/SIFT2 settings, and the random seed (if the tool supports it) in the log, so that results are interpretable and reproducibly described. Never report a connectivity matrix without recording the parameters that generated it.
5. **No release without passing QC.** QC is required after preprocessing (eddy QC, FOD plausibility), after tractography (streamline spatial distribution), and on the connectivity matrix (abnormal empty rows/outliers); anything that fails is not handed downstream or written to the official derivatives. See the QC points in each `references/*.md`.
6. **Choose the interpolation method for resampling by data type.**
<!-- CONVENTIONS:interpolation-methods:START -->
**The interpolation method is determined by the type of the data being resampled, independent of the target space (DWI/PET/fMRI/standard space).** The target space only affects which registration is used, not the interpolation method. Before resampling any data, first determine which category it belongs to:
- **Discrete label maps/parcellations, binary masks/ROIs** (e.g. `aparc+aseg`, propagated dseg, lesion masks, fiber bundle ROIs): use **nearest neighbor** (ANTs `NearestNeighbor` / FSL `nearestneighbour`). Linear/spline interpolation produces nonexistent intermediate label values at boundaries, destroying discreteness.
- **Continuous intensity images** (T1, mean b0, mean BOLD, etc.): use **linear or spline** (`Linear`/`BSpline` / `trilinear`/`spline`); do not use nearest neighbor (it produces staircase artifacts).
- **Tissue probability maps** (GM/WM/CSF probabilities): use linear/spline, and **renormalize after resampling** so the class probabilities sum to 1.
- **PET quantitative maps** (SUVR, etc.): use **linear**, to avoid BSpline overshoot affecting quantification.
Neither tool's default interpolation is nearest neighbor, so it **must be specified explicitly**; do not rely on defaults. Deliberately using "linear + threshold" on a binary mask to smooth its boundary for downstream needs is an analysis choice requiring user confirmation, not default behavior, and must be noted in the log.
<!-- CONVENTIONS:interpolation-methods:END -->
   Specific applications in this skill: the 5tt image (continuous probabilities) is registered to DWI space with linear interpolation; FA/MD (continuous) use linear/spline if they need to go to standard space; fiber bundle ROIs (discrete) use nearest neighbor. See the corresponding `references/*.md` for details.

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
mrconvert -version      # MRtrix3
dwifslpreproc           # MRtrix3 wrapper; calls FSL topup/eddy underneath
flirt -version          # FSL (required by eddy/topup)
```

Confirm the upstream input: BIDS DWI produced by `dicom-to-nifti` (`dwi.nii.gz` + `.bval`/`.bvec` + `.json`, where the `.json` contains `PhaseEncodingDirection` and `TotalReadoutTime` - both required by topup/eddy; if missing, ask or mark as missing per core principle 1, do not guess). If reverse phase-encoding b0s were acquired (`dir-<label>` naming), also confirm they are usable for topup.

**Multithreading**: MRtrix3 commands generally support `-nthreads <N>` to set the thread count (dwidenoise, dwi2fod, tckgen, tcksift2, etc.; tckgen tracking is the most time-consuming and benefits most from parallelism). FSL eddy supports multithreading (`OMP_NUM_THREADS`) and a GPU version (`eddy_cuda`, which can give a large speed-up if a GPU is available). The options actually available and whether a GPU can be used are determined by each tool's local `--help` and the environment (confirm per the "Tool availability and local documentation" principle, not from memory). For the trade-off between per-job thread count and number of subjects run in parallel in batch mode, see `batch-queue-management`.

## Standard workflow

### Stage 1: Preprocessing

Denoising -> Gibbs removal -> topup (when reverse phase encoding is available) -> eddy -> bias field correction -> mean b0 generation. Run it all in one step with `scripts/preprocess_dwi.sh` (internally it uses `prepare_pe_params.py` to obtain PE direction/readout time, and depending on whether a reverse phase-encoding b0 is available it automatically takes the topup branch or the eddy-only branch with a warning); see `references/preprocessing.md` for detailed commands, order, and QC. Produces the preprocessed DWI and mean b0 for registration.

```bash
scripts/preprocess_dwi.sh <raw_dwi.nii.gz> <deriv_root> <sub-label> [--rpe-b0 <b0>] [--nthreads N]
```

### (Interleaved) cross-modal-registration

`cross-modal-registration` performs T1->DWI registration and parcellation propagation using the mean b0 (see the "Timing" section). This skill pauses here and resumes once it has produced `space-dwi_desc-<atlas>_dseg.nii.gz`.

### Stage 2: CSD, tractography, connectivity, scalars, bundles

1. **Response function + CSD**: `scripts/estimate_fod.sh <preproc_dwi> <mask> <outdir> <prefix>` automatically selects the algorithm based on shell structure to estimate the FOD. See `references/tractography.md`.
2. **Fiber tracking**: `scripts/run_tractography.sh --fod <wmfod.mif> --ref <meanb0> --select <N> --aparc <aparc+aseg> --transform <T1->DWI affine> --outdir <d> --prefix <sub>` - iFOD2+ACT+SIFT2; the 5tt is generated from T1/FreeSurfer and aligned to DWI space with the registration transform (linear interpolation); `--select` is required. See `references/tractography.md`.
3. **Connectivity matrix**: `scripts/build_connectome.sh --tck <tracks> --weights <sift2> --dseg <space-dwi_desc-<atlas>_dseg> --out <connectome.tsv>` - SIFT2-weighted, symmetric, zero diagonal, with empty-node QC. See `references/connectome.md`.
4. **Tensor scalar maps**: `scripts/dwi_scalars.sh <preproc_dwi> <mask> <outdir> <prefix>` - fits the tensor on the low-b shell to get FA/MD/AD/RD (multi-shell data automatically uses low b). See `references/scalar-metrics.md`.
5. **Specific fiber bundles**: extract from the whole-brain tractogram with ROIs or automatic segmentation, then do along-tract quantification (confirm the ROI scheme case by case; do it manually with `tckedit`). See `references/bundles.md`.

### Run log and resume

Maintain `<BIDS root>/derivatives/dwi-processing/sourcedata/dwi_status.tsv`, in the same format as the preceding skills (`status`: `in_progress`/`done`/`needs_review`/`failed`), distinguishing stages (preprocessing/tractography/connectivity). Checkpoint resume works as in the preceding skills: skip done, clean up and rerun in_progress, never silently skip failed/needs_review. Record the key tractography parameters (streamline count, SIFT2 settings, etc., core principle 4) as well. Cross-subject scheduling belongs to `batch-queue-management`.

## Outputs (BIDS Derivatives)

Placed in `derivatives/dwi-processing/`:

```
<BIDS root>/derivatives/dwi-processing/
├── dataset_description.json
├── sourcedata/dwi_status.tsv
└── sub-<label>/[ses-<label>/]dwi/
    sub-..._desc-preproc_dwi.nii.gz (+ .bval/.bvec/.json)   <- preprocessed DWI
    sub-..._desc-brain_mask.nii.gz
    sub-..._space-dwi_desc-meanb0_dwi.nii.gz                <- mean b0 (for registration)
    sub-..._model-tensor_param-FA_dwimap.nii.gz             <- FA (MD/AD/RD analogous)
    sub-..._desc-<atlas>_connectome.tsv                     <- connectivity matrix
    sub-..._desc-<atlas>_meta.json                          <- tractography/SIFT2 parameter record
    sub-..._desc-<bundle>_tractography.tck                  <- specific fiber bundle (if needed)
```

- The preprocessed DWI and mean b0 are inputs to registration and subsequent analysis; keep `sub-`/`ses-` naming consistent with upstream.
- The connectivity matrix's `desc-<atlas>` matches the atlas label used for propagation by `cross-modal-registration`, for easy correspondence.
- Every connectivity matrix comes with a `meta.json` recording its generation parameters (core principle 4).
- Only results that pass QC are written; failures are marked in `dwi_status.tsv`.

## Handoff to downstream skills

- `neuroimaging-methods-text` reads `meta.json` and `dwi_status.tsv` to generate the methods description (preprocessing steps, tractography parameters, atlas, etc.), so parameter records must be complete and accurate.
- Connectivity matrices and scalar maps are for the user's subsequent statistical analysis; this skill does not do group-level statistics (that belongs to the analysis layer and is outside this skill's scope).

## After completion

<!-- CONVENTIONS:methods-text-prompt:START -->
After a processing step completes successfully (especially once a skill's main outputs have been generated and passed QC), proactively **ask the user** whether to generate or update the paper methods description for the step just completed -- because this skill suite has recorded `meta.json` (parameters) and `*_status.tsv` (status/samples) at every step, which are exactly the data sources for methods text, and generating it while the data are fresh and the context is clear is most accurate. This is a **question**, not automatic generation: only after the user answers yes is it handled by the `neuroimaging-methods-text` skill; if the user does not need it, skip it -- do not generate it unilaterally, and do not ask repeatedly. The methods text generation logic is not implemented in this step's skill; it only asks the question.
<!-- CONVENTIONS:methods-text-prompt:END -->

## Troubleshooting

- Obvious distortion remains after eddy: check whether reverse phase-encoding data was used for topup; BBR registration cannot substitute for field correction (see the relevant notes in `cross-modal-registration`).
- Many spurious FOD peaks in gray matter/CSF: usually due to poor response function estimation or not using multi-tissue CSD; see `references/tractography.md`.
- Many empty rows in the connectivity matrix: usually the parcellation is not aligned with DWI space (a registration problem) or the parcellation labels do not match the node definition; go back to the registration step and check.
- FA values abnormally high/low overall: check whether the tensor was mistakenly fitted on all shells of multi-shell data; see `references/scalar-metrics.md`.
