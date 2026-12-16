#!/usr/bin/env bash
# Response function estimation + CSD (algorithm chosen automatically by shell structure) - references/tractography.md.
# Single-shell -> tournier + single-tissue csd; multi-shell -> dhollander + msmt_csd + mtnormalise.
# Per SKILL core principle 3: probe the b-value structure before choosing the model; do not default to single/multi-shell.
#
# Usage:
#   estimate_fod.sh <preproc_dwi.nii.gz> <brain_mask.nii.gz> <outdir> <prefix> [--nthreads N]
#     preproc_dwi needs .bval/.bvec with the same basename in the same directory (outputs of preprocess_dwi.sh)
# Outputs:
#   <prefix>_wmfod.mif (for tracking; mtnormalise-normalized for multi-shell data)
#   multi-shell additionally produces <prefix>_gmfod.mif / <prefix>_csffod.mif
#   <prefix>_response_*.txt, <prefix>_fod_meta.json
set -euo pipefail
NTHR=8; POS=()
while [[ $# -gt 0 ]]; do case "$1" in
  --nthreads) NTHR="$2"; shift 2;; -*) echo "Unknown option $1" >&2; exit 2;;
  *) POS+=("$1"); shift;; esac; done
DWI="${POS[0]:-}"; MASK="${POS[1]:-}"; OUT="${POS[2]:-}"; PRE="${POS[3]:-}"
[[ -z "$DWI" || -z "$MASK" || -z "$OUT" || -z "$PRE" ]] && { echo "Missing arguments; see script header" >&2; exit 2; }
mkdir -p "$OUT"; log="$OUT/${PRE}_fod.log"; : > "$log"
say(){ echo -e "$*" | tee -a "$log"; }

base="${DWI%.nii.gz}"; base="${base%.nii}"
work="$OUT/work_fod"; mkdir -p "$work"
mrconvert "$DWI" -fslgrad "$base.bvec" "$base.bval" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"

# Probe shells (number of non-zero b-values). Uses arr=($(...)) rather than readarray/mapfile for compatibility with macOS's bundled bash 3.2
SH=($(mrinfo "$work/dwi.mif" -shell_bvalues 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$'))
NZ=0; for b in "${SH[@]}"; do awk "BEGIN{exit !($b>150)}" && NZ=$((NZ+1)); done
say "Detected shell b-values: ${SH[*]}  -> number of non-zero shells = $NZ"

if [[ "$NZ" -ge 2 ]]; then
  say "== Multi-shell -> dhollander + msmt_csd + mtnormalise =="
  dwi2response dhollander "$work/dwi.mif" \
    "$OUT/${PRE}_response_wm.txt" "$OUT/${PRE}_response_gm.txt" "$OUT/${PRE}_response_csf.txt" \
    -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
  dwi2fod msmt_csd "$work/dwi.mif" \
    "$OUT/${PRE}_response_wm.txt"  "$work/wmfod.mif" \
    "$OUT/${PRE}_response_gm.txt"  "$work/gmfod.mif" \
    "$OUT/${PRE}_response_csf.txt" "$work/csffod.mif" \
    -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
  mtnormalise "$work/wmfod.mif" "$OUT/${PRE}_wmfod.mif" \
    "$work/gmfod.mif" "$OUT/${PRE}_gmfod.mif" \
    "$work/csffod.mif" "$OUT/${PRE}_csffod.mif" \
    -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
  ALGO="dhollander + msmt_csd + mtnormalise"; NORM=true
else
  say "== Single-shell -> tournier + single-tissue csd (no mtnormalise; multi-tissue normalization not applicable) =="
  say "   Single-shell FODs are more prone to spurious peaks in gray matter/CSF; tracking relies on ACT constraints to suppress them (references/tractography.md)."
  dwi2response tournier "$work/dwi.mif" "$OUT/${PRE}_response_wm.txt" \
    -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
  dwi2fod csd "$work/dwi.mif" "$OUT/${PRE}_response_wm.txt" "$OUT/${PRE}_wmfod.mif" \
    -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
  ALGO="tournier + csd (single-shell single-tissue)"; NORM=false
fi

cat > "$OUT/${PRE}_fod_meta.json" <<EOF
{
  "shell_bvalues": "${SH[*]}",
  "nonzero_shells": $NZ,
  "algorithm": "$ALGO",
  "mtnormalise": $NORM,
  "wmfod": "${PRE}_wmfod.mif"
}
EOF
say "\n✓ FOD done: $OUT/${PRE}_wmfod.mif (algorithm: ${ALGO})"
