# fMRI (func): resting-state and task conversion notes

Your data contains both resting-state and task scans; the two differ in BIDS naming and required metadata.

## BIDS naming
- Resting state: `sub-<label>[_ses-<label>]_task-rest_bold.nii.gz`
- Task: `sub-<label>[_ses-<label>]_task-<task_name>_bold.nii.gz` (use a short lowercase task name, e.g. `task-nback`, `task-faces`)
- Use `run-<index>` for multiple runs; `echo-<index>` for multi-echo.
- **Task scans must be accompanied by an events file**: `sub-..._task-<task_name>_events.tsv`, with onset, duration and trial_type columns. This is a prerequisite for task analysis; resting state does not need it. Event information usually comes from the stimulus program's logs (E-Prime/PsychoPy, etc.) and is not in the DICOM — it must be compiled separately from the experiment records after conversion.

## Must check after conversion

### 1. Slice timing
Downstream slice-timing correction depends on the sidecar's `SliceTiming` array (acquisition time of each slice). dcm2niix can usually extract it, but confirm:
- The length of the `SliceTiming` array matches the number of slices
- For multiband acquisitions, slices within the same band have identical times (see below)
If `SliceTiming` is missing, first try to reconstruct it manually from the protocol's acquisition order (sequential/interleaved/multiband); **if the protocol information is also unavailable, ask the user for the acquisition order; never assume a generic value such as "the common interleaved acquisition"**, or slice-timing correction will silently proceed under a wrong assumption.

### 2. Multiband (SMS)
Modern fMRI often uses multiband to acquire multiple slices simultaneously. Confirm that `MultibandAccelerationFactor` (or an equivalent field) is present in the sidecar. Multiband changes the structure of `SliceTiming` (groups acquired simultaneously); if the downstream tool does not correctly recognize the multiband factor, slice-timing correction will go wrong.

### 3. TR and field-correction fields
- `RepetitionTime` (TR): required, used by almost every downstream step. **When missing, verify the protocol parameters with the user; never substitute a common TR value (e.g. 2 seconds)**.
- If reversed phase encoding or a fieldmap was acquired for distortion correction: `PhaseEncodingDirection` and `TotalReadoutTime` must be present; handle missing values the same way as for DWI (see `dwi.md` in the same directory: ask if not found, do not guess). Organize fieldmaps separately per the BIDS `fmap/` specification, and point to the corresponding bold files via `IntendedFor` in the sidecar.

## Integration with downstream
- `cross-modal-registration` registers the T1 anatomical parcellation to fMRI space (beware of EPI geometric distortion; distortion correction may be needed before registration).
- `fmri-processing` performs motion correction, slice-timing correction, registration, smoothing and functional connectivity analysis.
- Resting state and task follow different downstream analysis paths: resting state goes to functional connectivity/network analysis, task goes to GLM modeling (which depends on events.tsv). Only if the conversion stage gets the `task-` label and events.tsv right can downstream route them correctly.
