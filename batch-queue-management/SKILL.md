---
name: batch-queue-management
description: "Orchestrate the full neuroimaging processing chain with Snakemake and run it end-to-end on large batches of patients. Trigger phrases: batch processing, run a batch of patients, full workflow / end-to-end / the whole pipeline, multimodal pipeline orchestration, from DICOM to connectivity matrix / SUVR, pipeline / workflow, checkpoint resume / resume, Snakemake, job scheduling, HPC/SLURM submission, cross-subject progress summary, QC summary, hardware/resource planning. When the user expresses a need that spans multiple steps, such as \"run this batch of data from start to finish\", \"set up a complete processing pipeline\" or \"process multiple patients end-to-end\", use this skill as the top-level entry point to orchestrate the processing skills. It defines the cross-skill dependency DAG (including the round trip between DWI/PET and registration), fans it out across multiple subjects/sessions, dispatches to local or HPC, detects hardware / plans resources, monitors progress, resumes from checkpoints, and aggregates each skill's *_status.tsv and QC gates. This skill only orchestrates and schedules; it does not re-implement processing steps (recon-all, dwifslpreproc, fMRIPrep, etc. are owned by the processing skills). Plain DICOM conversion by itself is owned by dicom-to-nifti; this skill is responsible for chaining it together with the remaining steps across a whole batch of data."
---

# Batch Queue Management (Pipeline Orchestration and Scheduling)

Use Snakemake to orchestrate the upstream processing skills into a single pipeline that can run in batch, resume from checkpoints, and run on either local or HPC.

## Role (read this first)

**This skill directs; it does not execute.** The concrete processing logic lives in the individual skills: `dicom-to-nifti`, `t1-t2-structural-processing`, `cross-modal-registration`, `dwi-processing`, `pet-processing`, `fmri-processing`. This skill is responsible for:
- Defining the "who depends on whom" DAG and fanning each step out to every patient/session;
- Dispatching to local multiprocessing or HPC job scheduling;
- Checkpoint resume (skip what is already done);
- Aggregating each skill's `sourcedata/*_status.tsv` and QC gates, and producing overall progress plus a list of items needing manual handling.

Do not re-write the implementation details of any processing command in this skill - reference the corresponding processing skill and let it define how each step is done.

## Why Snakemake
- First-class support for both local and HPC backends: the same set of rules switches from local multiprocessing to SLURM or other cluster scheduling just by switching the profile (satisfies "we need both").
- Orchestration based on file dependencies: the whole chain already passes BIDS derivatives files between skills, and Snakemake's "run the step whose output is missing, skip it if it already exists" naturally implements checkpoint resume.
- Pure Python ecosystem, consistent with the existing stack.

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **QC gates must be respected and must not be bypassed to make the pipeline run through.** Each skill's QC verdict (recorded in its own `*_status.tsv`) is the precondition for whether downstream can continue: if a subject is marked `failed`/`needs_review` at some step, orchestration **must not** automatically push it into downstream steps. The value of batching is efficiency, not skipping quality checkpoints. For the QC gate implementation see `references/qc-gating.md`.
3. **Dependency order must correctly express the round-trip relationship.** DWI/PET and registration form a "preprocessing -> registration -> connectivity/quantification" round trip, not a single linear path (see `references/dependencies.md`). The DAG must trigger registration after each modality's preprocessing and before connectivity/quantification; it must not register before preprocessing has finished, nor skip registration and go straight to connectivity. Wrong dependencies cause the whole batch to execute steps at the wrong time.
4. **Checkpoint resume neither recomputes what is done nor lets unfinished work slip through.** On resume, decide based on each skill's `*_status.tsv` and output files: `done` is skipped; anything interrupted midway (`in_progress` or incomplete outputs) is cleaned up first and then re-run; `failed`/`needs_review` goes to manual handling - neither silently skipped nor automatically re-pushed. See `references/resume.md`.
5. **Failure isolation: do not abort the whole batch because a single subject failed.** When a subject fails at some step, record it and continue with the other subjects, then summarize the failure list at the end, rather than stalling the whole batch. At the same time, failed subjects must not be treated as successes and pushed downstream.

## Long-task monitoring

