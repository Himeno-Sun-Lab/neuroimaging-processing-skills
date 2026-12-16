#!/usr/bin/env bash
# DWI stage 1 preprocessing: denoising -> Gibbs removal -> topup/eddy -> bias field correction -> brain mask + mean b0
# Strictly follows the order in references/preprocessing.md (denoising must come first, SKILL core principle 2).
#
# Usage:
#   preprocess_dwi.sh <raw_dwi.nii.gz> <deriv_root> <sub-label> [options]
#     <raw_dwi.nii.gz>  BIDS raw DWI; .bval/.bvec/.json with the same basename must be in the same directory
#     <deriv_root>      derivatives/dwi-processing root directory
#     <sub-label>       e.g. sub-002S0413
#   Options:
#     --ses <label>     session label (e.g. ses-01); if given, outputs go into the ses subdirectory with _ses- added
#     --rpe-b0 <file>   reverse phase-encoding b0 (AP/PA pair); if given, topup is run, otherwise eddy only with a warning
#     --nthreads <N>    number of threads (default 8), used for both mrtrix -nthreads and eddy's OMP
#
# Outputs (BIDS derivatives naming):
#   <sub>_desc-preproc_dwi.nii.gz (+ .bval/.bvec/.json)   preprocessed DWI
#   <sub>_desc-brain_mask.nii.gz                           brain mask
#   <sub>_space-dwi_desc-meanb0_dwi.nii.gz                 mean b0 (for T1->DWI registration)
#   <sub>_desc-preproc_meta.json                           parameter record (for methods-text)
# Also updates the preproc stage status in <deriv_root>/sourcedata/dwi_status.tsv.
set -euo pipefail

RAW=""; DERIV=""; SUB=""; SES=""; RPE=""; NTHR=8
PYTHON="${PYTHON:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Parse arguments ---
POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ses) SES="$2"; shift 2;;
    --rpe-b0) RPE="$2"; shift 2;;
    --nthreads) NTHR="$2"; shift 2;;
    -*) echo "Unknown option: $1" >&2; exit 2;;
    *) POS+=("$1"); shift;;
  esac
done
RAW="${POS[0]:-}"; DERIV="${POS[1]:-}"; SUB="${POS[2]:-}"
[[ -z "$RAW" || -z "$DERIV" || -z "$SUB" ]] && { echo "Missing required arguments; see usage in script header" >&2; exit 2; }
[[ -f "$RAW" ]] || { echo "DWI not found: $RAW" >&2; exit 1; }

export FSLOUTPUTTYPE=NIFTI_GZ
export OMP_NUM_THREADS="$NTHR"

# Sidecars with the same basename
base="${RAW%.nii.gz}"; base="${base%.nii}"
BVAL="$base.bval"; BVEC="$base.bvec"; JSON="$base.json"
for f in "$BVAL" "$BVEC" "$JSON"; do
  [[ -f "$f" ]] || { echo "Missing sidecar: ${f} (DWI requires all of .bval/.bvec/.json)" >&2; exit 1; }
done

# Output directory
outdir="$DERIV/$SUB"; [[ -n "$SES" ]] && outdir="$outdir/$SES"; outdir="$outdir/dwi"
work="$outdir/work"; mkdir -p "$work"
prefix="$SUB"; [[ -n "$SES" ]] && prefix="${SUB}_${SES}"
log="$outdir/${prefix}_preproc.log"; : > "$log"
statusdir="$DERIV/sourcedata"; mkdir -p "$statusdir"
statustsv="$statusdir/dwi_status.tsv"
[[ -f "$statustsv" ]] || echo -e "subject\tsession\tstage\tstatus" > "$statustsv"
say(){ echo -e "$*" | tee -a "$log"; }
mark(){ # stage status
  grep -vP "^${SUB}\t${SES}\t$1\t" "$statustsv" > "$statustsv.tmp" 2>/dev/null || true
  mv "$statustsv.tmp" "$statustsv" 2>/dev/null || true
  echo -e "${SUB}\t${SES}\t$1\t$2" >> "$statustsv"
}
mark preproc in_progress

say "== [1/6] Denoising dwidenoise (MP-PCA, must be first) =="
mrconvert "$RAW" -fslgrad "$BVEC" "$BVAL" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"
dwidenoise "$work/dwi.mif" "$work/den.mif" -noise "$work/noise.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [2/6] Gibbs removal mrdegibbs =="
mrdegibbs "$work/den.mif" "$work/degibbs.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [3/6] topup+eddy (dwifslpreproc) =="
PARAMS_JSON="$work/pe_params.json"
if [[ -n "$RPE" ]]; then
  "$PYTHON" "$SCRIPT_DIR/prepare_pe_params.py" "$JSON" --rpe-b0 "$RPE" > "$PARAMS_JSON"
