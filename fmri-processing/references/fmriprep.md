# fMRIPrep Preprocessing

## Running
fMRIPrep runs via a container, consumes a BIDS dataset, and outputs BIDS derivatives:
```bash
fmriprep <BIDS root> <derivatives/fmriprep> participant \
  --participant-label <sub label> \
  --output-spaces MNI152NLin2009cAsym \
  --fs-subjects-dir <FreeSurfer results directory reused from t1-t2-structural-processing> \
  --skip-bids-validation
```
- `--output-spaces MNI152NLin2009cAsym`: the standard space for functional connectivity. Add `T1w` if individual space is also needed.
- `--fs-subjects-dir`: reuse the FreeSurfer already run by `t1-t2-structural-processing`, avoiding a duplicate multi-hour recon-all. Confirm its segmentation QC has passed before reusing it.
- Always record the version (fMRIPrep results vary across versions; it must be stated in the methods).

## Outputs (key items)
- Preprocessed BOLD: `space-MNI152NLin2009cAsym_desc-preproc_bold.nii.gz`.
- Confound-regressor table: `desc-confounds_timeseries.tsv` (contains motion parameters, aCompCor components, FD, DVARS, etc.), used for denoising.
- Transforms: `from-*_to-*_mode-image_xfm` (BOLD↔T1↔MNI), reused for cross-modal data movement (not recomputed).
- Visual report: one HTML per subject, for glass-box QC.

## Glass-box QC (check the report for each subject)
fMRIPrep generates visualizations after each step; they must be checked manually. Never let a subject pass just because "it ran without errors" (SKILL.md core principle 5):
- **Registration**: whether BOLD-T1 alignment and T1-MNI registration are accurate (the report has overlay animations/static images).
- **Brain extraction/mask**: whether it is complete, with no missing brain tissue or residual non-brain.
- **Motion**: FD curve, DVARS; assess the overall head-motion level (a priority for patient data).
- Record QC results in `fmri_status.tsv`; failing subjects are flagged and do not enter the connectivity analysis.

## Missing parameters
fMRIPrep relies on `RepetitionTime`, `SliceTiming`, phase-encoding/fieldmap information, etc. in the BIDS sidecar. When missing, follow core principle 1: go back to the `dicom-to-nifti` stage and check whether they can be filled in (with values that can actually be looked up); if not found, ask the user or flag them as missing, never guess (a wrong TR/SliceTiming makes preprocessing go silently wrong).

## Multiple sessions / multiple runs
Each session and each run is processed separately by fMRIPrep according to the BIDS structure; both resting-state and task runs can be preprocessed. The main connectivity analysis uses resting-state runs (see `connectivity.md`).
