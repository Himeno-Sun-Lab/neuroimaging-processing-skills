#!/usr/bin/env python3
"""从 BIDS DWI 的 JSON sidecar 提取 dwifslpreproc 需要的相位编码方向与读出时间。

用法:
    python prepare_pe_params.py <dwi.json> [--rpe-b0 <反相编码b0.nii.gz>]

以 JSON 打印到 stdout：{"pe_dir","readout_time","readout_source","has_rpe","rpe_b0"}。
供 preprocess_dwi.sh 读取后拼 dwifslpreproc 的 -pe_dir / -readout_time / -rpe_* 参数。

设计遵循 SKILL 核心原则第 1 条「关键参数缺失不臆造」：
- **PhaseEncodingDirection 缺失 → 非零退出并报错**。相位编码方向决定畸变校正朝哪个方向做，
  方向错会让校正朝反方向进行、结果看似完成实则错误，绝不能猜（i/j/k 各有 + / -，无从默认）。
- TotalReadoutTime 缺失时按顺序回退：EffectiveEchoSpacing×(ReconMatrixPE−1) 估算 → 若仍缺，
  且**没有反相编码数据**（只做 eddy、不做 topup，读出时间不参与几何校正）时用相对值 0.05
  并在 readout_source 标注 "fallback-relative"；若**有** rpe（要做 topup），读出时间缺失会
  影响场图尺度，此时同样报错要求补齐。readout_source 字段全程透明标注来源。
"""
import argparse
import json
import sys
from pathlib import Path


def load_json(p):
    return json.loads(Path(p).read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dwi_json", help="BIDS DWI 的 .json sidecar")
    ap.add_argument("--rpe-b0", default=None, help="反相位编码 b0（AP/PA 对），有则做 topup")
    args = ap.parse_args()

    meta = load_json(args.dwi_json)
    has_rpe = bool(args.rpe_b0) and Path(args.rpe_b0).exists()

    pe = meta.get("PhaseEncodingDirection")
    if not pe:
        sys.stderr.write(
            "[错误] JSON 缺少 PhaseEncodingDirection —— 相位编码方向决定畸变校正方向，不可猜测。\n"
            "请提供带该字段的 sidecar，或按核心原则第 1 条向用户确认后手工补齐。\n")
        sys.exit(1)

    rt = meta.get("TotalReadoutTime")
    source = "TotalReadoutTime"
    if rt is None:
        ees = meta.get("EffectiveEchoSpacing")
        npe = meta.get("ReconMatrixPE") or meta.get("PhaseEncodingSteps")
        if ees and npe:
            rt = float(ees) * (int(npe) - 1)
            source = "estimated:EffectiveEchoSpacing*(ReconMatrixPE-1)"
        elif not has_rpe:
            rt = 0.05
            source = "fallback-relative(0.05, no-topup)"
        else:
            sys.stderr.write(
                "[错误] 要做 topup 但 JSON 缺少 TotalReadoutTime 且无法估算（缺 EffectiveEchoSpacing/ReconMatrixPE）。\n"
                "topup 需要读出时间来定场图尺度，请补齐后再跑。\n")
            sys.exit(1)

    out = {"pe_dir": pe, "readout_time": rt, "readout_source": source,
           "has_rpe": has_rpe, "rpe_b0": args.rpe_b0 if has_rpe else None}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
