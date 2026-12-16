# T1 → DWI space registration

## Prerequisites
DWI data must already have undergone eddy-current and field correction (topup/eddy, see the relevant steps in `dwi-processing` or `dicom-to-nifti`); otherwise residual EPI susceptibility distortion will be mistaken for deformation that registration should compensate, causing boundary-based registration to "overfit" the distortion rather than true anatomical differences. If unsure whether correction has been done, confirm with the user; do not assume it has been corrected and start registering.

## Choosing the reference volume
Do not use the raw multi-direction DWI directly as registration input; use a representative single volume:
- Prefer b0 (volumes with `bval` 0); if there are multiple b0s, average them first (`fslmaths` or `mrmath mean`) to use as the registration reference.
- b0 has low tissue contrast and blurry boundaries, which is why boundary-based registration (BBR) is better suited here than pure intensity-based registration - BBR uses the white-matter surface segmented from T1 to find the transform that best matches the gray/white boundary in b0, rather than directly comparing voxel intensities.

## Example command (FSL epi_reg)

```bash
epi_reg --epi=<mean_b0> --t1=<original T1> --t1brain=<skull-stripped T1> \
        --out=<output prefix, T1 to b0 space>
```

`epi_reg` internally uses FreeSurfer or FSL white-matter segmentation for BBR, so it depends on `t1-t2-structural-processing` having produced a reliable white-matter segmentation. If that skill uses FreeSurfer, you can also use FreeSurfer's own `bbregister` directly:

```bash
bbregister --s <FreeSurfer subject id> --mov <mean_b0> \
           --reg <output .dat or .lta> --dti
```

`bbregister`'s `--dti` option is adapted for DWI contrast and is usually more stable than the generic `epi_reg`. Choose one of the two, preferring the same tool ecosystem as `t1-t2-structural-processing` (if that skill uses FreeSurfer, use the FreeSurfer toolchain here too, to avoid coordinate-system/orientation errors when converting between tools).

## Propagating ROIs to DWI space

Parcellation maps are discrete label data, so interpolation is always nearest neighbour; if T1 or other continuous intensity maps also need to be resampled to DWI space for QC overlays, the interpolation method differs - see `references/interpolation.md` for the full table, not repeated here.

```bash
# Using the obtained transform (T1→DWI), resample the parcellation with nearest neighbour
antsApplyTransforms -d 3 -i <T1-space parcellation.nii.gz> -r <mean_b0 reference image> \
  -o <output_space-dwi_desc-<atlas>_dseg.nii.gz> \
  -t <T1-to-DWI transform file> --interpolation NearestNeighbor
```

If the transform came from FSL (`.mat`), use `flirt -applyxfm -interp nearestneighbour` or first convert it to an ANTs-readable format. Either is fine, but keep it consistent across the whole pipeline; do not mix transform formats produced by different tools without explicit conversion.

## QC points
- Overlay b0 with the propagated white-matter/cortical parcellation and check whether the boundaries of landmark structures such as the corpus callosum and lateral ventricles match.
- DWI resolution is usually lower than T1; check whether small ROIs (e.g. hippocampal subfields) are lost or badly distorted after propagation because the voxels are too large - in that case quantitative results for small ROIs must be interpreted with caution. This is a limitation to consider in the `dwi-processing` analysis stage; this skill only needs to record it truthfully in the QC record.

## Common pitfalls
- Missing or wrongly oriented bval/bvec affects this step indirectly: if even b0 cannot be identified correctly (bval parsing error), the registration reference volume itself is wrong. If you suspect this, go back to the `dicom-to-nifti` skill and recheck whether bval/bvec extraction in the DICOM→NIfTI stage was correct (that skill has dedicated instructions for diffusion gradient extraction); fix upstream, then come back to register.
- Multi-session data: register each session's DWI separately; do not apply one session's transform to another session, even for the same patient.
