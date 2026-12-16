# Response Functions, CSD, and Fiber Tracking

## Response function estimation and CSD (chosen by shell structure)

**First probe the data's b-value structure** (`mrinfo -shell_bvalues <dwi>`) and choose accordingly; do not use a default (SKILL.md core principle 3).

### Multi-shell data (recommended, MSMT-CSD)
With multiple non-zero b-values, use multi-tissue multi-shell constrained spherical deconvolution, which separates white matter/gray matter/CSF signal and reduces spurious FOD peaks in gray matter and CSF:
```bash
dwi2response dhollander <preproc_dwi> <wm.txt> <gm.txt> <csf.txt>
dwi2fod msmt_csd <preproc_dwi> <wm.txt> <wmfod.mif> <gm.txt> <gm.mif> <csf.txt> <csf.mif> -mask <brain_mask>
mtnormalise <wmfod.mif> <wmfod_norm.mif> <gm.mif> <gm_norm.mif> <csf.mif> <csf_norm.mif> -mask <brain_mask>
```
`mtnormalise` performs multi-tissue intensity normalization, which is important for cross-subject comparability (often needed for connectivity analysis).

### Single-shell data (single-tissue CSD)
With only one non-zero b-value, multi-tissue separation is impossible; use single-shell single-tissue:
```bash
dwi2response tournier <preproc_dwi> <response.txt>
dwi2fod csd <preproc_dwi> <response.txt> <wmfod.mif> -mask <brain_mask>
```
Single-shell data are more prone to spurious FOD peaks in gray matter/CSF regions; tracking relies on ACT constraints to suppress them.

## 5tt image for ACT (anatomical constraints)

Anatomically-Constrained Tractography uses a five-tissue-type (5tt) image to constrain tracking to plausible tissue and to start/stop correctly at the gray-white matter boundary.

```bash
# Generate 5tt from T1 (or FreeSurfer output), in T1 space
5ttgen fsl <T1> <5tt_T1space.mif>       # or 5ttgen freesurfer <aparc+aseg>
```

- `5ttgen freesurfer` calls `labelconvert` internally and depends on `FreeSurferColorLUT.txt`. In newer FreeSurfer (8.x) this LUT has **rows with inconsistent column counts** that make it crash (same LUT pitfall as in `connectome.md`); point it at the sanitized copy with `5ttgen freesurfer <aparc> <5tt> -lut <sanitized FreeSurferColorLUT.txt>`.
- The `aparc+aseg` input to `5ttgen freesurfer` must be in the **same space** as the T1 of the later T1->DWI transform: FreeSurfer's aparc is in conformed (256³ 1mm) space; if the transform was computed on the raw T1, first resample aparc back to raw T1 space (`mri_label2vol --regheader --temp rawavg.mgz`) before feeding it in, otherwise everything will be misaligned.

The 5tt is generated in T1 space and must be aligned to DWI space with the **T1->DWI transform** produced by `cross-modal-registration` before it can be used for tracking:
```bash
# Register 5tt to DWI space with the registration transform; 5tt is a continuous multi-tissue probability image, so use linear interpolation (not nearest neighbor)
mrtransform <5tt_T1space.mif> -linear <T1-to-DWI transform> <5tt_dwispace.mif> -interp linear
```
Note: 5tt is a continuous probability image, so resample it with **linear** interpolation; this differs from propagating a discrete parcellation (dseg), which uses nearest neighbor - the interpolation method depends on the data type (continuous vs discrete), not on the target space.

## Fiber tracking (iFOD2 + ACT + SIFT2)

```bash
tckgen <wmfod_norm.mif> <tracks.tck> \
  -act <5tt_dwispace.mif> -backtrack -seed_dynamic <wmfod_norm.mif> \
  -select <streamline count, e.g. 10M> -algorithm iFOD2
```
- The streamline count is a key parameter and must be recorded (core principle 4). Typical values are on the order of a few million to ten million; confirm the specific number with the user or follow their research convention, do not pick one unilaterally.
- `-backtrack` allows backtracking when a poor region is encountered; used together with ACT.
- `-seed_dynamic` uses dynamic seeding, which works better together with SIFT2.

### SIFT2 weighting
```bash
tcksift2 <tracks.tck> <wmfod_norm.mif> <sift2_weights.txt>
```
SIFT2 assigns each streamline a weight so that streamline density better matches the underlying FOD amplitudes, improving the biological plausibility of connection strengths. These weights are used when building the connectivity matrix (see `connectome.md`). The SIFT2 settings must also be recorded.

## QC points
- FOD visual check: FOD peak orientations in white matter agree with known fiber courses (e.g., corpus callosum, corticospinal tract); no large numbers of spurious peaks in gray matter/CSF (if present, revisit the response function and whether multi-tissue CSD was used).
- Tractogram spatial distribution: streamlines cover whole-brain white matter, with no large gaps or abnormal clustering; start/end points obey ACT constraints (terminate at the gray-white matter boundary, do not exit the brain or penetrate into CSF).
- Inherent variability of probabilistic tracking: differences between runs are normal; interpretability is ensured by recording parameters in full - do not misjudge results as wrong just because two runs are not identical.
