# Methods Writing: DICOM Conversion and BIDS

## Elements (taken from dicom-to-nifti's conversion_status.tsv and related records)
- Conversion tool and version (dcm2niix/dcm2bids).
- Data organized per the BIDS standard.
- De-identification (if defacing was done, state it).
- Sample size, modalities included, how many sequences were excluded or manually confirmed as questionable.

## Example paragraph (English; fill placeholders with actual values)
"DICOM images were converted to NIfTI format using dcm2niix (v<version>) and organized according to the Brain Imaging Data Structure (BIDS). Protected health information was removed, and structural images were defaced where applicable. Of <N> acquired sessions, <n> were included after quality review."

## Commonly missed items
- Whether de-identification/defacing was done is ethics- and reproducibility-relevant information; do not omit it.
- Exclusions due to questionable sequences should be reflected in the sample description (data from the status file).
- Mark unrecorded items as "pending"; never fabricate.
