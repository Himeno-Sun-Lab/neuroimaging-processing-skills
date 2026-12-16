# PHI de-identification

No data leaving this pipeline may contain protected health information (PHI). De-identification has two layers: **DICOM tag removal** and **pixel/face removal**.

## 1. DICOM tag removal

High-risk tags to remove or replace (non-exhaustive):
- Patient name `(0010,0010)`, patient ID `(0010,0020)`, date of birth `(0010,0030)`, and identifiable information other than sex
- Study date/time `(0008,0020)/(0008,0030)` (if relative time must be kept for longitudinal analysis, apply a date shift rather than deleting outright)
- Institution name `(0008,0080)`, institution address, referring physician, performing physician, etc. `(0008,xxxx)`
- Device serial number, station name and other fields that could indirectly locate the source
- **Private tags** (vendor `(gggg,xxxx)` groups, where g is odd): may contain redundant copies of name and ID; review the whole group, and to be conservative remove unknown private tags by default

### Tool selection
- `pydicom` (Python): programmable fine-grained control, suited for batch scripts
- `deid` (Python library, recipe-file based): suited for defining reusable de-identification rule sets
- `gdcm anonymize` / `dcmodify` (DCMTK): command-line batch processing
- DICOM standard PS3.15 Annex E defines standard de-identification profiles and can serve as the rule basis

### De-identified ID mapping
Replace original IDs with de-identified codes (`sub-001`, etc.). Maintain an "original ID <-> de-identified ID" mapping table, **encrypted and stored separately and securely, never inside the BIDS dataset**. Same for sessions (`ses-baseline`/`ses-followup`).

## 2. Face removal (defacing)

Removing tags cannot prevent reconstructing the face from pixels. Structural images (especially high-resolution T1) and CT covering the head (PET attenuation-correction CT) need defacing considered. For whether to do it and which tool to use, see `references/anat.md`.

## 3. Failure handling in batch scenarios

**Cases where de-identification fails (e.g. unparseable private tags, missing fields) must be recorded in the "pending manual processing" list; never skip them silently, and never let them proceed downstream with PHI.** Such silent failures are the hardest to detect in large batches, and the consequences are severe once PHI leaks into a shared dataset.

## 4. Verification

After de-identification, spot-check samples:
- Re-read with `pydicom` or `dcmdump` to confirm high-risk tags have been removed
- Visually inspect one slice of each defaced structural image to confirm the face is removed and brain tissue is intact
- Confirm the BIDS output file names and JSON sidecars contain no original IDs, names or institution information
