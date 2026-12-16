#!/usr/bin/env bash
# Tensor scalar maps FA/MD/AD/RD - references/scalar-metrics.md.
# Key point: the tensor model is only valid at low b-values (≤1000-1500). For multi-shell data,
# extract the low-b shell before fitting; never fit all shells directly (SKILL core principle 3),
# otherwise FA/MD are systematically biased.
#
# Usage:
#   dwi_scalars.sh <preproc_dwi.nii.gz> <brain_mask.nii.gz> <outdir> <prefix> \
#       [--shells "0,1000"] [--nthreads N]
#     preproc_dwi needs .bval/.bvec with the same basename; --shells specifies the low b (including b0)
#     used for fitting; if omitted, b0 + the lowest non-zero shell are selected automatically.
# Outputs: <prefix>_model-tensor_param-{FA,MD,AD,RD}_dwimap.nii.gz, <prefix>_scalars_meta.json
set -euo pipefail
NTHR=8; SHELLS=""; POS=()
while [[ $# -gt 0 ]]; do case "$1" in
  --shells) SHELLS="$2"; shift 2;; --nthreads) NTHR="$2"; shift 2;;
  -*) echo "Unknown option $1" >&2; exit 2;; *) POS+=("$1"); shift;; esac; done
DWI="${POS[0]:-}"; MASK="${POS[1]:-}"; OUT="${POS[2]:-}"; PRE="${POS[3]:-}"
[[ -z "$DWI" || -z "$MASK" || -z "$OUT" || -z "$PRE" ]] && { echo "Missing arguments; see script header" >&2; exit 2; }
mkdir -p "$OUT"; work="$OUT/work_scalar"; mkdir -p "$work"
log="$OUT/${PRE}_scalars.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }
base="${DWI%.nii.gz}"; base="${base%.nii}"
mrconvert "$DWI" -fslgrad "$base.bvec" "$base.bval" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"

# Probe shells to decide which low b to use for fitting. arr=($(...)) is compatible with macOS's bundled bash 3.2 (no readarray)
SH=($(mrinfo "$work/dwi.mif" -shell_bvalues 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$'))
say "shell b-values: ${SH[*]}"
NZ=(); for b in "${SH[@]}"; do awk "BEGIN{exit !($b>150)}" && NZ+=("$b"); done
if [[ -z "$SHELLS" ]]; then
  if [[ ${#NZ[@]} -le 1 ]]; then
    lowb="${NZ[0]:-}"
    if [[ -n "$lowb" ]] && awk "BEGIN{exit !($lowb>1500)}"; then
      say "   [WARNING] Single-shell and high b ($lowb>1500): tensor scalar reliability is reduced; do not deliver as standard DTI metrics (scalar-metrics.md)."
    fi
    IN="$work/dwi.mif"; USED="all (single-shell)"
  else
    # Multi-shell: use b0 + the lowest non-zero shell
    minnz=$(printf '%s\n' "${NZ[@]}" | sort -n | head -1)
    say "   Multi-shell -> extracting low b: 0,$minnz for tensor fitting"
    dwiextract "$work/dwi.mif" "$work/lowb.mif" -shells "0,$minnz" -nthreads "$NTHR" -force -quiet 2>>"$log"
    IN="$work/lowb.mif"; USED="0,$minnz"
  fi
else
  say "   Extracting per --shells: $SHELLS"
  dwiextract "$work/dwi.mif" "$work/lowb.mif" -shells "$SHELLS" -nthreads "$NTHR" -force -quiet 2>>"$log"
  IN="$work/lowb.mif"; USED="$SHELLS"
fi

say "== dwi2tensor + tensor2metric (FA/MD/AD/RD) =="
dwi2tensor "$IN" "$work/tensor.mif" -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"
tensor2metric "$work/tensor.mif" \
  -fa  "$OUT/${PRE}_model-tensor_param-FA_dwimap.nii.gz" \
  -adc "$OUT/${PRE}_model-tensor_param-MD_dwimap.nii.gz" \
  -ad  "$OUT/${PRE}_model-tensor_param-AD_dwimap.nii.gz" \
  -rd  "$OUT/${PRE}_model-tensor_param-RD_dwimap.nii.gz" \
  -mask "$MASK" -nthreads "$NTHR" -force 2>>"$log"

cat > "$OUT/${PRE}_scalars_meta.json" <<EOF
{
  "model": "tensor (dwi2tensor)",
  "params": ["FA", "MD(ADC)", "AD", "RD"],
  "shell_bvalues_all": "${SH[*]}",
  "shells_used_for_fit": "$USED",
  "note": "Tensor is only valid at low b; multi-shell data fitted on low-b shells only (core principle 3)"
}
EOF
say "\n✓ Scalar maps done: $OUT/${PRE}_model-tensor_param-*.nii.gz (b used for fit: ${USED})"
