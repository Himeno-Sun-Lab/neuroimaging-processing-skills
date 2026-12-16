# Multimodal Neuroimaging Skill Suite

A set of Claude Code / Agent Skills for multimodal neuroimaging processing, covering the full workflow from raw DICOM to the methods text of a paper. It contains 8 skills, distributed together as one suite.

## The 8 Skills

| # | Skill | Responsibility |
|---|-------|------|
| 1 | `dicom-to-nifti` | DICOM→NIfTI conversion, organized into strict BIDS, PHI de-identification, modality detection from the header |
| 2 | `t1-t2-structural-processing` | FreeSurfer recon-all segmentation and parcellation, T2/FLAIR-assisted pial refinement, lesion/malformation handling |
| 3 | `cross-modal-registration` | Cross-modal registration hub, bidirectional transforms (native space↔MNI), reuse of fMRIPrep transforms |
| 4 | `dwi-processing` | MRtrix3 diffusion preprocessing, CSD, probabilistic tractography, structural connectivity, tensor scalars, fiber bundles |
| 5 | `pet-processing` | Static/dynamic PET, SUVR quantification, tau/amyloid reference regions, optional PVC |
| 6 | `fmri-processing` | fMRIPrep preprocessing + Nilearn functional connectivity (no MATLAB needed), primarily resting state |
| 7 | `batch-queue-management` | Snakemake batch orchestration, local/HPC scheduling, checkpoint resume, QC gate summaries |
| 8 | `neuroimaging-methods-text` | Reads each step's meta/status to generate paper methods text (bilingual Chinese/English), collects tool versions and references |

## Processing Chain and Data Flow

```
dicom-to-nifti (BIDS raw)
   ├─→ t1-t2-structural (parcellation) ────────────────────┐
   ├─→ dwi preprocessing (stage 1, mean b0) ───────────────┤
   ├─→ pet preprocessing (stage 1, reference image) ───────┼─→ cross-modal-registration (bidirectional transforms, parcellation propagation)
   └─→ fMRIPrep (reuses FreeSurfer, built-in registration) ┘              │
                                                            ┌─────────────┴──────────────────────────────────────┐
                                                            ▼                                                    ▼
                                               dwi connectivity (stage 2)                          pet quantification (stage 2)
   fMRI functional connectivity (MNI, standard atlases) ── bidirectional transforms for cross-modal comparison ──┘

batch-queue-management: orchestrates all of the above with Snakemake, scales out to batches of patients, manages dependencies/scheduling/resume/QC summaries
neuroimaging-methods-text: reads each step's meta.json/*_status.tsv and generates methods text
```

Key design points:
- **BIDS throughout**: every skill consumes/produces strict BIDS or BIDS Derivatives; data is passed between skills via the file system.
- **DWI/PET and registration form a round trip**: preprocessing→registration→connectivity/quantification; the DAG in `batch-queue-management` correctly expresses this non-linear order.
- **Native space + MNI space, bidirectional**: DWI tractography and PET quantification are in native space; fMRI is in MNI space; cross-modal comparisons are carried over via bidirectional transforms.
- **Every step has logging and checkpoint resume**: each processing skill produces `sourcedata/*_status.tsv`, supporting batch checkpoint resume and QC gates.

## Installation (Claude Code / Agent Skills)

Install the 8 skills together as one suite. Put each skill folder into a skills directory:
- Global: `~/.claude/skills/`
- Or per project: `<project>/.claude/skills/`

That is, put `dicom-to-nifti/`, `t1-t2-structural-processing/` ... all 8 folders in there. After restarting the session, each skill triggers automatically according to its description.

Each skill is self-contained (no cross-skill file references; shared conventions are inlined), so it also works when installed alone; but they are designed to work together, so installing the whole suite is recommended.

## Project Toolchain Configuration (generated on first use)

