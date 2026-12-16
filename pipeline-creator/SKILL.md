---
name: pipeline-creator
description: "Before any actual image processing starts, use a Q&A interview to determine which processing steps a neuroimaging study will use, in what order, and what the key decisions are. Produces two things: a pipeline.md for agents to consult (covering the parts of the dicom-to-nifti, t1-t2-structural-processing, cross-modal-registration, dwi-processing, pet-processing, fmri-processing, batch-queue-management suite that will actually be used, only down to the level of \"which step, which decisions\", no concrete commands), and an automation script with the project's methods-description format hard-coded, so that every future methods-text generation is consistent in structure, language and citation style. Triggers: design/plan a processing workflow, before starting a new project/study, how should this batch of data be processed, which skills to chain together, pipeline, processing roadmap. When the user describes a new batch of data but has not yet said which steps to run, proactively offer to use this skill to sort that out first, instead of diving straight into a specific processing skill."
---

# Pipeline Creator

This skill does not process any imaging data; it handles the matter of "deciding how to process the imaging data" itself. The neuroimaging processing chain is long (conversion -> segmentation -> registration -> modality-specific quantification -> methods), with many branching decisions along the way that look like technical details but force rework if chosen wrongly (which atlas, whether to deface, what to do with single phase encoding, static or dynamic PET...). If these decisions are only asked when that step is reached, they tend to be inconsistent with each other, and in batch scenarios the same decision may be asked N times with different answers. This skill pulls these decisions to the very start of the project, asks them once, and writes them down as a document, so that all subsequent processing skills and future conversations can read that document directly instead of re-asking questions that have already been decided.

## What this skill produces, and what it does not

**Produces two things, written to the project root:**

