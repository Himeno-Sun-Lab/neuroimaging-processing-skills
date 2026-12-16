# Handling lesions and malformations of cortical development

FreeSurfer's atlas priors are built from healthy brains. When it encounters lesions (tumors, stroke lesions, white matter hyperintensities) or malformations of cortical development (polymicrogyria, gray matter heterotopia, focal cortical dysplasia, etc.), it force-fits the unrecognized abnormal tissue to the closest normal label, or the cortical reconstruction fails in that region. These errors **raise no error messages** and must be actively found through QC.

## Common failure modes

- **Lesion misclassified**: a tumor/stroke lesion is labeled by aseg as some normal subcortical structure or white matter, with both volume and location wrong.
- **Cortical surface runs off**: the pial/white surface deviates from the true gray/white boundary in the lesion or malformation region, possibly collapsing into the lesion or bulging outside the brain.
- **White matter segmentation includes the lesion**: wm.mgz mistakes the lesion for white matter or vice versa, shifting the subsequent surface reconstruction as a whole.
- **Topology correction fails**: malformed regions (e.g. the abnormal gyral folding of polymicrogyria) violate the cortical topology assumed by FreeSurfer; topology correction may forcibly "smooth out" real abnormal structure, or introduce errors elsewhere.
- **Global deformation from mass effect**: a large lesion pushes surrounding structures; even if the lesion region itself is excluded, the segmentation of neighboring regions may be inaccurate due to anatomical displacement.

## Remedies (by fixability)

### Cases fixable by manual editing
- **control points**: when white matter is under-segmented due to intensity inhomogeneity (surface dents inward), add control points in the missed white matter and rerun `-autorecon2-cp` and subsequent stages.
- **wm.mgz edits**: manually add or remove misclassified white matter voxels and rerun the corresponding stages.
- **brainmask edits**: when brain extraction cuts off brain tissue next to a lesion or retains non-brain tissue, edit the brainmask and rerun.
- After editing, **QC must be redone** to confirm the fix introduced no new problems.

### Cases not reliably fixable
When the anatomy in the lesion/malformation region is so severely disrupted that manual editing cannot recover a trustworthy parcellation:
- **Do not force it to output a parcellation that "looks complete"** -- that would make downstream treat wrong ROIs as normal.
- Per SKILL.md core principle 3, **flag the region (or the whole subject) as unreliable**, record it in `recon_status.tsv`, and note it in the notes column of `_dseg.tsv`.
- Inform the user which ROIs are untrustworthy so they can exclude or handle them separately in downstream analyses.

## T2/FLAIR assistance (lesion data, two levels)

The default T1-only workflow for lesion data is most prone to silent errors in lesion regions, and most lesions (WMH, edema, demyelination, gliosis) are much clearer on FLAIR/T2 than on T1. When a matching T2/FLAIR is available, it assists at two levels:

### Level 1: recon-all T2/FLAIR pial refinement (special considerations for lesions)
T2/FLAIR pial refinement is already a routine step (see SKILL.md Step 1); here we only highlight additional points for the lesion scenario:
- Lesion/edema regions are exactly where T1-only is most likely to make the pial surface bulge or run off; refinement yields the most benefit there, so it should especially be enabled for lesion data (when a usable T2/FLAIR exists).
- However, the abnormally high/low signal of the lesion itself on T2/FLAIR can also mislead refinement -- the algorithm may take the lesion boundary for the pial boundary. So after enabling refinement on lesion data, QC must specifically check whether the pial surface in the lesion region is reasonable, rather than looking only at the overall picture.
- If refinement makes the lesion region worse, fall back to T1-only and flag that region as unreliable as described below.

### Level 2: lesion mask delineation and localization
FLAIR/T2 is the base image for lesion delineation. It serves two purposes: localizing regions that need focused checking during QC; and providing downstream with a lesion ROI that can be excluded (e.g. removing lesioned regions from connectivity analysis).
- **Choice of base image for delineation**: FLAIR gives the best contrast for white matter lesions; for some lesions (e.g. lesions near CSF, where FLAIR's CSF suppression may have a knock-on effect) T2 may be clearer -- choose per case; when both are available, choose the one that shows the target lesion most clearly.
- **Spatial consistency between mask and parcellation**: lesion delineation is often done in FLAIR/T2 native space, but to use it for flagging T1-space parcels, the mask must be registered/resampled to the same native T1w space as the parcellation. **The mask is (binary) discrete data; resample with nearest neighbor** (same reasoning as for parcellations, see SKILL.md core principle 4). The registration itself (T2/FLAIR->T1, same-subject rigid) can reuse or follow the approach of `cross-modal-registration`, but this skill only needs to ensure the delivered mask is in the same space as the parcellation and can be overlaid.
- **Naming and delivery**: the lesion mask is delivered together with the parcellation, suggested name `sub-..._desc-lesion_mask.nii.gz`, and linked in `recon_status.tsv` and in the notes of the relevant `_dseg.tsv`, so downstream knows which ROIs overlap with the lesion.

### No lesion filling
This skill **does not** do lesion filling (replacing the lesion region with normal white matter intensity before running recon-all). Filling alters the raw data, can introduce spurious structure if misused, and its suitability varies greatly by lesion type -- if it is genuinely needed in the future, it is an analysis choice requiring dedicated evaluation and user confirmation, and is not part of this skill's default workflow. The current strategy is: use refinement to improve what can be improved, use the mask to localize and flag what cannot, and do not alter raw voxel intensities.

## Relationship with downstream
Abnormal-anatomy flags must be carried all the way downstream: when `cross-modal-registration` propagates ROIs, it has no way of knowing that an ROI was already unreliable at the structural stage, unless this skill explicitly flags it and passes it on via `recon_status.tsv` / `_dseg.tsv` notes. If this information chain breaks, wrong ROIs in lesion regions will silently enter the quantitative results of DWI connectivity, PET uptake, and fMRI activity.
