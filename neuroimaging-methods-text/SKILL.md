---
name: neuroimaging-methods-text
description: "Generates neuroimaging methods text for papers (Chinese and/or English, as prose paragraphs + parameter tables), automatically collecting tool version numbers and recommended references. Triggers: write methods / methods section, methods part, describe the processing pipeline, software version citation, references, reproducibility description; and when the user confirms after a processing step completes that methods text should be generated. Reads the meta.json (parameters) and *_status.tsv (status/sample) produced at each step by this skill set, covering DICOM conversion, structural segmentation, cross-modal registration, DWI, PET, and fMRI. The generated text is strictly based on the parameters actually recorded and never fabricates unrecorded values."
---

# Neuroimaging Methods Text Generation

Turn the parameters and status recorded at each step by this skill set into a methods description ready for a paper (Chinese/English, prose paragraphs + parameter tables), with tool versions and references attached.

## Data sources (only write what was recorded; never fabricate)

Methods text must be based on the data actually recorded by each processing skill. **Never fabricate unrecorded parameter values** (this is the bottom line of academic integrity, and it echoes the principle "report missing parameters truthfully, never guess"):
- Each skill's `derivatives/<skill>/sourcedata/*_status.tsv`: sample size, number of subjects/sessions, number of and reasons for QC exclusions.
- The `meta.json` produced by each skill: the specific parameters of that step (e.g. tractography streamline count, SUVR reference region, denoising scheme, atlas, etc.).
- `batch_summary.tsv` from `batch-queue-management` (if present): overall sample flow and exclusions.

Reading these means reading the **data files** produced by each skill, which is normal data flow (not reading another skill's docs). If a parameter is not recorded in meta/status, **do not fill in a number based on field convention**: mark "this parameter was not recorded; needs user input" in the text, and ask the user to provide it or go back to the corresponding step to record it. Never fabricate a specific value and pass it off as measured.

## Core principles (must follow)

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**When a key parameter is missing, ask the user or explicitly return "missing"; never substitute a fixed value.** Unless the value is a recognized convention in the field (a documented standard convention such as "most scanners default to interleaved acquisition order"), never fill in a number, pick a direction, or invent a default path ad hoc just to make the pipeline run. When a conventional value is used, explicitly note "assumed by convention" in the output so that downstream steps and the user can see it is an assumption rather than a measured value. It is better to stop the current case, add it to the pending list and ask than to quietly continue with a guessed value -- this kind of silent filling is the most dangerous, because downstream analysis results will look normal yet be wrong, and it is very hard to discover afterwards. Every phrase of the form "fill in from the protocol/raw data" means "if it can be looked up, use the value found; if not, ask the user or flag it as missing", not "if it cannot be found, estimate one".
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **Describe only the steps actually performed, with measured parameter values.** Write what is read from meta.json/status. Mark unrecorded parameters as pending; never fabricate (see "Data Sources"). Do not describe steps that were not executed (e.g. if PVC was not done, do not write that PVC was done).
3. **Software versions and references must be accurate.** Methods require citing software versions and the corresponding literature. Read version numbers from the meta.json record or the actual environment; never write a version number from memory (a wrong version misleads reproduction). Give recommended citations, but they need user verification (see `references/citations.md`).
4. **Language and form follow the user's request for that run.** Chinese, English, or bilingual; prose paragraphs / parameter table / both, as the user specifies for that run. If not specified, ask; do not default to one.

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

## Standard workflow

### Step 1: Determine scope and form
Clarify (or extract from the user's request): which steps to generate for (a single step / the whole chain), language (Chinese / English / bilingual), and form (prose paragraphs / parameter table / both). Ask if missing (core principle 4).

### Step 2: Collect parameters and sample
Read the meta.json and *_status.tsv of the relevant steps and extract parameters, sample size, and exclusions. Register missing parameters as "pending"; never fabricate.

### Step 3: Collect tool versions and references
Collect the versions of the tools used from the version records in meta.json or the actual environment; give the recommended references for each tool per `references/citations.md`, marked as needing user verification.

### Step 4: Generate the text
Organize the methods prose (and/or parameter table) using each section's template, in the requested language. For how to write each section and its key points, see the corresponding file under `references/`. After generating, explicitly list the items "pending user confirmation/input" (missing parameters, reference verification, anything "assumed by convention").

## Methods writing for each section
- DICOM conversion, de-identification, BIDS: `references/section-conversion.md`
- Structural segmentation (FreeSurfer, T1/T2, lesion handling): `references/section-structural.md`
- Cross-modal registration (bidirectional, fMRIPrep reuse): `references/section-registration.md`
- DWI (preprocessing, CSD, tractography, connectivity, scalars): `references/section-dwi.md`
- PET (SUVR, reference region, PVC, static/dynamic): `references/section-pet.md`
- fMRI (fMRIPrep, denoising, functional connectivity): `references/section-fmri.md`
- Tool versions and references: `references/citations.md`

## Output
Deliver the generated methods text as a document (Markdown or a format the user requests), containing:
- The methods body (prose paragraphs, in Chinese/English as needed).
- Parameter table (if requested).
- Tool version table + recommended reference list (marked as pending verification).
- A "pending confirmation/input" checklist: unrecorded parameters, references to verify, items assumed by convention.

## Relationship to other skills
- This skill is the downstream wrap-up of the processing skills: it reads their meta/status to generate text. It does not modify any processing results; it only describes them.
- After a processing skill completes, it asks the user (via the shared convention) whether to generate methods text; the user agreeing triggers this skill. This skill can also be triggered independently (the user proactively wants to write methods).

## Troubleshooting
- A parameter cannot be written / shows as pending: that step's meta.json did not record it; go back to the corresponding processing skill to confirm whether everything was recorded, or ask the user to provide it. Never fabricate.
- Version number uncertain: read it from the actual runtime environment or meta.json; do not guess. If it cannot be read, mark it as pending.
- Inconsistent Chinese/English terminology: follow the field's standard terminology, keep parameter-table values identical between Chinese and English, and in bilingual mode make sure both versions describe the same actual pipeline.