The first time any processing skill runs on a given project, the skill first confirms with you the toolchain it will use -- **especially the Python environment** (by default a dedicated conda/mamba environment is recommended, avoiding the system Python, Homebrew Python and FSL's bundled Python unless you explicitly ask for one) -- and then writes the confirmed result to two places:

- **`<project>/.neuroimaging-tools.yaml`**: structured toolchain configuration (conda environment, path and version of each tool, containers, hardware/resource settings). It is the single source of truth shared by this skill suite; all skills and scripts read from it. See `batch-queue-management/assets/neuroimaging-tools.yaml.template` for the template.
- **A short pointer in `<project>/CLAUDE.md` (or AGENT.md)**: because Claude automatically reads CLAUDE.md at the start of every new conversation in that project, this pointer tells every later conversation to look up the confirmed environment in `.neuroimaging-tools.yaml` instead of asking again.

After that: configuration exists and is complete → read and use it directly; missing or lacking entries → only then confirm again. These two files are your **project data**, not part of the skills; they travel with the project and do not go into the skills directory.

## External Tools the Skills Depend On

These are neuroimaging packages the skill content assumes are already installed in your environment (the skills themselves do not install them):
- dcm2niix / dcm2bids (conversion)
- FreeSurfer (structural segmentation)
- ANTs, FSL (registration, underlying DWI preprocessing)
- MRtrix3 (DWI)
- fMRIPrep (fMRI preprocessing, requires a Docker/Singularity container)
- Nilearn, Python (fMRI connectivity, scripts)
- Snakemake (batch orchestration)
- PETPVC (PET partial volume correction, if enabled)

## Development and Maintenance (the _shared directory, not distributed with the skills)

`_shared/` holds maintenance tools; it **is not part of any skill's distribution package**, so do not put it into the skills directory.

- `conventions.md`: single source for the 8 shared conventions
  1. `missing-parameter-principle` — when a parameter is missing, ask or flag it; do not use a fixed value
  2. `bids-output-contract` — BIDS output directory/naming contract
  3. `registration-derivatives-contract` — bidirectional registration transform contract
  4. `interpolation-methods` — interpolation methods (chosen by data type)
  5. `methods-text-prompt` — after processing completes, ask whether to generate methods text
  6. `long-task-monitoring` — check at intervals while long tasks run; flag and report hangs promptly
  7. `prefer-local-tool-docs` — when a tool does not work, consult its local help docs first instead of guessing from training knowledge/the web; report to the user only after confirming it is unusable
  8. `toolchain-check` — the first time each skill runs on a project, confirm the toolchain (especially the Python environment: default conda/mamba, avoid system/brew/FSL python) and persist it to the project configuration file `.neuroimaging-tools.yaml`, so later conversations can look it up without asking again
- `sync_conventions.py`: syncs the contents of conventions.md inline into the marker regions of each skill
- `check_references.py`: detects dangling references and cross-skill file references

Maintenance workflow:
1. Change a convention → edit `conventions.md`, run `python3 sync_conventions.py --conventions conventions.md --root <skills parent dir>`
2. After adding/changing a skill → run `python3 check_references.py --root <skills parent dir>` to confirm there are no dangling/cross-skill references
3. In each skill's SKILL.md, the content between `<!-- CONVENTIONS:xxx:START/END -->` is auto-synced inline text; do not edit it by hand (edit the source)

## Delivery Audit Results (this review)

- ✓ Independent distributability: 8/8 with no dangling references and no cross-skill file references
- ✓ Shared convention sync: 8/8 consistent with the single source (8 conventions)
- ✓ Markers closed in pairs: all paired
- ✓ frontmatter: 8/8 have both name+description; name matches the folder name
- ✓ Logging output: each of the 6 processing skills has its own distinctly named `*_status.tsv` + checkpoint resume mechanism; the orchestration skill has a `batch_summary.tsv` summary; the methods skill reads upstream logs (needs none of its own)
- ✓ Long-task monitoring: processing skills and the orchestration skill all include periodic in-run checks (heartbeat/progress monitoring), flagging and reporting hangs
- ✓ Multithreading acceleration: each processing skill documents per-tool multithreading (FreeSurfer -openmp/-parallel, MRtrix -nthreads, eddy GPU, fMRIPrep --nprocs, ANTs thread variables); the orchestration layer makes the global trade-off "parallel subjects × per-task threads/memory ≤ hardware"
- ✓ Hardware detection: the orchestration skill auto-detects CPU/memory/GPU locally, and on HPC queries the scheduler and asks the user; if detection fails or information is insufficient, it asks
- ✓ Tool availability: all skills follow "when a tool does not work, consult local help docs first, do not guess from training knowledge/the web, report to the user only after confirming it is unusable"
- ✓ Toolchain check and project configuration: the first time each skill runs on a project, it confirms the toolchain (especially the Python environment: default conda/mamba, avoid system/brew/FSL python), persists it to `.neuroimaging-tools.yaml` at the project root (template in batch-queue-management/assets/), and points to it from the project's CLAUDE.md/AGENT.md, so later conversations do not ask again
- ✓ zip self-containment: 8/8 have SKILL.md at the root, no _shared leakage
- ✓ Package freshness: 8/8 zips match the source directories