<!-- CONVENTIONS:long-task-monitoring:START -->
For very long processing steps (e.g. recon-all, fMRIPrep, eddy, tractography, which often take tens of minutes to hours), do not start them and walk away, only discovering errors at the end. Perform periodic checks while running (heartbeat/progress monitoring) to catch hangs or anomalies promptly: regularly check whether the step's log/outputs are still progressing (e.g. new log lines, growing temporary outputs, process alive), rather than judging success only at the end. When there is no progress for a long time (outputs/logs stalled beyond what is reasonable for that step), treat it as a suspected hang, record it in `*_status.tsv` (e.g. mark `stalled` or `needs_review`) and notify the user, instead of waiting indefinitely. Set the check interval threshold according to the step's reasonable runtime; when there is no basis for it, ask the user or use a conservative value and note it. In batch scenarios `batch-queue-management` monitors the liveness and progress of all jobs centrally; within a single skill, do basic progress checks on its long-task steps.
<!-- CONVENTIONS:long-task-monitoring:END -->

## Toolchain check and project configuration

<!-- CONVENTIONS:toolchain-check:START -->
**The first time each skill runs the relevant processing on a project, first confirm with the user the toolchain to be used, and persist the confirmed result as a project configuration file, so all later conversations can look it up instead of asking again.**

Whether it is the "first time" is determined by whether the configuration file `.neuroimaging-tools.yaml` exists in the project root and contains entries for the tools this skill needs:
- **Exists and complete** → read and use the environment and tool paths recorded there directly; do not ask again.
- **Missing, or lacking entries this skill needs** → enter the first-time confirmation flow (below), and after confirmation write/complete the file.

First-time confirmation flow:
1. List the toolchain this skill will use (e.g. FreeSurfer, MRtrix3, ANTs, FSL, fMRIPrep, dcm2niix, Snakemake, Nilearn, etc., depending on the skill) and confirm their locations/versions with the user. Verify actual availability following the "tool availability and local docs" principle (check `--version`/`--help`; do not guess).
2. **Specifically confirm the location of the Python environment**: make explicit which Python environment is used; **by default use a dedicated conda/mamba environment**; **do not run** this pipeline's Python code **under the system Python, Homebrew Python, or FSL's bundled Python** (package versions in those environments may conflict with the pipeline's requirements, or pollute FSL's own dependencies), unless the user explicitly asks for a specific interpreter. If the current default python is detected to point to a system/brew/FSL interpreter, warn the user and ask them to specify a dedicated conda/mamba environment.
3. Write the confirmed environment and tool settings shared across skills into `.neuroimaging-tools.yaml` in the project root (conda environment name/path, executable location and version of each tool, container images, hardware/resource settings, etc.), and add a short note to the project's `CLAUDE.md` (or `AGENT.md`, if the project uses that convention) pointing to this yaml and stating "do not ask again about the confirmed toolchain", so any later new conversation picks it up automatically.

The configuration file is the single source of truth shared across skills: once one skill has confirmed and written it for the first time, other skills directly reuse the shared entries (e.g. Python environment, FSL/ANTs paths) and only need to add their own specific tools. Whenever any item does not match the record or a tool is actually unavailable, handle it following the "tool availability and local docs" principle and prompt the user to update the configuration; do not silently use a mismatched environment.
<!-- CONVENTIONS:toolchain-check:END -->

## Tool availability and local documentation

<!-- CONVENTIONS:prefer-local-tool-docs:START -->
When an existing tool cannot be used as needed (errors, version mismatch, missing dependencies, unrecognized parameters, etc.), **first consult the tool's local help docs and built-in information** (e.g. `--help`/`-h`, `man`, `--version`, the tool's own usage/docs, installed READMEs), and use them to determine the correct usage and the actual capabilities in the current environment -- **do not rely on training knowledge or web searches to guess** a parameter, version behavior or usage (training knowledge may be outdated, web information may not match the locally installed version, and guessing leads to wrong parameters or misjudged capabilities). Only after confirming through the local help docs that the tool **really cannot** meet the need in the current environment, report to the user: explain the specific problem (which tool, which version, which dependency is missing, which feature is unavailable) and give a recommended solution (e.g. upgrade to a certain version, install a certain dependency, switch to a certain alternative) for the user to decide. Do not force a run with guessed usage, and do not silently downgrade.
<!-- CONVENTIONS:prefer-local-tool-docs:END -->

## Prerequisite checks

```bash
snakemake --version
# HPC case: confirm the job scheduler is available (e.g. sinfo for SLURM) and the corresponding Snakemake profile
```

Confirm that each processing skill is ready (this skill invokes the steps they define), and that the BIDS dataset and derivatives directory structure exist.

## Standard workflow

