# Interview questions: fMRI (fmri-processing)

Only ask this section when the study involves functional data.

- **Task-based or resting-state?** Task-based requires additionally confirming the task name, the source and design of the event files (events.tsv); resting-state is relatively simple but confirm whether acquisition conditions such as scan duration/eyes closed vs open need to be stated in the methods.
- **Preprocessing defaults to fMRIPrep** — what needs confirming are the branch details: whether specific output spaces are needed (besides the default `MNI152NLin2009cAsym`, is native space/another template also needed); whether existing FreeSurfer outputs for the same subject can be reused (fMRIPrep can reuse them directly, avoiding re-running recon-all).
- **Which denoising strategy?** (e.g. standard confound regression, ICA-AROMA, scrubbing threshold, etc.; for concrete options see the denoising notes in the `fmri-processing` skill itself) Different strategies strongly affect functional connectivity results; the user must decide based on the study goal and prior literature conventions — do not default to some "common" strategy.
- **In which space is functional connectivity analysis done, and with which atlas?** By default, in MNI standard space with a standard atlas (e.g. Schaefer); only when native-space functional connectivity is needed must the parcellation be propagated to BOLD native space via `cross-modal-registration` — this choice also determines whether an extra section needs to be asked in the registration stage (see `registration-questions.md`).
