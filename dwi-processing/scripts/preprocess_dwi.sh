#!/usr/bin/env bash
# DWI 阶段一预处理：去噪 → 去 Gibbs → topup/eddy → 偏置场校正 → 脑掩膜 + mean b0
# 严格遵循 references/preprocessing.md 的顺序（去噪必须最先，SKILL 核心原则第 2 条）。
#
# 用法:
#   preprocess_dwi.sh <raw_dwi.nii.gz> <deriv_root> <sub-label> [选项]
#     <raw_dwi.nii.gz>  BIDS 原始 DWI，同名 .bval/.bvec/.json 需在同目录
#     <deriv_root>      derivatives/dwi-processing 根目录
#     <sub-label>       如 sub-002S0413
#   选项:
#     --ses <label>     session 标签（如 ses-01），有则进入 ses 子目录并加 _ses-
#     --rpe-b0 <file>   反相位编码 b0（AP/PA 对）；提供则做 topup，否则只做 eddy 并告警
#     --nthreads <N>    线程数（默认 8），同时用于 mrtrix -nthreads 与 eddy 的 OMP
#
# 产物（BIDS derivatives 命名）:
#   <sub>_desc-preproc_dwi.nii.gz (+ .bval/.bvec/.json)   预处理后 DWI
#   <sub>_desc-brain_mask.nii.gz                           脑掩膜
#   <sub>_space-dwi_desc-meanb0_dwi.nii.gz                 mean b0（供 T1→DWI 配准）
#   <sub>_desc-preproc_meta.json                           参数记录（供 methods-text）
# 另更新 <deriv_root>/sourcedata/dwi_status.tsv 的 preproc 阶段状态。
set -euo pipefail

RAW=""; DERIV=""; SUB=""; SES=""; RPE=""; NTHR=8
PYTHON="${PYTHON:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- 解析参数 ---
POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ses) SES="$2"; shift 2;;
    --rpe-b0) RPE="$2"; shift 2;;
    --nthreads) NTHR="$2"; shift 2;;
    -*) echo "未知选项: $1" >&2; exit 2;;
    *) POS+=("$1"); shift;;
  esac
done
RAW="${POS[0]:-}"; DERIV="${POS[1]:-}"; SUB="${POS[2]:-}"
[[ -z "$RAW" || -z "$DERIV" || -z "$SUB" ]] && { echo "缺少必需参数，见脚本头用法" >&2; exit 2; }
[[ -f "$RAW" ]] || { echo "找不到 DWI: $RAW" >&2; exit 1; }

export FSLOUTPUTTYPE=NIFTI_GZ
export OMP_NUM_THREADS="$NTHR"

# 同名 sidecar
base="${RAW%.nii.gz}"; base="${base%.nii}"
BVAL="$base.bval"; BVEC="$base.bvec"; JSON="$base.json"
for f in "$BVAL" "$BVEC" "$JSON"; do
  [[ -f "$f" ]] || { echo "缺少 sidecar: ${f} （DWI 需 .bval/.bvec/.json 齐全）" >&2; exit 1; }
done

# 输出目录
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

say "== [1/6] 去噪 dwidenoise（MP-PCA，必须最先）=="
mrconvert "$RAW" -fslgrad "$BVEC" "$BVAL" "$work/dwi.mif" -force -nthreads "$NTHR" -quiet 2>>"$log"
dwidenoise "$work/dwi.mif" "$work/den.mif" -noise "$work/noise.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [2/6] 去 Gibbs mrdegibbs =="
mrdegibbs "$work/den.mif" "$work/degibbs.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [3/6] topup+eddy（dwifslpreproc）=="
PARAMS_JSON="$work/pe_params.json"
if [[ -n "$RPE" ]]; then
  "$PYTHON" "$SCRIPT_DIR/prepare_pe_params.py" "$JSON" --rpe-b0 "$RPE" > "$PARAMS_JSON"
else
  "$PYTHON" "$SCRIPT_DIR/prepare_pe_params.py" "$JSON" > "$PARAMS_JSON"
fi
read PE_DIR READOUT HAS_RPE RSRC < <("$PYTHON" -c "import json;d=json.load(open('$PARAMS_JSON'));print(d['pe_dir'],d['readout_time'],d['has_rpe'],d['readout_source'])")
say "   pe_dir=$PE_DIR  readout_time=$READOUT ($RSRC)  has_rpe=$HAS_RPE"
# -scratch 显式指到 work 下，避免 dwifslpreproc 默认在当前工作目录建临时目录污染仓库
scratch="$work/fslpreproc_scratch"; mkdir -p "$scratch"
if [[ "$HAS_RPE" == "True" ]]; then
  dwifslpreproc "$work/degibbs.mif" "$work/preproc.mif" \
    -rpe_pair -se_epi "$RPE" -pe_dir "$PE_DIR" -readout_time "$READOUT" \
    -eddy_options " --slm=linear" -scratch "$scratch" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"
else
  say "   [告警] 无反相位编码 b0 → 只做 eddy，不做 topup；残余磁敏感畸变会留在数据中，"
  say "          影响后续配准与追踪（references/preprocessing.md 第 3 步的已知局限）。"
  dwifslpreproc "$work/degibbs.mif" "$work/preproc.mif" \
    -rpe_none -pe_dir "$PE_DIR" -readout_time "$READOUT" \
    -eddy_options " --slm=linear" -scratch "$scratch" -nthreads "$NTHR" -force 2>>"$log" | tee -a "$log"
fi

say "== [4/6] 偏置场校正 dwibiascorrect ants =="
dwibiascorrect ants "$work/preproc.mif" "$work/unbiased.mif" -bias "$work/bias.mif" -nthreads "$NTHR" -force 2>>"$log"

say "== [5/6] 脑掩膜 dwi2mask =="
dwi2mask "$work/unbiased.mif" "$work/mask.mif" -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== [6/6] mean b0 =="
dwiextract "$work/unbiased.mif" - -bzero -nthreads "$NTHR" -quiet 2>>"$log" \
  | mrmath - mean "$work/meanb0.mif" -axis 3 -nthreads "$NTHR" -force -quiet 2>>"$log"

say "== 导出 BIDS derivatives =="
mrconvert "$work/unbiased.mif" "$outdir/${prefix}_desc-preproc_dwi.nii.gz" \
  -export_grad_fsl "$outdir/${prefix}_desc-preproc_dwi.bvec" "$outdir/${prefix}_desc-preproc_dwi.bval" \
  -nthreads "$NTHR" -force -quiet 2>>"$log"
mrconvert "$work/mask.mif"   "$outdir/${prefix}_desc-brain_mask.nii.gz" -nthreads "$NTHR" -force -quiet 2>>"$log"
mrconvert "$work/meanb0.mif" "$outdir/${prefix}_space-dwi_desc-meanb0_dwi.nii.gz" -nthreads "$NTHR" -force -quiet 2>>"$log"

# meta.json（参数记录，供 methods-text）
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

# preproc sidecar：拷原始 json 作起点（下游可补 SkullStripped 等）
cp "$JSON" "$outdir/${prefix}_desc-preproc_dwi.json" 2>/dev/null || true

mark preproc done
say "\n✓ 预处理完成。输出在: $outdir"
say "  下一步：cross-modal-registration 用 ${prefix}_space-dwi_desc-meanb0_dwi.nii.gz 做 T1→DWI 配准并传播分区。"
