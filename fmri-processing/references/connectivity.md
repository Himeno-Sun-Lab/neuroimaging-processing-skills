# Functional Connectivity and Structure-Function Comparison

## Atlas and space placement (prerequisite for structure-function comparison)
Functional connectivity is done in **MNI space** (fMRIPrep's output space); structural connectivity is done in **individual DWI space**. For a rigorous comparison, both must use **the same atlas definition** (SKILL.md core principle 3):

- Functional connectivity: the atlas is already defined in MNI (e.g. the MNI version of Schaefer) and is used directly on the preprocessed BOLD in MNI space, with no propagation needed.
- Structural connectivity: the same atlas is propagated by `cross-modal-registration` from MNI (or T1) to individual DWI space.
- The ROIs on both sides therefore correspond to the same parcellation definition, node identities match, and they can be compared directly.

If the structural side uses FreeSurfer's individual native parcellation (not an MNI atlas) while the functional side uses an MNI atlas, the two ROI definitions differ and cannot be compared directly. In that case unify them to a single atlas; confirm with the user which one to use, and do not mix them.

## Functional connectivity computation (Nilearn)
```python
from nilearn.maskers import NiftiLabelsMasker
from nilearn.connectome import ConnectivityMeasure

# Using the same atlas as the structural analysis (MNI space), extract mean time series per ROI and apply denoising at the same time
masker = NiftiLabelsMasker(labels_img=<atlas_MNI.nii.gz>, standardize="zscore_sample",
                           high_pass=..., t_r=<TR>)
timeseries = masker.fit_transform(<preproc_bold>, confounds=<selected confound regressors>)

# Connectivity matrix: Pearson correlation (or partial correlation)
conn = ConnectivityMeasure(kind="correlation")  # or "partial correlation"
matrix = conn.fit_transform([timeseries])[0]
```
- `confounds` takes the regressors selected in `denoising.md` (aCompCor + 24 motion + high-pass; censoring is passed as Nilearn's sample_mask).
- Choose the correlation type (full/partial) according to the analysis goal, confirm with the user, and record it in `meta.json`.
- Use the actual TR from the data; do not guess (core principle 1).

## Time series and matrix outputs
- ROI time series are saved as `sub-..._desc-<atlas>_timeseries.tsv`.
- The connectivity matrix is saved as `sub-..._desc-<atlas>_connectome.tsv`, with row/column order matching the atlas labels, accompanied by a node label table (consistent with the structural side).

## Structure-function comparison
When comparing functional connectivity (MNI) with structural connectivity (individual DWI space), first bring them into the same space, moving data with the bidirectional transforms of `cross-modal-registration`:
- **Compare in MNI**: move the individual-space quantities related to structural connectivity to MNI (composed individual→MNI transforms).
- **Compare in individual space**: move the MNI quantities related to functional connectivity to individual space (composed MNI→individual transforms).
- For how to compose the transforms, see the bidirectional transform notes of the `cross-modal-registration` skill (read the transform data files it produces).
- Since the nodes compared belong to the same atlas, the nodes of the two connectivity matrices correspond one-to-one, and structure-function relationship analyses (e.g. correlation, coupling) can be done directly. This skill is only responsible for producing comparable functional connectivity matrices; the comparison statistics belong to the analysis layer, so confirm the method with the user.

## QC
- Check the connectivity matrix for distance-dependent artifacts (systematically elevated correlations between nearby ROIs indicate residual motion; revisit denoising).
- Annotate lesioned nodes (flagged by `t1-t2-structural-processing`) in the matrix for cautious interpretation.
- Annotate the reliability of connectivity results for high-motion subjects.
