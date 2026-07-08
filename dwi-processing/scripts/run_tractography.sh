#!/usr/bin/env bash
# 纤维追踪：5tt（ACT 解剖约束）+ iFOD2 概率追踪 + SIFT2 加权 —— references/tractography.md。
#
# 用法:
#   run_tractography.sh --fod <wmfod.mif> --ref <meanb0.nii.gz> --select <N> \
#       --outdir <dir> --prefix <sub-xxx> [5tt 来源] [--nthreads N]
#
# --select <N> 是 streamline 数，**必填、无默认**：数量是关键参数、随研究惯例定，
#   不擅自设值（SKILL 核心原则第 4 条）。常用几十万~千万。
#
# 5tt 来源三选一：
#   --5tt-dwi <5tt_in_dwi.mif>              已在 DWI 空间的 5tt（跳过生成与变换）
#   --aparc <aparc+aseg>  --transform <M>   从 FreeSurfer 分区生成 5tt(freesurfer)，再变换到 DWI
#   --t1 <T1.nii.gz>      --transform <M>   从 T1 生成 5tt(fsl)，再变换到 DWI
# --transform <M> 为 cross-modal-registration 产出的 T1→DWI ANTs 仿射（0GenericAffine.mat）。
#   5tt 是连续多组织概率图，变换到 DWI 用**线性**插值（不是最近邻，references/tractography.md）。
#   ⚠ 空间一致性：--aparc 必须与 --transform 的 T1 处于**同一空间**。FreeSurfer 的
#   aparc+aseg 在 conformed（256³ 1mm）空间，若配准变换是在原始 T1 上算的，需先把
#   aparc 用 `mri_label2vol --regheader --temp rawavg.mgz` 重采样回原始 T1 空间再传入
#   （这一步属 t1-t2-structural-processing / cross-modal-registration 的职责）；否则
#   5tt 与变换空间不符会整体错位。已在 DWI 空间的 5tt 直接用 --5tt-dwi 最稳妥。
#
# 产物: <prefix>_tractography.tck、<prefix>_sift2_weights.txt、<prefix>_5tt_in_dwi.mif、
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
  *) echo "未知选项 $1" >&2; exit 2;; esac; done
[[ -z "$FOD" || -z "$REF" || -z "$OUT" || -z "$PRE" ]] && { echo "缺 --fod/--ref/--outdir/--prefix" >&2; exit 2; }
[[ -z "$SEL" ]] && { echo "[错误] --select 必填：streamline 数是关键参数，不设默认（核心原则第 4 条）" >&2; exit 2; }
mkdir -p "$OUT"; work="$OUT/work_track"; mkdir -p "$work"
log="$OUT/${PRE}_tractography.log"; : > "$log"; say(){ echo -e "$*" | tee -a "$log"; }

# --- 1. 5tt 到 DWI 空间 ---
FIVETT="$OUT/${PRE}_5tt_in_dwi.mif"; SRC=""
if [[ -n "$FIVETT_DWI" ]]; then
  say "== 5tt：使用已在 DWI 空间的 $FIVETT_DWI =="
  mrconvert "$FIVETT_DWI" "$FIVETT" -force -nthreads "$NTHR" -quiet 2>>"$log"; SRC="premade"
else
  [[ -z "$XFM" ]] && { echo "[错误] 从 T1/aparc 生成 5tt 时需 --transform（T1→DWI ANTs 仿射）" >&2; exit 2; }
  if [[ -n "$APARC" ]]; then
    say "== 5tt：5ttgen freesurfer（从 aparc+aseg）=="
    5ttgen freesurfer "$APARC" "$work/5tt_T1.mif" -nthreads "$NTHR" -force 2>>"$log"; SRC="freesurfer"
  elif [[ -n "$T1" ]]; then
    say "== 5tt：5ttgen fsl（从 T1）=="
    5ttgen fsl "$T1" "$work/5tt_T1.mif" -nthreads "$NTHR" -force 2>>"$log"; SRC="fsl"
  else
    echo "[错误] 需指定 --5tt-dwi 或 --aparc 或 --t1" >&2; exit 2
  fi
  say "== 5tt → DWI 空间（ANTs 仿射，线性插值；5tt 是连续概率图）=="
  mrconvert "$work/5tt_T1.mif" "$work/5tt_T1.nii.gz" -force -nthreads "$NTHR" -quiet 2>>"$log"
  antsApplyTransforms -d 3 -e 3 -i "$work/5tt_T1.nii.gz" -r "$REF" \
    -o "$work/5tt_dwi.nii.gz" -n Linear -t "$XFM" 2>>"$log"
  mrconvert "$work/5tt_dwi.nii.gz" "$FIVETT" -force -nthreads "$NTHR" -quiet 2>>"$log"
fi
5ttcheck "$FIVETT" 2>>"$log" || say "   [告警] 5ttcheck 报告问题，请目视核查 5tt 组织分层。"

# --- 2. iFOD2 + ACT 追踪 ---
say "== tckgen iFOD2 + ACT + seed_dynamic，-select $SEL =="
TCK="$OUT/${PRE}_tractography.tck"
tckgen "$FOD" "$TCK" \
  -act "$FIVETT" -backtrack -seed_dynamic "$FOD" \
  -select "$SEL" -algorithm iFOD2 -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"

# --- 3. SIFT2 加权 ---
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
  "note": "概率追踪有固有随机性；参数已完整记录以保证可复现说明（核心原则第 4 条）"
}
EOF
say "\n✓ 追踪完成：${TCK} （${SEL} streamlines）+ SIFT2 权重 $WEIGHTS"
