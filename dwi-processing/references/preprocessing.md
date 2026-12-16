# DWI Preprocessing

The preprocessing order is strict; in particular, denoising must come first. Do not reorder or skip any of the following steps (SKILL.md core principle 2).

## Order and commands

### 1. Denoising (must be first)
```bash
dwidenoise <raw_dwi.nii.gz> <den.nii.gz> -noise <noise.nii.gz>
```
Based on MP-PCA, exploits data redundancy to estimate and remove thermal noise. **Must come before any other processing** - once an operation that changes the noise statistics has been applied (Gibbs removal, eddy interpolation, smoothing), the MP-PCA noise-model assumptions no longer hold, and both denoising performance and subsequent uncertainty estimates suffer. Use `-noise` to output the noise map for QC (the noise map should contain no residual anatomical structure; residual structure indicates excessive or inappropriate denoising).

### 2. Gibbs ringing removal
```bash
mrdegibbs <den.nii.gz> <degibbs.nii.gz>
```
Removes ringing artifacts caused by k-space truncation (stripes near tissue boundaries). Applies to full k-space acquisitions; take care with partial Fourier acquisitions (the `mrdegibbs` documentation has notes on this). If unsure of the acquisition scheme, confirm; do not assume it applies by default.

### 3. topup + eddy (single wrapper)
```bash
dwifslpreproc <degibbs.nii.gz> <preproc.nii.gz> \
  -rpe_pair -se_epi <reverse phase-encoding b0 pair> \
  -pe_dir <phase-encoding direction> -readout_time <readout time> \
  -eddy_options " --slm=linear"
```
- `dwifslpreproc` wraps FSL's topup (susceptibility distortion field correction, requires reverse phase-encoding b0s) and eddy (eddy current + head motion correction).
- `-pe_dir` and `-readout_time` come from `PhaseEncodingDirection` and `TotalReadoutTime` in the BIDS sidecar - **you must use the data's actual values**; if missing, ask or mark as missing per core principle 1, never guess (a wrong direction or readout time makes the correction go in the wrong direction, so the result looks complete but is actually wrong).
- Without reverse phase-encoding data, only eddy can be run and topup field correction is impossible; explain this limitation to the user (residual susceptibility distortion remains in the data, affecting subsequent registration and tractography) rather than pretending full correction was done.
- eddy's QC outputs (motion parameters, outlier slices) are used for QC; see below.

**"Data not shelled" crash on multi-shell data**: when some non-zero shell has very few directions (e.g., only 6 directions at b=500), FSL eddy decides the data fails its "shell" check and aborts with `Data not shelled`. First use `mrinfo -shell_bvalues`/`-shell_sizes` to confirm the data **really is an intentional multi-shell acquisition** (and not a corrupted gradient table or a b-value parsing error); once confirmed, add `--data_is_shelled` to eddy (`-eddy_options " --data_is_shelled --slm=linear"`) to skip the check and process it as multi-shell - this is an established FSL option, not a bypass of a quality gate. **Always rule out errors in the data itself before adding this option**: if the b-values/gradient directions were parsed incorrectly to begin with, `--data_is_shelled` will mask the real problem.

### 4. Bias field correction
```bash
dwibiascorrect ants <preproc.nii.gz> <preproc_unbiased.nii.gz> -bias <bias.nii.gz>
```
Corrects intensity shifts caused by B1 field inhomogeneity; important for subsequent response function estimation and for tissue-type separation in CSD.

### 5. Brain mask and mean b0
```bash
dwi2mask <preproc_unbiased.nii.gz> <brain_mask.nii.gz>
dwiextract <preproc_unbiased.nii.gz> - -bzero | mrmath - mean <mean_b0.nii.gz> -axis 3
```
The mean b0 is used by `cross-modal-registration` for T1->DWI registration (see the timing section of SKILL.md). Brain mask QC: check that it fully covers the brain with no large holes or spillover.

## QC points
- **Denoising**: no residual anatomical structure in the noise map.
- **eddy**: no extreme jumps in motion parameters; the proportion of outlier slices is not too high (a high proportion indicates acquisition quality problems; assess whether to include the subject).
- **Bias field**: intensity is more uniform after correction, and white matter signal becomes consistent across the brain.
- **mean b0 / mask**: mean b0 contrast is reasonable and the mask fits the brain boundary.
Subjects that fail QC are marked in `dwi_status.tsv` and do not proceed to later stages.

## Multiple sessions
Preprocess each session's DWI independently; do not reuse correction parameters across sessions (head motion and eddy currents differ every time).
