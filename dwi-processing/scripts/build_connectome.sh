#!/usr/bin/env bash
# 结构连接矩阵：用传播到 DWI 空间的分区(dseg)作节点，SIFT2 加权汇总 tractogram。
# references/connectome.md。分区已由 cross-modal-registration 用最近邻传到 DWI 空间，
# 本 skill **不再重采样它**，直接作节点。
#
# 用法:
#   build_connectome.sh --tck <tracks.tck> --weights <sift2.txt> \
#       --dseg <space-dwi_desc-<atlas>_dseg.nii.gz> --out <connectome.tsv> \
#       [--atlas <name>] [--assignments <file>] [--nthreads N]
#
# 说明：--dseg 的整数标签需为连续节点编号（1..N）。若传入的是原生 FreeSurfer
#   aparc+aseg（标签非连续），应先由 cross-modal-registration/labelconvert 归一为节点表；
#   本脚本假定 dseg 已是节点就绪的分区（与 SKILL 约定一致）。
#
# 边权重用 SIFT2 加权 streamline 数（-tck_weights_in），对称、去对角。
# 其它边权重定义（平均长度、按节点体积归一化等）取决于分析目的——如需请改脚本并记入 meta。
set -euo pipefail
TCK=""; W=""; DSEG=""; OUTF=""; ATLAS="atlas"; ASSIGN=""; NTHR=8
while [[ $# -gt 0 ]]; do case "$1" in
  --tck) TCK="$2"; shift 2;; --weights) W="$2"; shift 2;;
  --dseg) DSEG="$2"; shift 2;; --out) OUTF="$2"; shift 2;;
  --atlas) ATLAS="$2"; shift 2;; --assignments) ASSIGN="$2"; shift 2;;
  --nthreads) NTHR="$2"; shift 2;; *) echo "未知选项 $1" >&2; exit 2;; esac; done
[[ -z "$TCK" || -z "$W" || -z "$DSEG" || -z "$OUTF" ]] && { echo "缺 --tck/--weights/--dseg/--out" >&2; exit 2; }
mkdir -p "$(dirname "$OUTF")"
[[ -z "$ASSIGN" ]] && ASSIGN="${OUTF%.tsv}_assignments.txt"
log="${OUTF%.tsv}.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }

say "== tck2connectome（SIFT2 加权，对称，去对角）=="
tck2connectome "$TCK" "$DSEG" "$OUTF" \
  -tck_weights_in "$W" -symmetric -zero_diagonal \
  -out_assignments "$ASSIGN" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"

# QC：空行（无连接节点）检查
NEMPTY=$(awk -F'[ ,\t]+' '{s=0; for(i=1;i<=NF;i++) s+=$i; if(s==0) c++} END{print c+0}' "$OUTF")
NNODES=$(awk 'END{print NR}' "$OUTF")
say "   节点数=$NNODES  全空行(无连接)节点数=$NEMPTY"
[[ "$NEMPTY" -gt 0 ]] && say "   [QC 提示] 有空节点：常为分区与 DWI 未对齐/落在信号缺失区/节点体素太少，见 connectome.md。"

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
say "\n✓ 连接矩阵：$OUTF"
