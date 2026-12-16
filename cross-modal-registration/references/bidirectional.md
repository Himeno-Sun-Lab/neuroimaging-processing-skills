# Bidirectional transforms and cross-space data flow

This skill supports bidirectional data flow between subject native space (where DWI/PET tracking and quantification live) and MNI standard space (where fMRI and standard atlases live). The core idea: registration transforms are invertible; save and provide both directions in a standard way so data can be moved as needed.

## Transforms are invertible: compute once, get both directions

A single registration yields both the forward and the inverse transform; there is no need to compute twice:
- **ANTs** (nonlinear, e.g. T1↔MNI): the composite transform output by `antsRegistrationSyN.sh` itself contains both the forward warp and the inverse warp. With `antsApplyTransforms`, choose the direction as needed; `[warp,1]` means use the inverse. Saving the `.h5` composite transform covers both directions.
- **FSL** (linear, e.g. T1↔DWI/PET): obtain the inverse `.mat` from the forward `.mat` with `convert_xfm -inverse`. Save both, distinguishing them by `from-A_to-B` and `from-B_to-A` naming.

Per the contract (registration-derivatives-contract), the DWI/PET-to-T1 and T1-to-MNI transforms must all be saved in both directions.

## fMRI transforms are reused from fMRIPrep, not recomputed

During preprocessing, fMRIPrep has already computed and saved high-quality BOLD↔T1w and T1w↔MNI152NLin2009cAsym transforms (in the fMRIPrep derivatives, also named `from-*_to-*_mode-image_xfm`). This skill:
- **Does not rerun T1→BOLD registration for fMRI** - recomputing is wasteful and may be inconsistent with the transforms fMRIPrep used internally, causing the fMRI preprocessing results and later cross-modal data movement to use two different alignments.
- Instead records/references the paths of the fMRIPrep transforms and incorporates them into cross-space data flow.
- Only when a parcellation is needed in BOLD native space (subject-space functional connectivity) does it propagate the parcellation into BOLD space with fMRIPrep's MNI→BOLD or T1→BOLD transform; parcellations are discrete labels, so use nearest neighbour (see the interpolation convention).

Reading fMRIPrep's transforms means reading its output data files; this is normal data flow (not reading another skill's documentation).

## Composite transforms for cross-space movement

To move data from one space to another, compose the transforms along the path into **a single** resampling (repeated resampling accumulates interpolation error; see core principle 5 of this skill and the interpolation convention).

### Subject space → MNI (e.g. moving DWI FA or PET SUVR to MNI for comparison with fMRI)
Path: modality native space → T1w → MNI. Compose `from-<modality>_to-T1w` with `from-T1w_to-MNI`, supplying both transforms in one `antsApplyTransforms` call:
```bash
antsApplyTransforms -d 3 -i <subject-space map, e.g. FA.nii.gz> -r <MNI template> \
  -o <space-MNI_...nii.gz> \
  -t <warp.h5 of from-T1w_to-MNI> \
  -t <from-modality_to-T1w transform> \
  --interpolation <by data type: Linear for continuous maps such as FA>
```
(ANTs applies transforms right to left: modality→T1 first, then T1→MNI. Before running, verify the order with a test ROI at a known location; see `atlas-selection.md`.)

### MNI → subject space (e.g. moving MNI-defined fMRI results/atlases to DWI or PET space)
Compose in the reverse direction: `from-MNI_to-T1w` (the inverse of T1↔MNI) followed by `from-T1w_to-<modality>`. Interpolation by data type: nearest neighbour for atlases/parcellations, linear for continuous quantities such as statistical maps.

### Comparing fMRI with subject-space modalities
- To compare in MNI: move DWI/PET results to MNI via "subject → MNI" above and compare directly with the MNI-space BOLD/connectivity results output by fMRIPrep.
- To compare in subject space: move the fMRI MNI-space results to the target modality's native space via "MNI → subject space".
Choose the direction according to the analysis; this skill supports both (transforms are available in both directions).

## QC
- Verify the transform in each direction: use test points/ROIs at known anatomical locations to confirm they land correctly after movement, to guard against reversed directions (a reversed direction usually causes global misalignment or mirroring, detectable at QC).
- After composing transforms, check that the result image aligns with the target-space reference image.
- Before reusing fMRIPrep transforms, confirm that its preprocessing itself passed QC (fMRIPrep's glass-box report); do not bring bad registrations into cross-modal data flow.
