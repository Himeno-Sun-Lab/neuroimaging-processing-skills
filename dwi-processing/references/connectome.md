# Structural Connectivity Matrix (connectome)

Use the parcellation propagated into DWI space by `cross-modal-registration` as nodes and summarize the tractogram into a node x node connectivity matrix.

## Prerequisites
- A preprocessed tractogram (`tracks.tck`) and SIFT2 weights are available (see `tractography.md`).
- `space-dwi_desc-<atlas>_dseg.nii.gz` is available (produced by `cross-modal-registration`; just read its data file). **The parcellation is already in DWI space; this skill does not resample it again** - it was propagated by registration with nearest neighbor and is used directly as nodes.

## Node labels must be consecutive integers (labelconvert)

`tck2connectome` uses the parcellation image's **integer label values** as row/column indices. Native FreeSurfer `aparc+aseg` labels are **non-consecutive** (cortical regions at 1000-2035, subcortical ones scattered at 8/47, etc.); feeding them in directly yields a **huge sparse matrix** whose dimension equals the largest label value and which is mostly empty, rather than an N x N atlas connectome. Therefore, before building the connectome you **must first run `labelconvert`** to map native labels to consecutive node numbers (1..N):

```bash
labelconvert <space-dwi_aparcaseg_dseg> <FreeSurferColorLUT.txt> \
  <mrtrix .../labelconvert/fs_default.txt> <space-dwi_desc-<atlas>_nodes.nii.gz>
```

- `fs_default.txt` (shipped with MRtrix) defines the DK-84 node scheme (68 cortical + subcortical/cerebellum); the output labels are 1..84. Because propagation uses nearest neighbor, native labels are preserved in DWI space, so labelconvert can be applied directly to the propagated dseg.
- **De-alias the node label table**: when generating a "node number <-> brain region" lookup table from `fs_default.txt`, note that it contains alias duplicate rows for the same node (e.g., thalamus: `Left-Thalamus` and `Left-Thalamus-Proper` share one node number); deduplicate by node number, otherwise the node count will be inflated.
- This labelconvert normalization is the responsibility of `cross-modal-registration`/connectome preparation; deliver the node lookup table together with the connectivity matrix (otherwise row/column identities cannot be matched).

### ⚠ Inconsistent column counts in FreeSurferColorLUT crash labelconvert

In newer FreeSurfer (e.g., 8.x), `FreeSurferColorLUT.txt` contains **data rows with inconsistent column counts** (a few rows have 7 columns instead of the standard 6, e.g., `819 Left-HypoThal-noMB 0 80 0 0 2`). MRtrix `labelconvert` requires all data rows to have the same number of columns and aborts with `Inconsistent number of columns in LUT file` when it encounters one. Fix: make a **sanitized copy** (keep only the first 6 columns `index name R G B A` in data rows; leave comments/blank lines as is) and point `labelconvert` at the sanitized copy. The same LUT is also used by `5ttgen freesurfer`, which must likewise be pointed at the sanitized copy with `-lut` (see `tractography.md`). Per the "Tool availability and local documentation" principle: when it crashes, first use the error message to locate the specific row; do not guess.

## Construction

```bash
tck2connectome <tracks.tck> <space-dwi_desc-<atlas>_dseg.nii.gz> <connectome.csv> \
  -tck_weights_in <sift2_weights.txt> \
  -symmetric -zero_diagonal \
  -out_assignments <assignments.txt>
```
- `-tck_weights_in`: use the SIFT2 weights so that edge weights reflect SIFT2-corrected connection density rather than raw streamline counts.
- `-symmetric -zero_diagonal`: structural connectivity is usually symmetric with no self-connections.
- Edge weights can be defined in several ways (SIFT2-weighted count, mean length, normalized by node volume, etc.); which one to use depends on the purpose of the downstream analysis. Confirm with the user rather than delivering a single default; record the chosen definition in `meta.json`.

## Node definition consistency
- The row/column order of the connectivity matrix corresponds to the integer order of the parcellation labels and must match the label-to-region mapping in `_dseg.tsv` (produced by `t1-t2-structural-processing` and passed along with the parcellation); otherwise node identities will be misaligned. When delivering the connectivity matrix, attach or reference the corresponding node label table.
- If some nodes were flagged as unreliable by `t1-t2-structural-processing` due to lesions (see its lesion handling), the connections of those nodes must be annotated in the results so that downstream analyses can exclude them or interpret them with caution - the unreliability flags must be carried all the way to the connectivity matrix level.

## QC
- Check the connectivity matrix for abnormal fully empty rows/columns: a node with no connections at all usually indicates that the parcel is not covered by the tractogram in DWI space (registration misalignment, parcel lying in a signal dropout region, or too few voxels in the node).
- Compare against the expected symmetry and sparsity, and investigate outliers.
- Record QC results in `dwi_status.tsv`.

## Outputs
Save the connectivity matrix as `sub-..._desc-<atlas>_connectome.tsv`, with `desc-<atlas>` matching the atlas label used for registration/parcellation. Record the generation parameters (edge weight definition, streamline count, SIFT2 settings, atlas) in the accompanying `meta.json`, for `neuroimaging-methods-text` to generate the methods description.
