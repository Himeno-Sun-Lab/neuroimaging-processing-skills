#!/usr/bin/env bash
# Fiber tracking: 5tt (ACT anatomical constraints) + iFOD2 probabilistic tracking + SIFT2 weighting - references/tractography.md.
#
# Usage:
#   run_tractography.sh --fod <wmfod.mif> --ref <meanb0.nii.gz> --select <N> \
#       --outdir <dir> --prefix <sub-xxx> [5tt source] [--nthreads N]
#
# --select <N> is the streamline count, **required, no default**: the count is a key parameter set by
#   research convention; do not pick a value unilaterally (SKILL core principle 4). Typically hundreds of thousands to tens of millions.
#
# 5tt source, choose one of three:
#   --5tt-dwi <5tt_in_dwi.mif>              5tt already in DWI space (skips generation and transform)
#   --aparc <aparc+aseg>  --transform <M>   generate 5tt (freesurfer) from the FreeSurfer parcellation, then transform to DWI
#   --t1 <T1.nii.gz>      --transform <M>   generate 5tt (fsl) from T1, then transform to DWI
# --transform <M> is the T1->DWI ANTs affine (0GenericAffine.mat) produced by cross-modal-registration.
#   5tt is a continuous multi-tissue probability image; transform it to DWI with **linear** interpolation (not nearest neighbor, references/tractography.md).
#   ⚠ Spatial consistency: --aparc must be in the **same space** as the T1 of --transform. FreeSurfer's
#   aparc+aseg is in conformed (256³ 1mm) space; if the registration transform was computed on the raw T1,
#   first resample aparc back to raw T1 space with `mri_label2vol --regheader --temp rawavg.mgz` before passing it
#   (this step is the responsibility of t1-t2-structural-processing / cross-modal-registration); otherwise
#   the mismatch between 5tt and the transform space causes global misalignment. Using --5tt-dwi with a 5tt already in DWI space is the safest.
#
# Outputs: <prefix>_tractography.tck, <prefix>_sift2_weights.txt, <prefix>_5tt_in_dwi.mif, 
#       <prefix>_tractography_meta.json
set -euo pipefail
FOD=""; REF=""; SEL=""; OUT=""; PRE=""; NTHR=8
FIVETT_DWI=""; APARC=""; T1=""; XFM=""
while [[ $# -gt 0 ]]; do case "$1" in
  --fod) FOD="$2"; shift 2;; --ref) REF="$2"; shift 2;;
  --select) SEL="$2"; shift 2;; --outdir) OUT="$2"; shift 2;;
  --prefix) PRE="$2"; shift 2;; --nthreads) NTHR="$2"; shift 2;;
  --5tt-dwi) FIVETT_DWI="$2"; shift 2;; --aparc) APARC="$2"; shift 2;;
  --t1) T1="$2"; shift 2;; --transform) XFM="$2"; shift 2;;
  *) echo "Unknown option $1" >&2; exit 2;; esac; done
[[ -z "$FOD" || -z "$REF" || -z "$OUT" || -z "$PRE" ]] && { echo "Missing --fod/--ref/--outdir/--prefix" >&2; exit 2; }
[[ -z "$SEL" ]] && { echo "[ERROR] --select is required: the streamline count is a key parameter with no default (core principle 4)" >&2; exit 2; }
mkdir -p "$OUT"; work="$OUT/work_track"; mkdir -p "$work"
log="$OUT/${PRE}_tractography.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }

# --- 1. 5tt into DWI space ---
FIVETT="$OUT/${PRE}_5tt_in_dwi.mif"; SRC=""
if [[ -n "$FIVETT_DWI" ]]; then
  say "== 5tt: using $FIVETT_DWI, already in DWI space =="
  mrconvert "$FIVETT_DWI" "$FIVETT" -force -nthreads "$NTHR" -quiet 2>>"$log"; SRC="premade"
else
  [[ -z "$XFM" ]] && { echo "[ERROR] --transform (T1->DWI ANTs affine) is required when generating 5tt from T1/aparc" >&2; exit 2; }
  if [[ -n "$APARC" ]]; then
    say "== 5tt: 5ttgen freesurfer (from aparc+aseg) =="
    5ttgen freesurfer "$APARC" "$work/5tt_T1.mif" -nthreads "$NTHR" -force 2>>"$log"; SRC="freesurfer"
  elif [[ -n "$T1" ]]; then
    say "== 5tt: 5ttgen fsl (from T1) =="
    5ttgen fsl "$T1" "$work/5tt_T1.mif" -nthreads "$NTHR" -force 2>>"$log"; SRC="fsl"
  else
    echo "[ERROR] One of --5tt-dwi, --aparc or --t1 must be specified" >&2; exit 2
  fi
  say "== 5tt -> DWI space (ANTs affine, linear interpolation; 5tt is a continuous probability image) =="
  mrconvert "$work/5tt_T1.mif" "$work/5tt_T1.nii.gz" -force -nthreads "$NTHR" -quiet 2>>"$log"
  antsApplyTransforms -d 3 -e 3 -i "$work/5tt_T1.nii.gz" -r "$REF" \
    -o "$work/5tt_dwi.nii.gz" -n Linear -t "$XFM" 2>>"$log"
  mrconvert "$work/5tt_dwi.nii.gz" "$FIVETT" -force -nthreads "$NTHR" -quiet 2>>"$log"
fi
5ttcheck "$FIVETT" 2>>"$log" || say "   [WARNING] 5ttcheck reported problems; visually inspect the 5tt tissue segmentation."

# --- 2. iFOD2 + ACT tracking ---
say "== tckgen iFOD2 + ACT + seed_dynamic, -select $SEL =="
TCK="$OUT/${PRE}_tractography.tck"
tckgen "$FOD" "$TCK" \
  -act "$FIVETT" -backtrack -seed_dynamic "$FOD" \
  -select "$SEL" -algorithm iFOD2 -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"

# --- 3. SIFT2 weighting ---
say "== tcksift2 =="
WEIGHTS="$OUT/${PRE}_sift2_weights.txt"
tcksift2 "$TCK" "$FOD" "$WEIGHTS" -act "$FIVETT" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"

NTRACK=$(tckinfo "$TCK" -count 2>/dev/null | awk -F: '/actual count/{gsub(/[^0-9]/,"",$2); print $2}')
cat > "$OUT/${PRE}_tractography_meta.json" <<EOF
{
  "algorithm": "iFOD2",
  "act": true,
  "5tt_source": "$SRC",
  "backtrack": true,
  "seeding": "seed_dynamic (FOD-based)",
  "select_streamlines": $SEL,
  "actual_streamlines": "${NTRACK:-unknown}",
  "sift2": "tcksift2 (per-streamline weights: ${PRE}_sift2_weights.txt)",
  "note": "Probabilistic tracking has inherent randomness; parameters are recorded in full to allow a reproducible description (core principle 4)"
}
EOF
say "\n✓ Tracking done: ${TCK} (${SEL} streamlines) + SIFT2 weights $WEIGHTS"
