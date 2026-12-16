# Specific Fiber Bundle Reconstruction and Quantification

Extract specific fiber bundles (e.g., corticospinal tract, arcuate fasciculus, corpus callosum) from the whole-brain tractogram and perform along-tract quantification.

## Extraction methods (two kinds)

### ROI-based extraction
Use include/exclude/waypoint ROIs to filter the target bundle out of the whole-brain tractogram:
```bash
tckedit <whole_brain.tck> <bundle.tck> \
  -include <ROI1> -include <ROI2> -exclude <exclusion region>
```
- ROIs can come from the propagated parcellation (specific labels of `space-dwi_desc-<atlas>_dseg`), or from manually/atlas-defined waypoints.
- ROIs are discrete masks; if they must be brought in from another space, resample with nearest neighbor (same as for the parcellation; only continuous images use linear).
- This method depends on a correct definition of the target bundle's anatomical course; include/exclude choices need an anatomical justification and differ between bundles. Confirm the target bundle and ROI scheme with the user; do not apply one generic template.

### Automatic segmentation
If using an automatic fiber bundle segmentation tool (e.g., a deep-learning-based method), follow its workflow; the resulting bundles should still be visually confirmed with the QC below, since automatic segmentation may fail on abnormal anatomy/lesioned data.

## Along-tract quantification
Sample scalars (FA/MD, etc.) on the extracted bundle:
- Whole-bundle mean: mean FA/MD over the entire bundle; simple but loses along-tract spatial information.
- Along-tract profile: divide the bundle into segments by anatomical position to get the FA/MD profile along the bundle; more sensitive for localizing focal abnormalities.
Which one to use depends on the research question; confirm with the user.

## QC
- Whether the extracted bundle's morphology matches known anatomy (course, origin and termination).
- In lesioned/malformed data, the bundle may be interrupted or rerouted by the lesion; record this truthfully, and do not force a "completed" bundle that looks intact but is actually spurious.

## Outputs
`sub-..._desc-<bundle>_tractography.tck` and the corresponding scalar quantification results; record the bundle definition (ROI scheme) and the quantification method in `meta.json`.
