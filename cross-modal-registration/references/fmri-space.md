# fMRI (BOLD) space: reuse fMRIPrep transforms

**This skill does not perform T1→BOLD registration itself** - fMRI goes through fMRIPrep, whose preprocessing has already computed with BBR and saved high-quality BOLD↔T1w and T1w↔MNI transforms. Recomputing is wasteful and may be inconsistent with fMRIPrep's internal alignment. This file explains how to reuse these transforms, not how to register yourself. See `bidirectional.md` for details.

## Transforms provided by fMRIPrep
In fMRIPrep's derivatives, each subject has:
- `from-<BOLD reference>_to-T1w_mode-image_xfm.txt` (and its inverse)
- `from-T1w_to-MNI152NLin2009cAsym_mode-image_xfm.h5` (includes the inverse)
- Preprocessed BOLD is usually already output in MNI152NLin2009cAsym space (`space-MNI152NLin2009cAsym_..._bold.nii.gz`).

Reading these means reading fMRIPrep's output data files; this is normal data flow.

## Choosing the space for functional connectivity
- **MNI space (most common)**: do functional connectivity directly on the MNI-space BOLD output by fMRIPrep, using a standard atlas defined in MNI space (e.g. Schaefer); **no parcellation propagation by this skill is needed** - atlas and data are already both in MNI.
- **Subject BOLD space**: to do functional connectivity in BOLD native space, use fMRIPrep's `MNI→BOLD` or `T1→BOLD` inverse transform to propagate the atlas/parcellation into BOLD space. Parcellations are discrete labels; use nearest neighbour (interpolation convention).

## Resting-state vs task
Spatial handling does not distinguish resting-state from task; both are BOLD output by fMRIPrep. Differences in analysis path (functional connectivity vs event modelling) belong to `fmri-processing` and are unrelated to space/registration.

## Cross-modal comparison
When comparing fMRI results with DWI/PET, move data between subject space and MNI via bidirectional transforms; see `bidirectional.md`.

## QC
Before reusing fMRIPrep transforms, confirm that fMRIPrep's own registration QC passed (BOLD-T1 alignment and T1-MNI registration figures in its glass-box report). Do not bring bad fMRIPrep registrations into cross-modal data flow.