### Step 1: Define the pipeline DAG
Write Snakemake rules following the dependencies of the whole chain; each rule corresponds to one step of one processing skill, and inputs/outputs express dependencies as BIDS derivatives file paths. For correctly orchestrating the round-trip relationship see `references/dependencies.md`; for the rule skeleton see `assets/` (Snakefile template).

### Step 2: Fan out to the batch (multiple subjects/sessions)
Use Snakemake wildcards and `expand` to fan each step out to all patients/sessions. The subject list comes from BIDS participants or a user-specified subset.

### Step 3: Detect/confirm compute resources
Before choosing a backend and setting the degree of parallelism, first establish the available resources: in the local case, auto-detect CPU cores, memory and GPU (`nproc`/`free`/`nvidia-smi`, etc.); in the HPC case, query the scheduler's node configuration (`sinfo`/`scontrol`) and ask the user for information that cannot be obtained from commands, such as partition, account and resource limits. If detection fails or information is insufficient, ask the user; do not guess a default degree of parallelism. Plan accordingly so that "parallel subjects x threads/memory per task <= actual hardware". See `references/hardware.md` for details. The detected/confirmed hardware and resource settings are written to the project configuration file `.neuroimaging-tools.yaml` (template at `assets/neuroimaging-tools.yaml.template`) as part of the toolchain check (see "Toolchain check and project configuration") - it is the single shared environment/tool/resource configuration for this skill set, and later conversations read it directly.

### Step 4: Choose the execution backend
- Local: `snakemake --cores <N>` for multiprocess parallelism.
- HPC: use the Snakemake profile for the corresponding cluster (e.g. a SLURM profile), `snakemake --profile <slurm_profile>`, submitting each job as a cluster job. Declare resource requirements (memory/time/CPU; recon-all and fMRIPrep in particular are time- and memory-hungry) per step in the rules. See `references/backends.md`.

### Step 5: Run and monitor
Execute the pipeline and monitor progress. Failure isolation (core principle 5): a single subject's failure does not stop the whole batch. For robustness points when running long batches on the local backend (judge stalls by CPU time rather than wall-clock time, concurrency trade-offs, macOS `ps`/`caffeinate`/sleep prevention, launch-once and conservative failure detection in hand-written queues, the self-matching pitfall of diagnostic commands) see `references/local-execution.md`.

### Step 6: Aggregate status and QC gates
Aggregate each skill's `sourcedata/*_status.tsv` to produce an overall progress table and a "needs manual handling" list (subjects that are `failed`/`needs_review` and the reasons). QC gates control which subjects may advance downstream. See `references/qc-gating.md`.

## Checkpoint resume
Snakemake natively decides whether to skip or re-run based on "does the output file exist and is it newer than the input". But imaging pipelines carry a risk of partial outputs (when interrupted during a step, outputs may already be partly generated but incomplete), so the decision must be combined with each skill's `*_status.tsv` rather than relying on file existence alone. For the full resume strategy see `references/resume.md`.

## Outputs

```
<BIDS root>/derivatives/batch-queue-management/
├── Snakefile (or workflow/)                ← pipeline definition
├── config/                                 ← subject list, resources, backend profile configuration
├── logs/                                    ← per-job logs
└── batch_summary.tsv                        ← overall progress table aggregating each skill's status + manual-handling list
```

- `batch_summary.tsv` aggregates the status of each patient/session at each step of each skill (by aggregating each `*_status.tsv`), giving an at-a-glance view of the whole batch's progress and bottlenecks.
- This skill produces no imaging results (those live in each processing skill's derivatives); it only produces the orchestration definition, logs and summaries.

## Integration with other skills
- Invokes (orchestrates) the steps defined by the 6 processing skills, and reads their `*_status.tsv` for aggregation and gating.
- `neuroimaging-methods-text` can read `batch_summary.tsv` to learn the sample size and exclusions (how many subjects were excluded due to QC failure), for the sample description in the methods.

## Troubleshooting
- A step never triggers for any subject: check whether the DAG's dependency input file paths match the actual output naming of the upstream skill (BIDS derivatives naming alignment).
- Registration runs before preprocessing / or is skipped: the round-trip dependency is wired incorrectly; see `references/dependencies.md`.
- HPC jobs killed for resources: the memory/time declarations in the rules are insufficient; adjust them to each step's actual needs (recon-all and fMRIPrep are demanding).
- Completed subjects were recomputed after resume: only file timestamps were relied on, without combining `*_status.tsv`; see `references/resume.md`.
