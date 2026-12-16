# Tensor Scalar Maps (FA/MD/AD/RD)

## Key point: the tensor model is only valid at low b-values
The diffusion tensor model assumes Gaussian diffusion, which only holds at low b-values (typically b ≤ 1000-1500 s/mm²). **For multi-shell data, never fit the tensor directly to all shells** (SKILL.md core principle 3) - high-b shells violate the tensor assumption and systematically bias FA/MD.

For multi-shell data, first extract the low-b shell:
```bash
# Probe the shells and select low b (including b0)
dwiextract <preproc_dwi> <lowb_dwi.mif> -shells 0,1000
```
If single-shell data is already low b (e.g., b=1000), use it directly; if the single shell is high b (e.g., b=2000+), the reliability of tensor scalars decreases - explain this limitation to the user and do not deliver them as standard DTI metrics.

## Fitting and scalars
```bash
dwi2tensor <lowb_dwi.mif> <tensor.mif> -mask <brain_mask>
tensor2metric <tensor.mif> -fa <FA.mif> -adc <MD.mif> -ad <AD.mif> -rd <RD.mif>
```
- FA: fractional anisotropy; MD (ADC): mean diffusivity; AD: axial diffusivity; RD: radial diffusivity.
- All are in DWI space, the same space as the connectivity analysis.

## If resampling to another space is needed
FA/MD etc. are **continuous intensity images**; if they need to be registered to standard space (e.g., for TBSS or group comparisons), use linear or spline interpolation, **not nearest neighbor** (nearest neighbor destroys continuity). The interpolation method depends on the data type (continuous here), not on the target space.

## Relationship to lesions
Tensor scalars in lesion regions may be unreliable due to tissue damage; if `t1-t2-structural-processing` provides a lesion mask, it can be used to locate or exclude lesion regions in the scalar analysis, with corresponding annotations in the results.

## Outputs
`sub-..._model-tensor_param-FA_dwimap.nii.gz` (MD/AD/RD analogous, change `param-`). Record the b-value range used (especially which shells were extracted from multi-shell data) in `meta.json`, for the methods description.
