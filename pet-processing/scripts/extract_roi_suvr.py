#!/usr/bin/env python3
"""Extract per-ROI SUVR statistics from a parcellation (dseg) registered to PET/T1 space and write a CSV.

This skill's quantitative output: cross-modal-registration propagates an atlas
parcellation into the same space as the SUVR image (`space-pet_desc-<atlas>_dseg.nii.gz`);
this script aggregates SUVR region by region over the parcellation labels and
outputs voxel count, mean, SD and median for each ROI. Optionally, a second table
is aggregated according to composite ROI definitions.

Usage:
    python extract_roi_suvr.py <suvr.nii.gz> <dseg.nii.gz> <out.csv> \
        [--labels labels.tsv] [--min-voxels 10] \
        [--composite composite.json] [--composite-out composite.csv]

<suvr> and <dseg> must already be in the same space (same shape; an affine mismatch
triggers a warning; no automatic resampling -- resampling parcellation labels is the
registration step's responsibility and belongs in cross-modal-registration, not in this skill).

--labels (optional, strongly recommended; otherwise region_name can only use numeric labels)
supports three formats, auto-detected from content:
  1. BIDS dseg TSV: with header, containing `index` and `name` (or `abbreviation`) columns (tab-separated);
  2. FreeSurferColorLUT style: no header, `# ` comments, one `id name R G B A` per line (whitespace-separated);
  3. JSON: `{"label value": "region name", ...}`.
Label values refer to the **integer voxel values in the parcellation image**. Note that for some
atlases (e.g. FSL Cerebellum) image value = XML index + 1; map the labels file to image values
according to that atlas's convention -- this script does not guess the offset for you.

--composite (optional): JSON of the form {"composite name": ["region name A", "region name B", ...]};
after matching by region_name, member ROI means are merged **voxel-weighted** (equivalent to
pooling the member ROIs' voxels and taking the mean, not a simple average of per-ROI means --
the latter is biased by differing ROI sizes). Missing member names trigger a warning and are skipped.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np


def load_canonical(path):
    img = nib.as_closest_canonical(nib.load(str(path)))
    return np.asanyarray(img.dataobj), img.affine


def parse_labels(path):
    """Return {int label value: str name}. Auto-detects JSON / BIDS-TSV / FreeSurfer-LUT."""
    text = Path(path).read_text().strip()
    # 1) JSON
    if text[:1] in "{[":
        obj = json.loads(text)
        return {int(k): str(v) for k, v in obj.items()}
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header = lines[0].lower()
    # 2) BIDS dseg TSV: has a header with index/name columns
    if ("index" in header) and ("\t" in lines[0]) and (("name" in header) or ("abbreviation" in header)):
        cols = lines[0].split("\t")
        cols_l = [c.strip().lower() for c in cols]
        i_idx = cols_l.index("index")
        i_name = cols_l.index("name") if "name" in cols_l else cols_l.index("abbreviation")
        out = {}
        for ln in lines[1:]:
            parts = ln.split("\t")
            if len(parts) > max(i_idx, i_name):
                out[int(float(parts[i_idx]))] = parts[i_name].strip()
        return out
    # 3) FreeSurferColorLUT style: # comments + `id name R G B A`
    out = {}
    for ln in lines:
        if ln.lstrip().startswith("#"):
            continue
        parts = ln.split()
        if len(parts) >= 2 and parts[0].lstrip("-").isdigit():
            out[int(parts[0])] = parts[1]
    if not out:
        raise ValueError(f"Cannot parse labels file (not JSON / BIDS-TSV / FreeSurfer-LUT): {path}")
    return out


def extract(suvr_path, dseg_path, out_csv, labels_path=None, min_voxels=1):
    suvr, suvr_aff = load_canonical(suvr_path)
    dseg, dseg_aff = load_canonical(dseg_path)
    suvr = suvr.astype(np.float32)
    if suvr.shape != dseg.shape:
        raise ValueError(
            f"SUVR {suvr.shape} and dseg {dseg.shape} shapes differ; the parcellation must first be "
            f"registered/resampled to SUVR space by cross-modal-registration; this script does not resample."
        )
    if not np.allclose(suvr_aff, dseg_aff, atol=1e-3):
        print("Warning: SUVR and dseg affines are not identical (compared after canonical reorientation); "
              "make sure both are really in the same space.", file=sys.stderr)

    labels_map = parse_labels(labels_path) if labels_path else {}
    dseg_int = np.rint(dseg).astype(np.int64)
    finite = np.isfinite(suvr)

    rows = []
    label_to_mean = {}
    for lab in sorted(int(v) for v in np.unique(dseg_int) if v != 0):
        m = (dseg_int == lab) & finite
        n = int(m.sum())
        if n < min_voxels:
            continue
        vals = suvr[m]
        name = labels_map.get(lab, f"label_{lab}")
        mean = float(vals.mean())
        rows.append({
            "region_id": lab,
            "region_name": name,
            "n_voxels": n,
            "mean_suvr": round(mean, 4),
            "std_suvr": round(float(vals.std()), 4),
            "median_suvr": round(float(np.median(vals)), 4),
        })
        label_to_mean[name] = (mean, n)

    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["region_id", "region_name", "n_voxels",
                                           "mean_suvr", "std_suvr", "median_suvr"])
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote SUVR statistics for {len(rows)} ROIs: {out_csv}")
    return rows, label_to_mean


def write_composite(label_to_mean, composite_path, out_csv):
    """Match by region_name and compute the voxel-weighted mean over the pooled member ROIs."""
    comp = json.loads(Path(composite_path).read_text())
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for cname, members in comp.items():
        num = den = 0.0
        found, missing = [], []
        for mname in members:
            if mname in label_to_mean:
                mean, n = label_to_mean[mname]
                num += mean * n
                den += n
                found.append(mname)
            else:
                missing.append(mname)
        if missing:
            print(f"Warning: composite {cname!r} is missing members {missing} (no matching region_name in the parcellation); "
                  f"computed from the {len(found)} members present.", file=sys.stderr)
        if den == 0:
            print(f"Warning: composite {cname!r} matched no members; skipped.", file=sys.stderr)
            continue
        rows.append({"composite_name": cname, "n_members": len(found),
                     "n_voxels": int(den), "mean_suvr": round(num / den, 4)})
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["composite_name", "n_members", "n_voxels", "mean_suvr"])
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote SUVR for {len(rows)} composite ROIs: {out_csv}")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("suvr", help="SUVR volume (same space as dseg)")
    p.add_argument("dseg", help="Parcellation label image (integer labels, same space)")
    p.add_argument("out_csv", help="Output CSV path for per-ROI SUVR")
    p.add_argument("--labels", default=None,
                   help="Label-to-name lookup table (BIDS dseg.tsv / FreeSurferColorLUT / JSON); if omitted, numeric label names are used")
    p.add_argument("--min-voxels", type=int, default=1, help="Minimum ROI voxel count; ROIs below it are skipped (default 1)")
    p.add_argument("--composite", default=None, help="Composite ROI definition JSON (optional)")
    p.add_argument("--composite-out", default=None, help="Composite ROI output CSV (used with --composite)")
    args = p.parse_args()

    _, label_to_mean = extract(args.suvr, args.dseg, args.out_csv,
                                labels_path=args.labels, min_voxels=args.min_voxels)
    if args.composite:
        if not args.composite_out:
            args.composite_out = str(Path(args.out_csv).with_name("suvr_composite.csv"))
        write_composite(label_to_mean, args.composite, args.composite_out)


if __name__ == "__main__":
    main()
