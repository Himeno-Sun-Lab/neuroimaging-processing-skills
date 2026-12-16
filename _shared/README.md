# _shared — development and maintenance tools (not distributed with the skills)

This directory holds the **development-time maintenance tools** for the whole skill suite. It **is not part of any skill's distribution package**, and must not be put into Claude's skills directory either. Its purpose is to keep the 8 skills consistent during maintenance while each skill stays self-contained when distributed.

## Files

- **conventions.md** — single source for the shared conventions. Day to day, edit only this file.
  - `missing-parameter-principle`: when a parameter is missing, ask or flag it; do not substitute a fixed value
  - `bids-output-contract`: BIDS output directory/naming contract (produced by dicom-to-nifti, consumed downstream)
  - `registration-derivatives-contract`: bidirectional registration transform contract (including fMRIPrep reuse)
  - `interpolation-methods`: choose the interpolation method by data type (nearest neighbor for discrete, linear for continuous, etc.)
  - `methods-text-prompt`: after a processing step completes, ask the user whether to generate methods text
  - `registration-similarity-qc-alert`: when the registration similarity metric is abnormally low, generate a three-view figure and prompt the user to check the raw data rather than just tuning parameters and rerunning
  - `long-task-monitoring`: long tasks need periodic progress checks so hangs do not go unnoticed
  - `toolchain-check`: the first time a project uses a toolchain, confirm it with the user and persist it to `.neuroimaging-tools.yaml`
  - `prefer-local-tool-docs`: when unsure how to use a tool, consult its local help docs instead of guessing from training knowledge/web searches

- **sync_conventions.py** — syncs each section of conventions.md inline into each skill's SKILL.md, between
  `<!-- CONVENTIONS:<id>:START -->` and `<!-- CONVENTIONS:<id>:END -->`.
  ```
  python3 sync_conventions.py --conventions conventions.md --root <skills parent dir>
  ```
  Idempotent: reports "no change" when the content is already identical.

- **check_references.py** — detects two kinds of problems: dangling references (the referenced file does not exist within this skill) and
  cross-skill references (pointing to a file inside another skill folder, which cannot be read at runtime).
  ```
  python3 check_references.py --root <skills parent dir>
  ```
  Only checks internal skill document references (.md cross-references, references//scripts//assets/ paths);
  data output filenames and external tool commands are ignored automatically.

## Typical Maintenance Workflow

1. To change a general convention → edit conventions.md → run sync_conventions.py → every skill that references the convention is updated in sync.
2. Adding a new skill, or a skill needs to reference a convention → put the corresponding START/END markers in its SKILL.md (the content can be left empty at first) → run sync_conventions.py to fill in the text.
3. After changing any skill → run check_references.py to confirm there are no dangling/cross-skill references.
4. Once everything checks out, repackage each skill for distribution.

## Why It Is Designed This Way

Even under "whole-suite distribution", each skill is kept self-contained (conventions are inlined rather than referenced across files), because at runtime each skill can only reliably read files inside its own folder -- even when packaged together, it cannot read files of a neighboring skill or of a parent directory at runtime. The markers + sync script let the two goals "single-source maintenance" and "self-contained distribution" hold at the same time.
