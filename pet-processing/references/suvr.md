# SUVR quantification and reference region selection

SUVR (Standardized Uptake Value Ratio) = mean uptake in the target region ÷ mean uptake in the reference region. The choice of reference region directly determines every SUVR value and is the most critical step.

## Choose the reference region by tracer (do not hard-code)

The reference region should be a region with **low specific uptake for that tracer, usable as the denominator baseline**, and it differs by tracer. Common options (for confirmation, not defaults):

- **amyloid (PIB / AV45 florbetapir, etc.)**: commonly **cerebellar gray matter**. Some studies use the whole cerebellum or the pons.
- **tau (AV1451 flortaucipir, etc.)**: commonly **cerebellar gray matter** or **pons**; some studies use **cerebellar white matter** or an inferior-cerebellum-masked reference. Reference regions for tau are more contested and have more variants than for amyloid, so confirm against the user's study protocol in particular.

**Choose according to the data's `trc-` label and the user's specification** (SKILL.md core principle 2). If the user has not specified one, list the common reference regions for that tracer and ask them to confirm; do not decide for them. Record the chosen reference region in `meta.json`—SUVR comparisons across studies require the same reference region, and the methods description must state it.

## Taking the reference and target regions from the propagated parcellation

Both the reference region and the target regions are extracted by label from `space-pet_desc-<atlas>_dseg.nii.gz` propagated by `cross-modal-registration`:
- Confirm that the parcellation labels for the chosen reference region are correct (e.g. the labels for cerebellar gray matter in aseg/aparc+aseg).
- Reference region ROI quality directly affects the results: during QC, confirm that the reference region mask really lies within the intended tissue and does not include adjacent white matter, CSF or venous sinuses (these skew the denominator).
- Use target regions as-is; do not adjust boundaries (core principle 5).

## Computation

```
For each target region i:
  SUVR_i = mean(PET[parcellation==label_i]) / mean(PET[parcellation==reference_label])
```
Voxel-wise SUVR image = whole PET image ÷ mean reference region uptake, for visualization and voxel-wise analysis.

## QC
- Whether the mean reference region uptake is within the expected range for the tracer (abnormally low/high suggests a reference region delineation or registration problem).
- Whether regional SUVRs are physiologically plausible (e.g. whether the pattern of elevated cortical SUVR in amyloid-positive subjects matches the expected distribution).
- SUVR in lesioned regions (flagged by `t1-t2-structural-processing`) is marked as unreliable.
- **Plausible values do not mean the spatial distribution is correct**: also use `scripts/plot_suvr_overlay.py` to generate a multi-slice image of SUVR overlaid on T1 for visual inspection—problems such as registration offsets or a reference region delineation that includes adjacent tissue may not be caught by numeric QC, but are usually obvious at a glance on the image. See SKILL.md "Stage 2" step 5 for how to generate it.

## Outputs
Per-region SUVR is saved as `sub-..._trc-<tracer>_desc-<atlas>_suvr.tsv`; the reference region choice and computation method are recorded in `meta.json`.
