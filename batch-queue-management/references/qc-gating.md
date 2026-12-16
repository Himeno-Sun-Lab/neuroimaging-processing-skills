# QC gates and status aggregation

The value of batching is efficiency, not skipping quality checkpoints. Each skill's QC verdict must act as the gate for whether downstream may proceed (SKILL.md core principle 2).

## Status sources
Each processing skill records the status of each patient/session in `<BIDS root>/derivatives/<skill>/sourcedata/*_status.tsv`, with a uniform set of values:
- `in_progress`: started but not finished (may have been interrupted here)
- `done`: finished and QC passed
- `needs_review`: has an issue pending manual review (e.g. abnormal anatomy, high motion, questionable sequence)
- `failed`: failed (reason recorded in note)

Status files per skill: `conversion_status.tsv` (dicom-to-nifti), `recon_status.tsv` (t1-t2), `registration_status.tsv` (registration), `dwi_status.tsv`, `pet_status.tsv`, `fmri_status.tsv`.

## Gate rules
Before orchestrating a subject's downstream steps, check the status of its upstream steps:
- Upstream `done` -> allowed to advance.
- Upstream `failed`/`needs_review`/`in_progress` -> **do not advance** that subject downstream; add it to the manual-handling list.
- Never automatically push a non-`done` subject downstream just to "let the pipeline finish" - that would let erroneous/unverified data silently enter subsequent analyses.

In Snakemake this can be implemented with input checks or pre-validation in the rules: before a downstream rule runs, verify that the upstream status is `done`; otherwise skip that subject and record it (rather than raising an error that aborts the whole batch; see failure isolation).

## Aggregation
Aggregate all `*_status.tsv` files into `batch_summary.tsv`: rows are patients/sessions, columns are the status of each step of each skill, plus:
- Overall progress (counts of done/failed/needs_review/pending per step).
- **Manual-handling list**: all `failed`/`needs_review` entries and their reasons, for the user to handle in one place.
- Statistics of subjects excluded due to QC (for `neuroimaging-methods-text` to write the sample description and exclusions).

## Failure isolation
When a single subject fails at some step, record it and continue processing the other subjects (core principle 5), reflecting it in the summary at the end, without stalling the whole batch. But failed subjects must not be treated as successes and advanced.

## Do not make quality judgments on the user's behalf
The gate enforces the QC verdicts already given by each skill; this skill neither re-evaluates image quality nor automatically "lets through" questionable data. `needs_review` means a human needs to look at it; the orchestration layer is only responsible for blocking, aggregating and flagging, handing the judgment back to the user (consistent with the principle of asking when parameters are missing or questionable).
