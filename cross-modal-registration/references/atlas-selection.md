# Atlas selection and transform composition

## Two kinds of atlas, different workflows

### Native parcellations (FreeSurfer aparc+aseg / Destrieux)
Produced by `t1-t2-structural-processing` directly in the subject's own T1 space; **already in T1 space, so no additional standard-space registration step is needed**. Propagating to the target-modality space only requires one T1→target-space transform (see `dwi-space.md`/`pet-space.md`/`fmri-space.md`).

Suited to: individual anatomical analysis, anatomical ROIs for structural connectivity, clinical case reports (parcels correspond directly to individual anatomy and are easy to interpret).

### Standard-space atlases (Schaefer, AAL, etc.)
Defined in a standard template space (e.g. MNI152); the atlas must first be transformed from standard space to the subject's T1 space, then propagated to the target-modality space.

Suited to: cross-subject comparison, functional-network-based analysis (Schaefer is divided by functional networks and suits functional connectivity studies), and cases needing the same atlas as published literature so results can be compared.

**Which atlas to use depends on the analysis goal; it is not something the registration step can decide for the user** - see SKILL.md core principle 2; if missing, you must ask.

## Workflow for standard-space atlases

### Step 1: T1 → MNI nonlinear registration

```bash
antsRegistrationSyN.sh -d 3 -f <MNI152 template> -m <skull-stripped T1> \
  -o <output prefix_T1toMNI_> -t s
```

`-t s` runs the full rigid + affine + SyN nonlinear registration; the outputs include forward and inverse composite transforms (`.h5` files containing both the affine and the deformation field; ANTs handles the composition automatically).

### Step 2: Compose transforms and propagate to the target-modality space in one pass

**Do not** first resample the atlas from MNI to T1 space and then separately resample to the target-modality space - that is two interpolations; even with nearest neighbour both times, the double discretization introduces extra jagged boundaries and information loss (core principle 5).

The correct approach is to give `antsApplyTransforms` multiple transforms at once, ordered tracing back from the target space to the source space (ANTs applies transforms right to left):

```bash
antsApplyTransforms -d 3 \
  -i <MNI-space atlas.nii.gz> \
  -r <target-modality reference image, e.g. mean_b0/PET image/mean_bold> \
  -o <output_space-<target space>_desc-<atlas>_dseg.nii.gz> \
  -t <T1-to-target-modality transform> \
  -t <MNI-to-T1 inverse transform (inverse warp of the T1-to-MNI transform)> \
  --interpolation NearestNeighbor
```

Order of `-t`: ANTs applies them from the last to the first, so "MNI→T1" is applied first and then "T1→target space" - the one written later on the command line is computed first. For the parameter-order convention of a specific ANTs version, verify the direction once with a small test dataset before running (e.g. propagate an ROI known to be on the left and check that it lands on the left of the target image); do not assume from memory that the order is correct and go straight to batch runs.

The FSL ecosystem works the same way: first obtain the T1→target-space `.mat`; MNI→T1 is usually a nonlinear warp from FNIRT; combine them with `applywarp --premat` or `--postmat`. The exact parameter directions likewise need small-scale verification.

## Multiple-atlas requirements

If one analysis needs both a native parcellation and a standard-space atlas (e.g. Desikan-Killiany for structural connectivity, Schaefer for functional connectivity), each atlas goes through its own workflow independently and produces its own `desc-<atlas>_dseg.nii.gz`. Do not try to merge them into one file - keep each atlas independently traceable; downstream skills read the corresponding `desc-` label as needed.

## Common pitfalls
- Using a transform in the wrong direction (T1→MNI used in place of MNI→T1): the atlas is usually globally misplaced or severely distorted, visible to the eye; be sure to check during QC.
- Forgetting to supply both transforms, propagating only T1→target space while the atlas is still in MNI coordinates: the atlas size and position do not match the target image at all; this is an obvious failure and will not be mistaken for "registration is OK".
