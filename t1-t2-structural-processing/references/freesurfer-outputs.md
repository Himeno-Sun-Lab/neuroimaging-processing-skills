# FreeSurfer outputs and spatial alignment

## Key recon-all outputs

FreeSurfer results are under `SUBJECTS_DIR/<subject id>/`. The ones relevant to this skill are mainly:

- `mri/aparc+aseg.mgz`: Desikan-Killiany cortical parcellation + aseg subcortical structures (the most commonly used parcellation).
- `mri/aparc.a2009s+aseg.mgz`: Destrieux cortical parcellation (finer, 74 regions/hemisphere) + subcortical.
- `mri/aseg.mgz`: subcortical segmentation only.
- `mri/orig.mgz`, `mri/rawavg.mgz`: reference volumes for conformed space and the original input space (used for spatial conversion, see below).
- `surf/`, `label/`, `stats/`: surfaces, labels, statistics; used for surface analyses or extracting stats.

Lookup table: the region name for each integer label is in FreeSurfer's bundled `FreeSurferColorLUT.txt`; generate the `_dseg.tsv` from it when exporting.

## Conformed space vs native T1w space (key pitfall)

FreeSurfer internally resamples the input T1 into **conformed space** (256³, 1mm isotropic, a specific orientation). Parcellations such as `aparc+aseg.mgz` are therefore in conformed space, which is **not the same** as the space of the raw BIDS `sub-..._T1w.nii.gz` (the raw T1 may be anisotropic, with a different matrix and a different orientation).

Using conformed-space parcellations directly as if they were in native T1w space causes coordinate misalignment when registering with other modalities. This skill's output contract requires parcellations in **native T1w space**, so an explicit conversion is needed.

## Converting back to native T1w space

Use FreeSurfer's `mri_label2vol` or `mri_vol2vol`, with the raw T1w as target geometry and **nearest-neighbor interpolation** (parcellations are discrete labels; see SKILL.md core principle 4):

```bash
mri_vol2vol \
  --mov $SUBJECTS_DIR/<id>/mri/aparc+aseg.mgz \
  --targ <raw sub-..._T1w.nii.gz> \
  --regheader --nearest \
  --o <sub-..._desc-aparcaseg_dseg.nii.gz>
```

- `--regheader`: aligns the two volumes directly using their header geometry (same subject, no extra registration needed, because conformed and raw T1 differ only by a header-level resampling relationship).
- `--nearest`: nearest-neighbor interpolation, mandatory. The default trilinear would destroy label discreteness.
- Check after conversion: the parcellation nii.gz should match the raw T1w in dimensions, voxel size, and orientation; spot-check that several label values are still integers (fractional labels indicate the wrong interpolation was used).

Process Destrieux (`aparc.a2009s+aseg.mgz`) and `aseg.mgz` the same way, producing the corresponding `desc-destrieux` / `desc-aseg` `_dseg.nii.gz`.

## Generating the _dseg.tsv lookup table

The BIDS spec requires a `_dseg.tsv` accompanying discrete segmentations, with at least the two columns `index` (integer label) and `name` (region name); a notes column may be added to flag abnormal anatomy. Names come from the entries in `FreeSurferColorLUT.txt` relevant to that parcellation. Regions flagged as unreliable due to abnormal anatomy are noted in the notes column (see `lesion-handling.md`).

## Two ways to hand off to cross-modal-registration

1. **Use the `desc-*_dseg.nii.gz` (native T1w space) exported by this skill**: used directly as the parcellation to propagate; `cross-modal-registration` uses the raw T1w as reference, so coordinates are consistent.
2. **Use the retained FreeSurfer subject directory**: `cross-modal-registration`'s `bbregister` consumes FreeSurfer's conformed-space data directly. In this case there is no need to convert back to native space first, but the entire subject directory must be retained intact and not cleaned up.

Which way to use is decided by `cross-modal-registration`; this skill provides both (exported dseg + retained subject directory), so downstream has the corresponding input either way.
