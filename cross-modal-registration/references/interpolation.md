# Interpolation method reference

**Core principle: the interpolation method is determined by the type of data being resampled, independent of the target space (DWI/PET/fMRI/standard space).** The target space only affects which kind of registration is used (rigid/BBR/nonlinear, see the "Tool assignment" table in SKILL.md), not the choice of interpolation method. The table below lists the correct interpolation method for each data type and applies to any target space.

## Reference table

| Data type | Typical examples | Correct interpolation | ANTs parameter | FSL parameter | Consequence of wrong interpolation |
|---|---|---|---|---|---|
| Discrete label map | Parcellation, segmentation maps (`aparc+aseg`, propagated ROI masks) | Nearest Neighbor | `--interpolation NearestNeighbor` | `-interp nearestneighbour` | Non-existent intermediate label values appear at boundaries, breaking the ROI definitions |
| Binary mask | Brain tissue mask, 0/1 mask of a single ROI | Nearest neighbour (default); see "Binary mask special case" below | `NearestNeighbor`; `MultiLabel` can be used for multi-label cases | `nearestneighbour` | Non-binary intermediate values such as 0.3, 0.7 appear at boundaries, requiring an extra binarization step |
| Continuous intensity map | Original T1, mean b0, mean BOLD (for QC overlays or as direct analysis input) | Linear (trilinear) or cubic spline BSpline | `Linear` or `BSpline` | `trilinear` or `spline` | Nearest neighbour produces staircase artifacts; intensity continuity is broken, affecting both visual and quantitative results |
| Tissue probability map | Gray matter/white matter/CSF probability maps | Linear or BSpline, **renormalize after resampling** (so the class probabilities in each voxel sum to 1) | `Linear`/`BSpline` + post-hoc normalization | `trilinear`/`spline` + post-hoc normalization | Without normalization, probabilities do not sum to 1, and downstream probability-based segmentation/PVC computations go wrong |
| PET quantitative map | Computed SUVR maps (continuous but quantitative results, not raw intensity) | Linear, avoid BSpline | `Linear` | `trilinear` | BSpline overshoot produces values beyond the actual range at boundaries, affecting quantitative accuracy |
| The deformation field itself (displacement field) | ANTs warp field | Handled automatically by the registration tool; usually no need to specify interpolation manually | Not applicable (the warp field is not a "resampling target"; it is the transform itself) | Same as left | Not applicable |

## Binary mask special case

A binary mask of a single ROI (e.g. a 0/1 mask extracting only the "left hippocampus") should in theory use nearest neighbour just like a discrete label map. However, if downstream analysis needs **smooth ROI boundaries** (e.g. for volume rendering or certain statistical methods requiring continuous boundaries), linear interpolation plus a threshold (e.g. >0.5 counts the voxel as belonging to the ROI) is sometimes used deliberately to obtain smoother boundaries, at the cost of introducing one interpolation + binarization, which shifts boundary positions at the sub-voxel level.

**Whether this is acceptable is an analysis choice, not a default this skill can decide for the user** - per SKILL.md core principle 1 (an extension of the missing-parameter principle), if neither the downstream skill nor the user explicitly asks for smooth boundaries, use nearest neighbour by default; when smooth boundaries are needed, confirm with the user that this trade-off is acceptable, and state in the log/output notes that "linear interpolation + threshold" was used instead of standard nearest neighbour.

## ANTs MultiLabel interpolation for multi-label maps (optional, for reference)

ANTs offers the `--interpolation MultiLabel` option, which Gaussian-smooths each label value separately and then takes the most probable label at each voxel; compared with plain nearest neighbour it produces fewer jagged edges at label boundaries and no illegal intermediate values. Whether to use it is a fine-tuning matter, not a requirement - the default nearest neighbour already satisfies the correctness requirement of "no illegal values", and `MultiLabel` is a nice-to-have boundary-smoothing option whose effect varies with the data. Before using it, first get nearest neighbour working and passing QC; only then, if time permits, compare whether `MultiLabel` brings a clear improvement. Do not default to the more complex option from the start.

## Checklist (go through it before resampling any data)

1. Is this a discrete label map, a binary mask, a continuous intensity map, or a probability map? - This determines the interpolation method, independent of the target space.
2. Are the parameter names correct for the tool in use (ANTs/FSL)? Neither tool defaults to nearest neighbour; **it must be specified explicitly** - do not rely on tool defaults.
3. Is it a probability map? - Does it need normalization after resampling?
4. Is linear + threshold being used deliberately to smooth the boundaries of discrete data? - This is an analysis choice requiring user confirmation, not default behaviour.
