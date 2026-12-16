# DWI (dwi): diffusion data conversion notes

## BIDS naming and companion files
- `sub-<label>[_ses-<label>]_dwi.nii.gz`
- Each dwi.nii.gz **must** be accompanied by:
  - `_dwi.bval`: b-values (one value per direction)
  - `_dwi.bvec`: gradient directions (3×N)
  - `_dwi.json`: sidecar metadata

Without bval/bvec, downstream `dwi-processing` (eddy-current correction, tractography) cannot proceed.

## Three things to check after conversion

### 1. Were bval/bvec extracted successfully
dcm2niix can generally extract gradient information from standard DICOM, but some vendors (especially Philips and some GE protocols) store gradient directions in private tags, so extraction may fail or come out empty. After conversion, check:
- The number of rows/columns in the bval file matches the number of volumes
- bvec is not all zeros (all zeros means extraction failed)
- The number of b0 volumes (bval=0) matches what the protocol expects

If it fails, try: updating dcm2niix, checking whether it is enhanced DICOM, or filling in manually from the raw gradient table exported by the vendor.

### 2. Are the gradient directions correct
Wrong directions make tractography results entirely wrong without raising any error — the most insidious pitfall. Confirm:
- The bvec coordinate system matches the NIfTI image orientation (dcm2niix usually converts to the image coordinate system already, but recheck when moving between tools)
- If tracking results contradict known anatomy (e.g. corpus callosum, corticospinal tract), suspect a direction flip first (one axis with the wrong sign)

### 3. Multi-shell / reversed phase encoding
- Multi-shell data: confirm the b-values of all shells made it into bval and that different shells were not split into separate sequences.
- If reversed-phase-encoding b0s were acquired (for topup field correction), convert and name them separately, using the BIDS `dir-<label>` entity (e.g. `dir-AP` / `dir-PA`); `PhaseEncodingDirection` and `TotalReadoutTime` must be present in the sidecar — these two fields are prerequisites for topup/eddy field correction.

## Required sidecar fields
Downstream correction depends on: `PhaseEncodingDirection`, `TotalReadoutTime` (or `EffectiveEchoSpacing` + matrix), `EchoTime`. When missing, first try to find them in protocol documents or raw DICOM private tags. **If they cannot be found, ask the user for the specific values, or explicitly mark the field as missing in the sidecar/log; never fill in a guessed value or an industry "typical value" as a substitute** — a wrong phase-encoding direction or readout time makes field-correction results look normal while actually being wrong, which is the hardest type of error to catch after the fact.
