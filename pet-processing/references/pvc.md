# Partial volume correction (PVC)

PVC is an **optional** analysis step: off by default, decided by the user after assessment (SKILL.md core principle 4).

## Why it may be needed
PET spatial resolution is low (full width at half maximum typically 4–8mm), so a single voxel often mixes signal from several tissues (partial volume effect). Consequences:
- SUVR in small ROIs (e.g. hippocampal subfields, small nuclei) is diluted or contaminated by neighboring tissue.
- Uptake in thin structures (the cortical gray matter ribbon) is underestimated, especially cortical signal in tau imaging.
- In atrophic brains (aging, neurodegeneration) the gray matter is thinner and the partial volume effect is stronger, which may be confounded with true pathological signal.

## Why it is not done by default
- PVC relies on accurate tissue segmentation and point spread function (PSF) estimation; when either is in error, PVC amplifies rather than reduces the error.
- Different PVC methods (Müller-Gärtner, GTM/geometric transfer matrix, RBV, etc.) have different assumptions and use cases, and their results are not fully comparable.
- In some research fields the convention is to report uncorrected SUVR; whether PVC is applied affects comparability with the literature.

It is therefore an analysis choice that the user must make based on their study protocol and data, not a pipeline default.

## How to assess whether it is needed
Explain to the user and decide together:
- Whether the target ROIs are small, or are thin cortical structures (especially relevant for tau cortical analyses).
- Whether subjects have marked brain atrophy.
- Whether this research field/the literature to be compared against applies PVC.
If it is to be done, choose a method and **use the same method consistently across the entire dataset** (using different PVC for different subjects breaks comparability).

## Implementation (if enabled)
Commonly done with the PETPVC toolkit, with inputs: PET, tissue segmentation (the segmentation from `t1-t2-structural-processing`, registered into PET space), and PSF parameters:
- The PSF (scanner resolution) must be filled in according to the actual scanner; do not guess (core principle 1).
- Tissue segmentations used for PVC are probabilistic/discrete maps; the interpolation method used to resample them into PET space follows the interpolation convention (nearest neighbor for discrete maps, linear for probabilistic maps followed by renormalization).
- After PVC, normalize by the reference region to obtain SUVR.

## Recording
Whether PVC was applied, which method, and the PSF parameters are all recorded in `meta.json` and `pet_status.tsv`—whether PVC was applied is a mandatory item in the methods description and also affects interpretation of the results; never omit it.
