# T1 → PET space registration

## Registration type
T1 and PET show the same subject's anatomy, so in theory there is no deformation between them (unlike EPI, which has susceptibility distortion). Therefore use **rigid registration (6 DOF)**; affine or nonlinear registration is not needed. Forcing a higher-DOF registration may instead fit noise as "deformation" and introduce unnecessary error.

## Cost function
PET images reflect tracer uptake, and their intensity distribution is completely different from the T1 structural image (not the same kind of "contrast"). Ordinary intensity-difference cost functions (such as FLIRT's default correlation ratio) perform only moderately; prefer **mutual information**:

```bash
flirt -in <PET image> -ref <skull-stripped T1> -dof 6 -cost mutualinfo \
      -out <PET registered to T1 space, for QC viewing only> \
      -omat <T1-to-PET transform matrix.mat>
```

Note that the direction here is PET→T1 to help the mutual-information cost function converge (PET has low resolution and little structural information, so using the more information-rich T1 as the reference is usually more stable). After obtaining the transform matrix, use `-inverse` to get the T1→PET transform for propagating ROIs:

```bash
convert_xfm -omat <T1toPET.mat> -inverse <PETtoT1.mat>
```

## Propagating ROIs to PET space

Parcellation maps are discrete label data, so interpolation is always nearest neighbour; if PET quantitative maps (continuous data such as SUVR) need to be resampled to other spaces, the interpolation method differs - see `references/interpolation.md`, not repeated here.

```bash
flirt -in <T1-space parcellation.nii.gz> -ref <PET image> \
      -applyxfm -init <T1toPET.mat> -interp nearestneighbour \
      -out <output_space-pet_desc-<atlas>_dseg.nii.gz>
```

## PET resolution and partial volume effects
PET spatial resolution is far lower than T1/DWI/fMRI (typically several millimetres or coarser); propagated ROI boundaries will cross actual tissue boundaries, producing partial volume effects (a single voxel contains both gray-matter signal and signal from adjacent structures/CSF, diluting or contaminating SUVR).

**Scope of this skill**: perform the anatomical registration and ROI boundary propagation accurately; during QC, truthfully record whether propagated ROIs clearly cross boundary regions blurred by the low resolution. **Partial volume correction (PVC) itself is an analysis step of `pet-processing`** and is not handled in this skill - do not smooth or erode ROIs here on your own to make things "look more accurate"; that is an analysis choice, to be left to `pet-processing`, and the user must confirm which PVC method to adopt.

## Multi-tracer and multi-session scenarios
- If multiple tracers were acquired in the same session for the same subject (e.g. both tau and amyloid PET at the same follow-up visit), **register each tracer's PET separately** - even though the anatomy is the same, head position and PET scanner positioning may differ between the two scans, so one registration result cannot be applied to another tracer's PET.
- **Multi-tracer derivatives must use tracer-aware naming, or they overwrite each other**: each tracer lives in its own PET space; its T1→PET transform, inverse transform, propagated `space-pet_desc-<atlas>_dseg`, and intermediate work directory must all carry the `trc-<tracer>` entity in their filenames (e.g. `sub-..._trc-tau18FAV1451_from-T1w_to-pet_mode-image_xfm.txt`, `..._trc-tau18FAV1451_space-pet_desc-aparcaseg_dseg.nii.gz`), and work subdirectories are also isolated per tracer. Common pitfall: a script assumes "one PET per subject" and uses generic names without `trc-` for transforms/dseg - processing the second tracer then **silently overwrites** the first tracer's registration results. When batch scripts process multi-tracer subjects, always verify that output paths contain `trc-`.
- Longitudinal multi-session: PET at different time points of the same subject is registered independently to the T1 of the corresponding session (if each session has a T1); if some follow-up sessions have no T1, confirm with the user which T1 to use as reference (e.g. the baseline T1), and note in the QC record that this is a cross-session registration - with a large time span, the no-deformation assumption may not hold.

## QC points
- Overlay the edges of PET and T1, focusing on whether the ventricles and cortical contours align - the PET signal itself has blurry boundaries, so registration accuracy is judged mainly by these structural landmarks rather than by the boundaries of the PET signal itself.
- Check whether commonly used reference regions such as the cerebellum (used for later SUVR computation) fall completely within the cerebellum after propagation; if they clearly extend beyond it, rerun the registration - do not leave it for `pet-processing` to "make do" with.