else
  "$PYTHON" "$SCRIPT_DIR/prepare_pe_params.py" "$JSON" > "$PARAMS_JSON"
fi
read PE_DIR READOUT HAS_RPE RSRC < <("$PYTHON" -c "import json;d=json.load(open('$PARAMS_JSON'));print(d['pe_dir'],d['readout_time'],d['has_rpe'],d['readout_source'])")
say "   pe_dir=$PE_DIR  readout_time=$READOUT ($RSRC)  has_rpe=$HAS_RPE"
# Point -scratch explicitly under work, so dwifslpreproc does not create its default temp directory in the current working directory and pollute the repo
scratch="$work/fslpreproc_scratch"; mkdir -p "$scratch"
if [[ "$HAS_RPE" == "True" ]]; then
  dwifslpreproc "$work/degibbs.mif" "$work/preproc.mif" \
    -rpe_pair -se_epi "$RPE" -pe_dir "$PE_DIR" -readout_time "$READOUT" \
    -eddy_options " --slm=linear" -scratch "$scratch" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"
else
  say "   [WARNING] No reverse phase-encoding b0 -> eddy only, no topup; residual susceptibility distortion remains in the data,"
  say "          affecting subsequent registration and tractography (known limitation, step 3 of references/preprocessing.md)."
  dwifslpreproc "$work/degibbs.mif" "$work/preproc.mif" \
    -rpe_none -pe_dir "$PE_DIR" -readout_time "$READOUT" \
    -eddy_options " --slm=linear" -scratch "$scratch" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"
fi

say "== [4/6] Bias field correction dwibiascorrect ants =="
dwibiascorrect ants "$work/preproc.mif" "$work/unbiased.mif" -bias "$work/bias.mif" -nthreads "$NTHR" -force 2>>"$log"

say "== [5/6] Brain mask dwi2mask =="
dwi2mask "$work/unbiased.mif" "$work/mask.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [6/6] mean b0 =="
dwiextract "$work/unbiased.mif" - -bzero -nthreads "$NTHR" -quiet 2>>"$log" \
  | mrmath - mean "$work/meanb0.mif" -axis 3 -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== Exporting BIDS derivatives =="
mrconvert "$work/unbiased.mif" "$outdir/${prefix}_desc-preproc_dwi.nii.gz" \
  -export_grad_fsl "$outdir/${prefix}_desc-preproc_dwi.bvec" "$outdir/${prefix}_desc-preproc_dwi.bval" \
  -nthreads "$NTHR" -force -quiet 2>>"$log"
mrconvert "$work/mask.mif"   "$outdir/${prefix}_desc-brain_mask.nii.gz" -nthreads "$NTHR" -force -quiet 2>>"$log"
mrconvert "$work/meanb0.mif" "$outdir/${prefix}_space-dwi_desc-meanb0_dwi.nii.gz" -nthreads "$NTHR" -force -quiet 2>>"$log"

# meta.json (parameter record, for methods-text)
shells=$(mrinfo "$work/unbiased.mif" -shell_bvalues 2>/dev/null | tr -s ' ')
cat > "$outdir/${prefix}_desc-preproc_meta.json" <<EOF
{
  "steps": ["dwidenoise(MP-PCA)", "mrdegibbs", "dwifslpreproc", "dwibiascorrect ants", "dwi2mask", "mean-b0"],
  "denoise": "dwidenoise -noise (noise map saved for QC)",
  "distortion_correction": $( [[ "$HAS_RPE" == "True" ]] && echo '"topup+eddy (rpe_pair)"' || echo '"eddy only (no rpe; susceptibility distortion NOT corrected)"' ),
  "pe_dir": "$PE_DIR",
  "readout_time": $READOUT,
  "readout_source": "$RSRC",
  "eddy_options": "--slm=linear",
  "bias_correction": "dwibiascorrect ants",
  "shell_bvalues": "$shells",
  "nthreads": $NTHR
}
EOF

# preproc sidecar: copy the raw json as a starting point (downstream may add SkullStripped etc.)
cp "$JSON" "$outdir/${prefix}_desc-preproc_dwi.json" 2>/dev/null || true

mark preproc done
say "\n✓ Preprocessing done. Outputs in: $outdir"
say "  Next step: cross-modal-registration uses ${prefix}_space-dwi_desc-meanb0_dwi.nii.gz for T1->DWI registration and parcellation propagation."
