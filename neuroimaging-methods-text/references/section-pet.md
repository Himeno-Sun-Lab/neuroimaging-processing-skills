# Methods Writing: PET

## Elements (taken from pet-processing's pet_status.tsv / meta.json)
- Tracer (full compound name), static/dynamic acquisition; if dynamic, state the equilibrium window taken or the model used.
- Whether decay correction was applied.
- SUVR reference region (per tracer; state the specific reference region).
- Whether partial volume correction (PVC) was done and the method (if not done, do not write that it was).
- Atlas, target regions extracted.

## Example paragraph (English)
"PET images (<tracer>) were <static / dynamic, averaged over the <window> post-injection> and decay-corrected. Standardized uptake value ratios (SUVR) were computed using the <reference region> as reference region, with regional uptake extracted using the <atlas> parcellation. <Partial volume correction was applied using <method>. / No partial volume correction was applied.>"

## Commonly missed items
- The reference region is key to SUVR comparability; the specific region must be stated.
- Whether PVC was done, and with what method, directly affects interpretation and comparability with the literature; state it truthfully.
- Describe multiple tracers separately; do not mix them.
