# Methods Writing: Cross-Modal Registration

## Elements (taken from cross-modal-registration's registration_status.tsv / meta)
- Registration method for each target space: T1→PET rigid + mutual information; T1→DWI boundary-based registration (BBR); T1→MNI nonlinear (ANTs SyN).
- fMRI registration reused from fMRIPrep (state that it was not recomputed separately).
- Interpolation: discrete parcellations propagated with nearest-neighbor.
- Bidirectional transforms used for data flow between individual space and MNI (if structure-function comparison is involved).
- Atlases used and their spaces.

## Example paragraph (English)
"Anatomical parcellations were registered to each modality's native space. T1w-to-PET registration used a rigid-body transform with mutual information; T1w-to-DWI registration used boundary-based registration. Parcellations were propagated using nearest-neighbor interpolation to preserve label discreteness. Nonlinear T1w-to-MNI152NLin2009cAsym registration was performed with ANTs (v<version>, SyN). Transformations for fMRI were reused from fMRIPrep rather than recomputed."

## Commonly missed items
- Be specific about the nature (rigid/BBR/nonlinear) and cost function of each registration.
- Nearest-neighbor interpolation is often required to be stated in the methods (it ensures ROI integrity).
- Explain the reuse of fMRIPrep transforms, so readers do not assume duplicate registration.
