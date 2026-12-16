# Methods Writing: Structural Segmentation (T1/T2)

## Elements (taken from t1-t2-structural-processing's recon_status.tsv / meta)
- FreeSurfer version and the recon-all pipeline; parcellation atlas used (Desikan-Killiany / Destrieux).
- Whether T2/FLAIR was used for pial refinement (if used, state whether T2 or FLAIR).
- Handling of lesioned/malformed data: manual edits, regions flagged as unreliable, whether a lesion mask was used (if done).
- Sample size, number excluded due to segmentation QC failure.

## Example paragraph (English)
"Cortical reconstruction and volumetric segmentation were performed with FreeSurfer (v<version>) using the recon-all pipeline; pial surfaces were refined using <T2w/FLAIR> images where available. Cortical parcellation used the <Desikan-Killiany/Destrieux> atlas. In cases with lesions, segmentations were manually inspected and edited; regions that could not be reliably segmented were flagged and excluded from downstream analyses."

## Commonly missed items
- Whether pial refinement was used, and with which sequence, affects reproducibility.
- How unreliable lesion regions were handled (excluded / interpreted with caution) should be stated; it bears on result interpretation.
- Do not write what was not done (e.g. if no lesion filling was done, do not mention lesion filling).
