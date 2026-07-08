#!/usr/bin/env bash
# 张量标量图 FA/MD/AD/RD —— references/scalar-metrics.md。
# 关键：张量模型只在低 b 值有效（≤1000–1500）。多壳数据先提取低 b shell 再拟合，
# 不能对全部 shell 直接拟合（SKILL 核心原则第 3 条），否则 FA/MD 系统性偏差。
#
# 用法:
#   dwi_scalars.sh <preproc_dwi.nii.gz> <brain_mask.nii.gz> <outdir> <prefix> \
#       [--shells "0,1000"] [--nthreads N]
#     preproc_dwi 需同名 .bval/.bvec；--shells 指定用于拟合的低 b（含 b0），
#     不给则自动取 b0 + 最低非零 shell。
# 产物: <prefix>_model-tensor_param-{FA,MD,AD,RD}_dwimap.nii.gz、<prefix>_scalars_meta.json
set -euo pipefail
NTHR=8; SHELLS=""; POS=()
while [[ $# -gt 0 ]]; do case "$1" in
  --shells) SHELLS="$2"; shift 2;; --nthreads) NTHR="$2"; shift 2;;
  -*) echo "未知选项 $1" >&2; exit 2;; *) POS+=("$1"); shift;; esac; done
DWI="${POS[0]:-}"; MASK="${POS[1]:-}"; OUT="${POS[2]:-}"; PRE="${POS[3]:-}"
[[ -z "$DWI" || -z "$MASK" || -z "$OUT" || -z "$PRE" ]] && { echo "缺参数，见脚本头" >&2; exit 2; }
mkdir -p "$OUT"; work="$OUT/work_scalar"; mkdir -p "$work"
log="$OUT/${PRE}_scalars.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }
base="${DWI%.nii.gz}"; base="${base%.nii}"
mrconvert "$DWI" -fslgrad "$base.bvec" "$base.bval" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"

# 探查 shell，决定拟合用的低 b。arr=($(...)) 兼容 macOS 自带 bash 3.2（无 readarray）
SH=($(mrinfo "$work/dwi.mif" -shell_bvalues 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$'))
say "shell b 值: ${SH[*]}"
NZ=(); for b in "${SH[@]}"; do awk "BEGIN{exit !($b>150)}" && NZ+=("$b"); done
if [[ -z "$SHELLS" ]]; then
  if [[ ${#NZ[@]} -le 1 ]]; then
    lowb="${NZ[0]:-}"
    if [[ -n "$lowb" ]] && awk "BEGIN{exit !($lowb>1500)}"; then
      say "   [告警] 单壳且为高 b（$lowb>1500）：张量标量可靠性下降，不宜当标准 DTI 指标直接交付（scalar-metrics.md）。"
    fi
    IN="$work/dwi.mif"; USED="all (single-shell)"
  else
    # 多壳：取 b0 + 最低非零 shell
    minnz=$(printf '%s\n' "${NZ[@]}" | sort -n | head -1)
    say "   多壳 → 提取低 b: 0,$minnz 用于张量拟合"
    dwiextract "$work/dwi.mif" "$work/lowb.mif" -shells "0,$minnz" -nthreads "$NTHR" -force -quiet 2>>"$log"
    IN="$work/lowb.mif"; USED="0,$minnz"
  fi
else
  say "   按 --shells 提取: $SHELLS"
  dwiextract "$work/dwi.mif" "$work/lowb.mif" -shells "$SHELLS" -nthreads "$NTHR" -force -quiet 2>>"$log"
  IN="$work/lowb.mif"; USED="$SHELLS"
fi

say "== dwi2tensor + tensor2metric（FA/MD/AD/RD）=="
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
  "note": "张量只在低 b 有效；多壳仅用低 b shell 拟合（核心原则第 3 条）"
}
EOF
say "\n✓ 标量图完成：$OUT/${PRE}_model-tensor_param-*.nii.gz （拟合用 b: ${USED}）"
