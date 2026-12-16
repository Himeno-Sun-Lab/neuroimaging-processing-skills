# Checkpoint resume

Large batch pipelines run for a long time (recon-all and fMRIPrep take hours per subject), and interruptions are common. Resuming must neither recompute what is done nor let unfinished work slip through (SKILL.md core principle 4).

## Snakemake's native resume
Snakemake decides to skip based on "the output file exists and is newer than the input": when the same command is re-executed, completed steps (with complete outputs) are skipped automatically, and only missing or outdated ones run. This is the foundation of checkpoint resume; in most cases simply re-running the `snakemake` command picks up where it left off.

## But it must be combined with the status files (key)
Looking only at file existence misses **partial outputs**: when interrupted midway through a step, outputs may already be partly generated but incomplete, and Snakemake may mistakenly consider the step done. Therefore combine it with each skill's `*_status.tsv`:
- A subject's step has `status=in_progress` but Snakemake sees partial outputs -> treat it as unfinished: clean up that step's incomplete outputs and let it re-run.
- `status=done` and outputs complete -> skip.
- `failed`/`needs_review` -> do not re-run automatically and do not advance downstream; hand over for manual handling (the data may need fixing or parameters adjusting before that step is re-run manually).

In implementation, add a completion marker in the rules (e.g. only write status=done / touch a sentinel file upon successful completion), and use it rather than intermediate outputs as the basis for "done", so that partial outputs are not mistaken for completion.

## Each skill's own resume capability
Some steps' tools themselves support resuming from the point of interruption; prefer to use this on resume to avoid recomputing from scratch:
- FreeSurfer recon-all: supports resuming from the interrupted stage (re-run the corresponding stage), but confirm that the subject directory is not corrupted; if it is, clean up and start over.
- fMRIPrep: has a working-directory cache, and re-running reuses completed intermediate results.
These are owned by the individual processing skills; when the orchestration layer invokes them, preserving their working directories/caches lets them resume - do not wipe them every time.

## Resume procedure
1. Read `batch_summary.tsv` / each `*_status.tsv` to get the status of every step for every subject.
2. Skip `done`; clean up and re-run `in_progress`/partial outputs; hand `failed`/`needs_review` over for manual handling.
3. Re-execute Snakemake (combined with the status gates); it automatically runs only what needs to run.
4. Update the summary.

## Idempotence
Orchestration should be safe to execute repeatedly: each re-run advances only the unfinished parts, does not damage completed results, and does not re-advance downstream steps that have already passed QC. Ensure this when designing rules and status updates (e.g. "mark in_progress at start, mark done only on success", so that an interruption at any moment can be accurately diagnosed from the status).
