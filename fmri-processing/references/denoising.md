# Denoising (Confound Regression)

The strategy is fixed as **aCompCor + 24 motion parameters + censoring of high-motion frames, no GSR by default** (SKILL.md core principle 2). This is a robust, mainstream combination suited to patient data.

## Confound regressors (taken from the fMRIPrep confounds table)
fMRIPrep's `desc-confounds_timeseries.tsv` already contains the various regressors; this skill uses:

- **24 motion parameters**: the 6 rigid-body motion parameters + their first derivatives + the squares of each (Friston-24 model). Models motion-related signal more fully than the 6 parameters alone.
- **aCompCor components**: principal components extracted from white matter and CSF (no gray-matter neural signal), capturing physiological noise (respiration, cardiac) and part of the motion artifact. Use the aCompCor columns provided by fMRIPrep, taking the first several components (per fMRIPrep convention, e.g. the components reaching a cumulative explained-variance threshold).
- **High-pass filtering**: removes low-frequency drift (use fMRIPrep's cosine regressors or set `high_pass` in Nilearn).

## Censoring of high-motion frames (scrubbing)
Head motion is large in patient data, and motion is the largest artifact source in functional connectivity (SKILL.md core principle 4):
- Flag high-motion frames by FD (framewise displacement); frames above the threshold are censored (removed or entered as regressors). The threshold is set by the study protocol (a common order of magnitude is FD > 0.5mm, but confirm the specific value with the user; do not fix it on your own).
- If a subject has too high a proportion of high-motion frames (insufficient remaining usable duration), the whole subject must be assessed for exclusion: record it in `fmri_status.tsv` and tell the user; never include it silently.

## GSR (global signal regression): off by default
- GSR can remove further global noise, but it artificially introduces negative correlations and distorts the distribution of the connectivity matrix; its use is controversial in the field.
- **Off by default.** If the user explicitly wants it based on their study considerations, apply it as an option and state truthfully in `meta.json` and the methods that GSR was used, because this significantly affects the interpretation of connectivity results and comparability with the literature.

## How it is applied
Denoising is usually applied together with ROI time-series extraction in Nilearn via the `clean`/`confounds` parameters (see `connectivity.md`), rather than generating a separate denoised image and then extracting; doing it in one step avoids intermediate resampling. If a denoised BOLD image (`desc-denoised_bold`) needs to be output, run clean separately once.

## Record
Record the full denoising scheme (which regressors were used, censoring threshold, GSR or not) in `meta.json`. These are the core content of the functional connectivity methods description and directly affect comparability of results; do not omit them.
