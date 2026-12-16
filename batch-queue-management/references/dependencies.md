# Orchestrating pipeline dependencies and round trips

The whole chain is not simply linear; the key difficulty is the **round trip** between DWI/PET and registration. The DAG must express it correctly, otherwise the batch will execute steps at the wrong time (SKILL.md core principle 3).

## Overall dependencies

```
dicom-to-nifti (BIDS raw data)
        │
        ├──────────────┬───────────────┬──────────────┐
        ▼              ▼               ▼              ▼
  t1-t2-structural   dwi preproc     pet preproc    fMRI(fMRIPrep)
  (segmentation/     (stage 1,       (stage 1,      (own registration,
   parcellation)      outputs         outputs        MNI output)
        │             mean b0)        ref image)      │
        │              │               │              │
        └──────┬───────┴───────┬───────┘              │
               ▼               ▼                        │
        cross-modal-registration                        │
        (needs: T1 parcellation + each modality's       │
         preprocessed reference image)                  │
               │                                        │
        ┌──────┴───────┐                                │
        ▼              ▼                                 │
   dwi connectivity  pet quantification                  │
   (stage 2)         (stage 2)                           │
   (uses space-dwi   (uses space-pet                     │
    parcellation)     parcellation)                      │
                                                         │
   fMRI functional connectivity ◄────────────────────────┘
   (MNI space, standard atlas; bidirectional transforms for cross-modal comparison)
```

## Key point: orchestrating the round trip correctly

DWI and PET are each split into **two stages**, with registration necessarily inserted between them:

- **Do not** treat `dwi-processing` as a single monolithic step - its "preprocessing (stage 1)" is a **prerequisite** of registration, and its "connectivity (stage 2)" is a **successor** of registration. Split it into two nodes in the DAG.
- Registration (`cross-modal-registration`) depends on: the parcellation from `t1-t2-structural-processing` + the mean b0 from DWI stage 1 + the reference image from PET stage 1. Registration can run only once all of these are present.
- Only after registration produces `space-dwi_desc-*_dseg` / `space-pet_desc-*_dseg` can DWI/PET stage 2 run.

When expressing this in Snakemake, make the stage-2 rule's input the "space-* parcellation file produced by registration", make the stage-1 rule's output the "mean b0 / reference image", and make the registration rule's input depend on both the parcellation and each reference image - the file dependencies naturally enforce the correct order, with no hand-written ordering control needed.

## The fMRI branch is relatively independent
- fMRIPrep performs its own registration (BOLD<->T1<->MNI) and does not depend on the registration step of `cross-modal-registration`, so it can run in parallel with the other modalities.
- It depends on the FreeSurfer results from `t1-t2-structural-processing` (reused, recon-all is not re-run), so in the DAG fMRIPrep depends on the FreeSurfer outputs.
- Functional connectivity uses a standard atlas in MNI space and does not need to wait for `cross-modal-registration`; only the "structure-function comparison" step uses the bidirectional transforms (depending on the transforms produced by registration + the fMRI connectivity results).

## Expressing it through file dependencies (the Snakemake approach)
Each rule declares `input` (BIDS derivatives files produced upstream) and `output` (files produced by this step), and Snakemake automatically derives the DAG and execution order from them. For example, if the `input` of the DWI stage-2 connectivity rule includes `derivatives/cross-modal-registration/.../space-dwi_desc-<atlas>_dseg.nii.gz`, it is automatically guaranteed to run after registration. For the rule skeleton see `assets/Snakefile.template`.

## Multiple sessions
Each session forms its own independent dependency chain (recon-all, registration and connectivity are not shared across sessions); fan out `ses-` as one dimension in the wildcards.
