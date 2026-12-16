# Processing dynamic acquisitions

## First determine static vs. dynamic
Determine this from the frame information recorded at the `dicom-to-nifti` stage (SKILL.md core principle 3):
- `FrameTimesStart`/`FrameDuration` show a single frame or a few frames covering a relatively late time window → static acquisition.
- Many frames covering a long time series starting from injection → dynamic acquisition.
If frame information is missing, ask the user about the acquisition protocol; do not assume.

## Two paths for dynamic data

### Path 1: Reduce to static SUVR (default, most common)
The vast majority of regional pathological protein distribution analyses use this: average the frames in the **tracer equilibrium window** of the dynamic series to obtain an image equivalent to a static acquisition, then follow the standard SUVR workflow.
- The equilibrium window differs by tracer (e.g. some tau/amyloid tracers commonly use a specific post-injection minute interval); determine the window from the tracer and the user's study protocol; do not guess (core principle 1).
- Align frames before taking the window (dynamic series span a long time, so head motion is substantial).
- Record the window choice in `meta.json`—this is a mandatory item for the methods.

### Path 2: Dynamic modeling (only when explicitly needed)
Do this only when the user explicitly wants dynamic quantitative parameters (e.g. DVR distribution volume ratio, BP binding potential); it is a more complex analysis:
- Reference tissue models (e.g. SRTM, Logan reference plot) use the reference region time-activity curve in place of an arterial input function, avoiding arterial blood sampling.
- Requires a complete, well-aligned dynamic series and an accurate reference region time curve.
- Parameters such as model choice and fitting window are determined by the study's methods and fully recorded.
- This path goes beyond the routine SUVR main line; before implementing it, confirm with the user that they really need dynamic parameters rather than static SUVR.

## Relation to registration
Whichever path is taken, registration uses a single static reference image (equilibrium-window average, or an early/late composite image for modeling); the registration logic is the same as for static data (see the sequencing section in SKILL.md). The dynamic series itself does not take part in registration directly.
