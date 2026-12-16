#!/usr/bin/env python3
"""Extract the phase-encoding direction and readout time needed by dwifslpreproc from a BIDS DWI JSON sidecar.

Usage:
    python prepare_pe_params.py <dwi.json> [--rpe-b0 <reverse_pe_b0.nii.gz>]

Prints JSON to stdout: {"pe_dir","readout_time","readout_source","has_rpe","rpe_b0"}.
Read by preprocess_dwi.sh to assemble the -pe_dir / -readout_time / -rpe_* arguments of dwifslpreproc.

Designed according to SKILL core principle 1, "never invent missing key parameters":
- **Missing PhaseEncodingDirection -> exit non-zero with an error.** The phase-encoding direction determines
  the direction of distortion correction; a wrong direction makes the correction go the opposite way, so the
  result looks complete but is actually wrong. Never guess (i/j/k each have + / -; there is no sensible default).
- If TotalReadoutTime is missing, fall back in order: estimate as EffectiveEchoSpacing×(ReconMatrixPE−1) -> if
  still missing and there is **no reverse phase-encoding data** (eddy only, no topup; the readout time does not
  enter the geometric correction), use the relative value 0.05 and label readout_source "fallback-relative";
  if there **is** rpe (topup will run), a missing readout time affects the field map scaling, so error out and
  require it to be supplied. The readout_source field transparently records the source in all cases.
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
    ap.add_argument("dwi_json", help="BIDS DWI .json sidecar")
    ap.add_argument("--rpe-b0", default=None, help="reverse phase-encoding b0 (AP/PA pair); if given, topup is run")
    args = ap.parse_args()

    meta = load_json(args.dwi_json)
    has_rpe = bool(args.rpe_b0) and Path(args.rpe_b0).exists()

    pe = meta.get("PhaseEncodingDirection")
    if not pe:
        sys.stderr.write(
            "[ERROR] JSON is missing PhaseEncodingDirection - the phase-encoding direction determines the distortion correction direction and must not be guessed.\n"
            "Provide a sidecar with this field, or fill it in manually after confirming with the user per core principle 1.\n")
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
                "[ERROR] topup is requested but the JSON lacks TotalReadoutTime and it cannot be estimated (missing EffectiveEchoSpacing/ReconMatrixPE).\n"
                "topup needs the readout time to scale the field map; supply it and rerun.\n")
            sys.exit(1)

    out = {"pe_dir": pe, "readout_time": rt, "readout_source": source,
           "has_rpe": has_rpe, "rpe_b0": args.rpe_b0 if has_rpe else None}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
