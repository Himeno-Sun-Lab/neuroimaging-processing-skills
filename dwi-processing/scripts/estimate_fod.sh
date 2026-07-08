#!/usr/bin/env bash
# 响应函数估计 + CSD（按 shell 结构自动选择算法）——references/tractography.md。
# 单壳 → tournier + 单组织 csd；多壳 → dhollander + msmt_csd + mtnormalise。
# 按 SKILL 核心原则第 3 条：先探查 b 值结构再选模型，不默认单/多壳。
#
# 用法:
#   estimate_fod.sh <preproc_dwi.nii.gz> <brain_mask.nii.gz> <outdir> <prefix> [--nthreads N]
#     preproc_dwi 需同名 .bval/.bvec 在同目录（preprocess_dwi.sh 的产物）
# 产物:
#   <prefix>_wmfod.mif（追踪用；多壳时为 mtnormalise 归一化后）
#   多壳另有 <prefix>_gmfod.mif / <prefix>_csffod.mif
#   <prefix>_response_*.txt、<prefix>_fod_meta.json
set -euo pipefail
NTHR=8; POS=()
while [[ $# -gt 0 ]]; do case "$1" in
  --nthreads) NTHR="$2"; shift 2;; -*) echo "未知选项 $1" >&2; exit 2;;
  *) POS+=("$1"); shift;; esac; done
DWI="${POS[0]:-}"; MASK="${POS[1]:-}"; OUT="${POS[2]:-}"; PRE="${POS[3]:-}"
[[ -z "$DWI" || -z "$MASK" || -z "$OUT" || -z "$PRE" ]] && { echo "缺参数，见脚本头" >&2; exit 2; }
mkdir -p "$OUT"; log="$OUT/${PRE}_fod.log"; : > "$log"
say(){ echo -e "$*" | tee -a "$log"; }

base="${DWI%.nii.gz}"; base="${base%.nii}"
work="$OUT/work_fod"; mkdir -p "$work"
mrconvert "$DWI" -fslgrad "$base.bvec" "$base.bval" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"

# 探查 shell（非零 b 值个数）。用 arr=($(...)) 而非 readarray/mapfile，兼容 macOS 自带 bash 3.2
SH=($(mrinfo "$work/dwi.mif" -shell_bvalues 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$'))
NZ=0; for b in "${SH[@]}"; do awk "BEGIN{exit !($b>150)}" && NZ=$((NZ+1)); done
say "探查到 shell b 值: ${SH[*]}  → 非零 shell 数 = $NZ"

if [[ "$NZ" -ge 2 ]]; then
  say "== 多壳 → dhollander + msmt_csd + mtnormalise =="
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
  say "== 单壳 → tournier + 单组织 csd（无 mtnormalise，多组织归一化不适用）=="
  say "   单壳 FOD 在灰质/CSF 更易有虚假峰，追踪时依赖 ACT 约束抑制（references/tractography.md）。"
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
say "\n✓ FOD 完成：$OUT/${PRE}_wmfod.mif （算法：${ALGO}）"
