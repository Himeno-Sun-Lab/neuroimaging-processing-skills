# pipeline_config structure and pipeline.md format

All answers collected in the interview are first organized into the structured configuration below (internal, not shown directly to the user), which then separately drives
`pipeline.md` (filled in manually, following the skeleton of `assets/pipeline_template.md`) and the methods script
(consumed by `scripts/generate_methods_script.py`). Both outputs share the same data source, so the same decision is never
described inconsistently.

## pipeline_config structure

```json
{
  "study_name": "Short name of the study/project",
  "created": "YYYY-MM-DD",
  "goal": "One or two sentences describing the analysis goal",
  "modalities": ["anat", "dwi", "pet", "fmri"],
  "scope": "single-subject | batch",
  "steps": [
    {
      "skill": "dicom-to-nifti",
      "decisions": {
        "multi_run_same_modality": "e.g.: keep both MPRAGE/MPRAGE_SENSE2 within the same session as run-1/run-2",
        "defacing": "yes | no | tbd",
        "defacing_reason": "Why this was decided",
        "session_structure": "single | multi",
        "deid_scheme": "De-identification coding scheme"
      }
    },
    {"skill": "t1-t2-structural-processing", "decisions": {"recon_all": true, "lesion_handling": false, "t2_pial": false, "multi_run_t1_strategy": "..."}},
    {"skill": "cross-modal-registration", "decisions": {"atlas": "...", "atlas_reason": "...", "target_spaces": ["dwi","pet"], "mni_bidirectional": false}},
    {"skill": "dwi-processing", "decisions": {"has_rpe_b0": false, "expected_shell": "single-shell b=1000", "goal": "tractography+connectome | scalars-only | both", "streamline_count": 10000, "bundles_needed": []}},
    {"skill": "pet-processing", "decisions": {"tracer": "AV45 (amyloid)", "acquisition": "static", "reference_region": "whole cerebellum", "pvc": false, "composite_roi": null}},
    {"skill": "fmri-processing", "decisions": {"task_or_rest": "rest", "denoise_strategy": "...", "connectivity_space": "MNI | native", "atlas": "..."}},
    {"skill": "batch-queue-management", "decisions": {"sample_size": "...", "backend": "...", "qc_gates": [...], "retry_policy": "..."}}
  ],
  "methods_text": {
    "language": "zh | en | zh+en",
    "form": "paragraph | table | paragraph+table",
    "citation_style": "Submission journal style or unspecified-need-user-check",
    "include_todo_checklist": true
  },
  "open_items": [
    {"step": "dwi-processing", "item": "streamline_count", "note": "Not yet decided by the user, to be filled in"}
  ]
}
```

`steps` only contains the parts the study actually involves (no PET means no `pet-processing` entry; if `scope` is
`single-subject` there is no `batch-queue-management` entry). `open_items` collects decisions the user could not answer
during the interview and explicitly left blank; `pipeline.md` must list these verbatim as to-dos, and must not quietly delete them from `decisions`
as if they had never been asked.

## pipeline.md format

Fill in using the skeleton of `assets/pipeline_template.md`; the overall structure is fixed as:

1. Title + generation date
2. Study overview (modalities, goal, scope)
3. Processing pipeline (listed in `steps` order; for each step: which skill, the confirmed key decisions — list only the decision outcome and a one-sentence
   "why", no command lines)
4. TBD items (list `open_items` verbatim, including who needs to come back to fill them in and when)
5. Methods text generation (language/form, script path, usage)

`pipeline.md` is a **decision record** for humans and agents to read, not an operations manual — concrete commands and parameter syntax always follow each processing
skill's own `SKILL.md`/`references/`/`scripts/`; `pipeline.md` only answers "which branch this study chose",
and does not repeat operational details other skills have already written; duplicating them makes the two sides easily drift apart when either is changed.
