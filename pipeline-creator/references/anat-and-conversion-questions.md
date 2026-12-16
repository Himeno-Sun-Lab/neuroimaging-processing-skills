# Interview questions: conversion/de-identification (dicom-to-nifti) + structural segmentation (t1-t2-structural-processing)

These two stages are involved in almost every study (as long as there are raw DICOMs and structural images), so ask them together.

## Conversion and de-identification

- **Are there multiple acquisitions of the same modality within the same scan?** (e.g. the same session contains both `MPRAGE` and `MPRAGE_SENSE2` with different parameters). If so: keep them all as separate `run-`s and let downstream choose, or decide now which one to use? — Why ask: this directly determines how many T1w files the BIDS output contains, and also whether the structural segmentation step has to deal with "which run to pick"; if this is not settled, a different one may be picked each time later on.
- **Will the data ever leave the current closed environment** (external sharing, upload to a public database, multi-center collaboration, journal requirement to upload raw data)? — Why ask: this determines whether structural images need defacing (face removal). It can be skipped only when the data is used purely locally in a closed loop and the raw data is itself an already de-identified public dataset (e.g. ADNI); as soon as it will be shared externally, defacing should be done. This judgment cannot be made for the user, because "will it be shared later" is a matter of study design.
- **Is this a single scan or a longitudinal design with multiple follow-ups?** — Determines whether BIDS needs a `ses-` level.
- **Numbering scheme after de-identification**: what coding is used for `sub-<label>` (reuse the original cohort ID with non-compliant characters removed, or assign a new scheme)? Where will the original ID <-> de-identified ID mapping table be stored (it must be outside the BIDS dataset, stored separately and securely)?

## Structural segmentation

- **Use FreeSurfer `recon-all`?** This is the default tool, but still confirm — if the study goal only needs rough skull stripping/linear registration and no cortical parcellation, a full `recon-all` may be unnecessary (it takes several hours).
- **Are there lesions (tumor, stroke, extensive atrophy, etc.) that need special handling?** If so, standard `recon-all` segmentation may be unreliable in the lesion area, and the lesion-handling route in the `t1-t2-structural-processing` skill is needed (lesion mask, manual check of segmentation boundaries). If not, skip.
- **Is a T2/FLAIR available to help refine the pial surface?** (`recon-all -T2pial`/`-FLAIRpial`) If so, recommend using it by default (improves pial surface accuracy), unless the user has a specific reason not to.
- **When there are multiple T1 runs, how should segmentation handle them?** Common options: (a) use only one as the main T1 (which one, and why — e.g. the one with higher resolution); (b) use FreeSurfer's multi-acquisition averaging (`recon-all` accepts multiple `-i` inputs and averages them to improve SNR). Both are reasonable but give different results; you must ask the user which to use and cannot choose for them.
