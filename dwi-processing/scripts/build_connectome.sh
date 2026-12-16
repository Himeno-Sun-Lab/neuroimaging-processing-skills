#!/usr/bin/env bash
# Structural connectivity matrix: use the parcellation (dseg) propagated into DWI space as nodes
# and summarize the tractogram with SIFT2 weighting. See references/connectome.md. The parcellation
# has already been propagated into DWI space by cross-modal-registration with nearest neighbor;
# this skill **does not resample it again** and uses it directly as nodes.
#
# Usage:
#   build_connectome.sh --tck <tracks.tck> --weights <sift2.txt> \
#       --dseg <space-dwi_desc-<atlas>_dseg.nii.gz> --out <connectome.tsv> \
#       [--atlas <name>] [--assignments <file>] [--nthreads N]
#
# Note: the integer labels of --dseg must be consecutive node numbers (1..N). If a native FreeSurfer
#   aparc+aseg (non-consecutive labels) is passed, it must first be normalized to a node table by
#   cross-modal-registration/labelconvert; this script assumes the dseg is already a node-ready
#   parcellation (consistent with the SKILL convention).
#
# Edge weights are SIFT2-weighted streamline counts (-tck_weights_in), symmetric, zero diagonal.
# Other edge weight definitions (mean length, normalized by node volume, etc.) depend on the analysis
# purpose - if needed, modify the script and record it in meta.
set -euo pipefail
TCK=""; W=""; DSEG=""; OUTF=""; ATLAS="atlas"; ASSIGN=""; NTHR=8
while [[ $# -gt 0 ]]; do case "$1" in
  --tck) TCK="$2"; shift 2;; --weights) W="$2"; shift 2;;
  --dseg) DSEG="$2"; shift 2;; --out) OUTF="$2"; shift 2;;
  --atlas) ATLAS="$2"; shift 2;; --assignments) ASSIGN="$2"; shift 2;;
  --nthreads) NTHR="$2"; shift 2;; *) echo "Unknown option $1" >&2; exit 2;; esac; done
[[ -z "$TCK" || -z "$W" || -z "$DSEG" || -z "$OUTF" ]] && { echo "Missing --tck/--weights/--dseg/--out" >&2; exit 2; }
mkdir -p "$(dirname "$OUTF")"
[[ -z "$ASSIGN" ]] && ASSIGN="${OUTF%.tsv}_assignments.txt"
log="${OUTF%.tsv}.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }

say "== tck2connectome (SIFT2-weighted, symmetric, zero diagonal) =="
tck2connectome "$TCK" "$DSEG" "$OUTF" \
  -tck_weights_in "$W" -symmetric -zero_diagonal \
  -out_assignments "$ASSIGN" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"

# QC: check for empty rows (nodes with no connections)
NEMPTY=$(awk -F'[ ,\t]+' '{s=0; for(i=1;i<=NF;i++) s+=$i; if(s==0) c++} END{print c+0}' "$OUTF")
NNODES=$(awk 'END{print NR}' "$OUTF")
say "   n_nodes=$NNODES  fully empty rows (unconnected nodes)=$NEMPTY"
[[ "$NEMPTY" -gt 0 ]] && say "   [QC note] Empty nodes present: usually parcellation misaligned with DWI / lying in a signal dropout region / too few voxels in the node; see connectome.md."

cat > "${OUTF%.tsv}_meta.json" <<EOF
{
  "atlas": "$ATLAS",
  "edge_weight": "SIFT2-weighted streamline count (-tck_weights_in)",
  "symmetric": true,
  "zero_diagonal": true,
  "n_nodes": $NNODES,
  "n_empty_nodes": $NEMPTY,
  "node_order": "matches integer labels of dseg / _dseg.tsv (verify against node label table)",
  "assignments": "$(basename "$ASSIGN")"
}
EOF
say "\n✓ Connectivity matrix: $OUTF"
