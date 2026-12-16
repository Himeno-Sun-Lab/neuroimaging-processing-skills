# FreeSurfer segmentation QC

Segmentation is the source of all downstream ROIs; QC is the first and most critical quality gate of the whole pipeline. Results that fail QC must not be written to derivatives or handed downstream (SKILL.md core principle 2).

## Mandatory checks

### 1. Cortical surface fit
Overlay the white/pial surfaces on the T1 (load `surf/lh.white`, `surf/lh.pial`, etc. in `freeview`) and check slice by slice:
- Whether the white surface follows the gray/white boundary and the pial surface follows the outer edge of the gray matter.
- Whether the surface "runs off" anywhere (collapses into a lesion, bulges outside the brain, skips a stretch of gyrus).
- **If T2/FLAIR pial refinement was enabled**: also overlay the pial surface on the T2/FLAIR to check the outer-edge fit, and compare against the T1-only pial result to confirm the refinement improved rather than worsened it. Refinement usually improves the pial boundary, but can pull it off when the T2/FLAIR is of poor quality or poorly registered; for lesion data, also check specifically whether the pial surface in the lesion area was misled by abnormal signal (see `lesion-handling.md`). If it got worse, fall back to T1-only and note this in `recon_status.tsv`.
- Pay special attention to regions prone to poor signal, such as the orbitofrontal cortex and the anterior temporal lobe.

### 2. aseg / aparc+aseg segmentation
Overlay the parcellation on the T1 and check:
- Whether the boundaries of subcortical structures (thalamus, hippocampus, putamen, etc.) are reasonable.
- Whether there are obvious misclassifications (a structure labeled as an adjacent structure, a lesion mislabeled as a normal structure).
- Whether the ventricle segmentation is reasonable (especially in cases with enlarged ventricles).

### 3. Brain extraction (brainmask)
- Whether any brain tissue was wrongly cut off (especially next to lesions).
- Whether any non-brain tissue (dura, venous sinuses, eyeballs) was wrongly retained.

### 4. Additional checks for clinical data
- Compare against known lesion/malformation locations (if a lesion mask or radiology report is available), confirm the segmentation status in those regions, and decide whether to fix or flag per `lesion-handling.md`.
- Check whether displacement of neighboring structures due to mass effect has affected the segmentation of seemingly normal regions.

## QC verdict and recording

Give each subject an explicit verdict and record it in `recon_status.tsv`:
- **Pass** (`done`): segmentation is trustworthy overall, needs no editing, or was fixed by editing.
- **Needs review/needs editing** (`needs_review`): problems found but possibly fixable; enters the manual editing workflow.
- **Failed/partially unreliable** (`failed`, or `done` with unreliable regions annotated): cannot be reliably fixed; flag the corresponding regions/subject and inform the user.

Do not substitute "finished without errors" for a QC verdict -- FreeSurfer's most typical failure on abnormal anatomy is precisely an incorrect segmentation with no error.

## Rerun after editing

After manual editing (control points / wm / brainmask, see `lesion-handling.md`), rerun the corresponding recon-all stages and then **perform this QC again** to confirm the fix worked and introduced no new problems. The edit-rerun-QC cycle may take several rounds.

## QC in batch scenarios

With large batches, detailed per-subject QC is costly; it can be tiered:
- First use automated metrics (e.g. Euler number, outlier detection on structure volumes) to pick out high-risk subjects for priority manual review -- but automated metrics are only for **ranking priority** and cannot replace manual confirmation of the subjects finally delivered, especially since on clinical data the automated metrics themselves can be misled by abnormal anatomy.
- For every subject marked for inclusion in downstream analyses, the regions containing its key ROIs should be manually confirmed at least once.
- QC results and flags all go into `recon_status.tsv`, for aggregation by `batch-queue-management` and for `cross-modal-registration` to decide which can be safely propagated.
