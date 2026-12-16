# Structural (anat): T1/T2 conversion notes and defacing

## BIDS naming
- T1-weighted: `sub-<label>[_ses-<label>]_T1w.nii.gz`
- T2-weighted: `sub-<label>[_ses-<label>]_T2w.nii.gz`
- FLAIR: `sub-<label>[_ses-<label>]_FLAIR.nii.gz` (named separately in BIDS, not grouped under T2w)
- Use `run-<index>` to distinguish repeated acquisitions of the same modality; use `acq-<label>` for different acquisition parameters.

## Metadata checks
Structural images usually have no special required fields, but confirm the JSON sidecar contains at least scanner information, sequence parameters (TR/TE/TI) and voxel size. Downstream registration and segmentation generally do not strictly depend on these fields, but they are useful for the paper's methods description (later cited by `neuroimaging-methods-text`).

## Defacing (optional, face removal)

The pixel data of structural images can reveal subject identity via facial reconstruction — deleting DICOM tags does not protect against this. Whether to deface depends on your scenario:

**When defacing is recommended:**
- Data will be shared externally, uploaded to a public database, or used in a multi-center study
- Ethics/IRB requires removal of identifiable facial features
- High-resolution T1 (e.g. MPRAGE), where facial reconstruction risk is highest

**When defacing can be skipped:**
- Data is used only in a local closed environment and never leaves it
- Raw data was already physically defaced at acquisition
- Downstream analysis depends heavily on structures near the orbitofrontal region or sinuses (defacing may accidentally cut into the edge of brain tissue; proceed with caution)

**Common tools:**
- `pydeface` (masks the face based on a registered template; commonly used)
- `mri_deface` (bundled with FreeSurfer)
- `mideface` (newer in FreeSurfer, more conservative toward brain tissue)

**Important:** defacing must be done on the structural image, but note — if `cross-modal-registration` later uses T1 as the registration reference, confirm that defacing did not affect brain boundaries. Usually, after defacing, visually inspect one mid-sagittal slice to confirm the brain tissue is intact. Record the correspondence between defaced and original versions, and store the original (with face) data separately and securely.