1. **`pipeline.md`** — a processing roadmap readable by both humans and agents: which modalities this study involves, what the goal is, which processing skills will be used in order, and what key decisions have been made for each step. **No concrete command lines** (those are the responsibility of each processing skill's own `SKILL.md`/`references/`/`scripts/`) — this document only goes down to the decision level of "which atlas", "topup or not", "which reference region". The reason for not going down to command details: commands change with tool versions and the specific shape of the data, but a decision like "this study uses the DK atlas rather than Schaefer" usually does not change once made; mixing the two would make pipeline.md go stale quickly.
2. **A methods-text automation script** (e.g. `pipeline_methods_text.py`) — not a general-purpose tool, but **tailored to this one specific pipeline**: it already knows which steps this study uses and what the language/form requirements are (fixed during the interview, see below); at run time it only reads the `meta.json`/`*_status.tsv` produced by each step and fills the measured values into a fixed template. The difference from the `neuroimaging-methods-text` skill: `neuroimaging-methods-text` has to re-decide "which sections to write this time, in which language" every time, whereas this script makes those decisions once at the pipeline design stage and hard-codes them; afterwards, no matter how many subjects the same pipeline runs on or how many drafts are written, the structure and wording of the methods text stay consistent — only the measured values change.

**What it does not do**: this skill does not execute any actual image processing (does not run dcm2niix, does not run recon-all...), does not decide the answers to key decisions on the user's behalf (choosing the atlas, whether to run topup, etc. must be asked of the user, see below), and does not pretend pipeline.md is "complete" when there is no actual processing output — decisions that cannot be settled yet at the design stage are honestly marked as TBD; do not guess a number or a workflow branch for the user to paper over the gap.

## Core principles

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
   In this skill, this principle concretely means: **every branching decision question in the interview must be answered by the user or explicitly left blank; do not pick a "reasonable-looking" default for the user**. Which atlas, whether to deface, which PET reference region — these are defining choices of the analysis results; getting them wrong is not "slightly worse results" but "this batch of results does not match the research question". For anything the user cannot answer right now (e.g. the atlas has not been decided yet), honestly mark it "TBD" in `pipeline.md`; do not leave it empty and do not fill in something arbitrary.
2. **Only ask about the parts this study actually involves**. The interview unfolds according to the modalities actually present in the user's data (see "Standard workflow"); questions for modalities not involved (e.g. no PET data) are skipped entirely — do not ask the user hypothetical questions they cannot answer just to be "complete".
3. **Decisions made once are not asked again**. Once `pipeline.md` is written, any subsequent processing skill or new conversation working in this project should read that document first and treat the confirmed decisions in it as established context, without re-asking the user — unless that item in `pipeline.md` is marked "TBD", or the user explicitly asks to change it. This is why this skill exists: to make "ask once, use everywhere" actually happen.
4. **The methods script must honestly reflect actual outputs; missing is missing**. When the generated automation script cannot read the `meta.json` of some step (the step has not run yet, or the corresponding processing skill has not implemented meta.json output yet), it must explicitly state in its output "parameters for this step not recorded / this step has not produced output yet"; it must never skip it silently because the file could not be read, nor make up a "normal-looking" parameter value — once a methods text is published, nobody will check fabricated parameters, and the consequences are more serious than leaving a gap.

## Standard workflow

### Step 1: Define the study scope (determines which interview branches to take)

First establish (all are required; without them the later branches cannot be decided):
- Which modalities this study will use: structural (T1/T2), DWI, PET, fMRI — which are present and which are not.
- What the analysis goal is (structural segmentation, structural connectivity, PET regional quantification, functional connectivity, multimodal joint analysis...) — the goal affects how the later specific decisions should be asked (e.g. "build a connectivity matrix or not" only makes sense when the goal involves connectivity analysis).
- Whether this is a one-off processing of a single subject, or a batch of subjects/multiple sessions (determines whether the `batch-queue-management` part is involved).

The answers to this step determine which reference files to read in Step 2 below and which to skip.

### Step 2: Interview section by section, by modality

For each modality/stage confirmed in Step 1, read the corresponding reference file and **ask the user its questions one by one** (not hand the list to the user to fill in themselves — you actively ask, wait for the answer, and follow up on anything unclear):

| Part involved | Corresponding reference |
|---|---|
| Conversion/de-identification (almost always involved) | The "Conversion and de-identification" section of `references/anat-and-conversion-questions.md` |
| Structural segmentation (when T1/T2 is present) | The "Structural segmentation" section of the same file |
| DWI (when diffusion data is present) | `references/dwi-questions.md` |
| PET (when PET data is present) | `references/pet-questions.md` |
| fMRI (when functional data is present) | `references/fmri-questions.md` |
| Cross-modal registration (when any of DWI/PET/fMRI is present and structural parcellation propagation is needed) | `references/registration-questions.md` |
| Batch scheduling (when Step 1 confirms a batch scenario) | `references/batch-questions.md` |
| Language/form of the methods script itself | `references/methods-script-questions.md`, asked at the end of the interview |

Each question in the reference files states "why this decision matters"; during the interview you can relay that "why" to the user to help them understand the question is not a formality — many researchers have no intuition about things like "how atlas choice affects downstream results", and one sentence of explanation gets more reliable answers than a dry list of questions.

### Step 3: Consolidate into pipeline_config

Organize all the answers collected in Step 2 into one structured configuration (internal, not shown directly to the user); for the field structure see the "pipeline_config structure" section of `references/pipeline-doc-format.md`. This configuration drives both Step 4 and Step 5 — only one data source is maintained, so that `pipeline.md` and the methods script never describe the same decision inconsistently.

### Step 4: Generate pipeline.md

Using the structure of `assets/pipeline_template.md`, fill in the pipeline_config and write it to `pipeline.md` in the project root. After writing:
- Read it through to the user (or show it directly) to confirm there are no misunderstandings, especially the items marked "TBD" — these are what the user must come back to fill in later; make sure the user clearly knows what is still outstanding.
- If the project root already has a `CLAUDE.md` (see the precedent of `.neuroimaging-tools.yaml`), add a paragraph there pointing to `pipeline.md`, so that any new conversation discovers the document automatically without the user having to mention it each time.

### Step 5: Generate the methods-text automation script

Run `scripts/generate_methods_script.py`, passing it the pipeline_config from Step 3 (including the language/form choices asked at the end of Step 2), to generate `pipeline_methods_text.py` in the project root. This script:
- Only covers the steps actually included in pipeline_config (no PET involved means no PET section template).
- Which `meta.json`/`*_status.tsv` each step reads and which fields it extracts are hard-coded at generation time according to that step's known output contract (see each processing skill's "output contract"); at run time it no longer decides on the spot "whether to write this section this time" — this is exactly where "consistent output every time" comes from.
- Honestly reports a `meta.json` that cannot be read (file does not exist, or the processing skill has not implemented meta.json output yet) as missing, without fabricating anything (core principle 4); if you find that an upstream processing skill promises a `meta.json` but its actual script implementation does not write one (e.g. currently `pet-processing`'s SKILL.md promises meta.json but the script has not implemented it yet), remind the user at generation time that this is an upstream gap, rather than silently generating a script that will most likely read no data.

After generation, it is recommended to run it at least once (even if the upstream steps have not really been executed, prod it with an example/placeholder `meta.json`) to confirm the script itself runs and the missing-handling logic works, rather than discovering a bug in the script only when actually writing the paper.

### Step 6: Hand off downstream

Once `pipeline.md` is written, this skill's work is done. The user then uses each processing skill in the order listed in `pipeline.md`; those skills should first take a look at `pipeline.md` (if it exists) to learn the decisions already made, instead of going through their own "which atlas", "deface or not" questions again — unless the corresponding item in `pipeline.md` is marked TBD.

## Troubleshooting

- The user changes their mind midway (e.g. originally said there is no PET, later wants to add it): go back to Step 2 to ask the PET part, update pipeline_config, and re-run Steps 4/5 to overwrite the old `pipeline.md`/script, rather than editing the generated outputs by hand — hand edits easily make the field definitions of the document and the script drift apart.
- The project already has a `pipeline.md` and the user comes with a similar request: read the existing `pipeline.md` first and only interview about the changed or missing parts; do not re-ask everything.
- The generated methods script reports "meta.json missing for some step", but the corresponding processing skill has clearly been run: most likely that processing skill's script did not write meta.json at the path/filename its own documentation promises (implementation and documentation out of sync); go back to that skill and check it, and do not add workaround logic to this script to guess other filenames.
