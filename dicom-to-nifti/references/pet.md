# PET (pet): conversion notes and multi-tracer handling

The BIDS specification for PET (BIDS-PET) was incorporated into the standard relatively late, and its field requirements are stricter than for MR, especially for tracer and radioactivity information.

## BIDS naming
- `sub-<label>[_ses-<label>]_trc-<tracer>_pet.nii.gz`
- The `trc-<tracer>` entity identifies the tracer; **use the full compound name**, kept uniform and consistent across the entire dataset. Note: BIDS entity labels allow only alphanumerics, so **do not add hyphens** within the compound name.
  - tau class (flortaucipir / AV1451): `trc-tau18FAV1451`
  - amyloid class (florbetapir / AV45): `trc-beta18FAV45`; PIB: `trc-beta11CPIB`
  - FDG (if any): `trc-18FFDG`
- Prefix semantics: amyloid uses `beta` (amyloid-beta), tau uses `tau`, so downstream can tell the pathological protein type at a glance, followed by radionuclide + compound code.
- Downstream distinguishes tau vs amyloid analyses by this `trc-` label. In the dcm2bids configuration, map it automatically from the tracer information in the header (the `Radiopharmaceutical` tag, `(0018,0031)`), rather than relying on the sequence name.

## Tracer/modality identification: do not trust folder/sequence names; adjudicate by a trust ladder

**Folder names and sequence names often do not match the actual tracer/modality** (manual naming during download/archiving is error-prone): in practice, directories named with `AV45`/`FBB`/`Tau` have been found to actually contain FDG, and ones named `Tau` have turned out to be amyloid. Always identify by header/metadata, not by directory name. Evidence, from least to most trustworthy:

1. **Folder name / sequence name (SeriesDescription)** — least trustworthy; use only as a clue.
2. **DICOM free-text field** (`Radiopharmaceutical (0018,0031)`) — can be mistyped by the site; more trustworthy than directory names but not the final word.
3. **DICOM structured code sequence** (`RadiopharmaceuticalCodeSequence`) — usually more reliable than free text, but **can also be mis-mapped by the site** (an early dynamic block has been seen coded as Florbetapir while actually being Florbetaben).
4. **Authoritative metadata/manifest shipped with the dataset** — highest. Its form varies by archive: LONI **IDA** `idaSearch_*.csv`/collection manifests (ADNI, PPMI, etc.), **BIDS** `participants.tsv`/`*_scans.tsv`/sidecars, **NDA** image03, XNAT catalogs, etc. When an accompanying manifest exists, it is the final arbiter.
5. **Cross-validation with physical acquisition parameters** — independent evidence that corroborates the above: injected dose and acquisition window are a **tracer fingerprint** (florbetapir/AV45 ≈370 MBq, 50–60 min post-injection; florbetaben/FBB ≈300 MBq, 90–110 min; tau flortaucipir/AV1451 ≈75–105 min). Note that `FrameReferenceTime` is a **time relative to the series**; the true "time post-injection" must be computed as `AcquisitionTime − RadiopharmaceuticalStartTime`. A single injection (same injection time + dose) cannot involve two tracers — use this to identify which block is mislabeled.

**On conflict**: do not guess, and do not silently trust any one layer; escalate to a higher layer for adjudication (especially the dataset's accompanying manifest) + corroborate with physical parameters, and record the basis for the decision in the log/sidecar. When the dataset has **no** accompanying manifest, fall back to cross-checking the DICOM header + physical parameters; if it still cannot be confirmed, mark it `needs_review` and hand it to the user — never contaminate downstream with a possibly wrong label (the tracer is a statistical covariate; a wrong label makes results look normal while actually being wrong).

## Must check after conversion

### 1. Decay correction
Radioactive tracers decay over time, and whether intensity values are decay-corrected directly affects SUVR quantification. Confirm that `ImageDecayCorrected` and `ImageDecayCorrectionTime` are present and correct in the sidecar. If the raw data is uncorrected but downstream assumes it is corrected, SUVR will be systematically biased.

### 2. Frame timing
Dynamic PET (multi-frame) needs per-frame timing information for modeling or windowed summation. BIDS-PET requires the sidecar to provide `FrameTimesStart` and `FrameDuration`. These are often hidden in DICOM private tags, and dcm2niix may not extract them fully by default — after conversion, always check that the number of frames matches the length of the timing arrays. For static scans (single-frame SUVR) this requirement is looser, but recording the acquisition window is still recommended.

### 3. Radioactivity and injection information
BIDS-PET requires (for quantification and methods description): `TracerName`, `TracerRadionuclide`, `InjectedRadioactivity`, `InjectedMass`, `MolarActivity`, `InjectionStart`. These mostly come from scan records or DICOM dose tags. **If they cannot be found, ask the user for the original values from the scan sheet/PACS record, or mark them as missing in the sidecar/log; never substitute fixed values such as an "industry-typical dose" for the same class of tracer** — fields like `InjectedRadioactivity` directly affect SUVR computation, and a wrong value is more dangerous than an empty one, because the error is carried as real data all the way into the analysis results.

## Integration with downstream
- `cross-modal-registration` registers the T1 anatomical parcellation to PET space for extracting regional tracer uptake.
- When `pet-processing` computes SUVR, **the reference region depends on the tracer**: amyloid commonly uses cerebellar gray matter; tau commonly uses cerebellar gray matter or a pons/white-matter reference — these are widely accepted conventions in the field, and `pet-processing` may use them as a default starting point, but must still confirm with the user that the chosen reference region fits their study protocol, rather than fixing one without explanation. This step belongs to `pet-processing`'s analysis logic, but the conversion stage must ensure the `trc-` label is accurate, otherwise downstream will choose the wrong reference region.
- Multiple tracers for the same subject: make sure tau and amyloid scans are correctly distinguished by `trc-` and (if applicable) `ses-`; do not mix them up.

## De-identification notes
PET is often acquired together with CT (for attenuation correction); if the CT covers the head the face can be reconstructed, so include it in de-identification (see the defacing discussion in `anat.md` in the same directory).
