# Methods Writing: DWI

## Elements (taken from dwi-processing's dwi_status.tsv / meta.json)
- Preprocessing order: denoising (MP-PCA/dwidenoise), Gibbs-ringing removal, topup (if reverse phase-encoding is available), eddy, bias-field correction.
- Response function and CSD: single-shell/multi-shell (dhollander + MSMT-CSD or tournier + CSD); mtnormalise (if done).
- Tractography: iFOD2, ACT (5tt), streamline count, SIFT2.
- Connectivity matrix: atlas, edge-weight definition (SIFT2-weighted, etc.).
- Scalars: b-value range for tensor fitting (low-b shell extracted from multi-shell), FA/MD, etc.

## Example paragraph (English)
"Diffusion data were denoised (MP-PCA), corrected for Gibbs ringing, susceptibility (topup) and eddy-current/motion distortions (eddy), and bias-field corrected, using MRtrix3 (v<version>) and FSL (v<version>). <Multi-shell multi-tissue/Single-shell> constrained spherical deconvolution estimated fiber orientation distributions. Probabilistic tractography (iFOD2) with anatomically-constrained tractography generated <N> streamlines, weighted by SIFT2. Structural connectomes were constructed using the <atlas> parcellation. Diffusion tensor metrics (FA, MD) were computed from the b≤<value> shell."

## Commonly missed items
- Streamline count, SIFT2, and ACT are all key reproducibility parameters; take the measured values from meta.
- For multi-shell data, state which shells were used for FA/MD (otherwise readers cannot judge whether the tensor fit was appropriate).
- If topup was not done because no reverse phase-encoding was available, state the limitation truthfully.
