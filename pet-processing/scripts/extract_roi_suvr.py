#!/usr/bin/env python3
"""从配准到 PET/T1 空间的分区（dseg）里，逐 ROI 提取 SUVR 统计并写 CSV。

本 skill 的定量产物：cross-modal-registration 把某套 atlas 的分区传播到与 SUVR
同一空间（`space-pet_desc-<atlas>_dseg.nii.gz`），本脚本按分区标签逐区聚合 SUVR，
输出每个 ROI 的体素数、均值、标准差、中位数。可选再按复合 ROI 定义聚合一张表。

用法:
    python extract_roi_suvr.py <suvr.nii.gz> <dseg.nii.gz> <out.csv> \
        [--labels labels.tsv] [--min-voxels 10] \
        [--composite composite.json] [--composite-out composite.csv]

要求 <suvr> 与 <dseg> 已在同一空间（相同形状；affine 若不一致会告警，不自动重采样——
重采样分区标签属于配准职责，应在 cross-modal-registration 完成，不在本 skill 内做）。

--labels（可选，强烈建议提供，否则 region_name 只能用数字标签）支持三种格式，按内容自动识别：
  1. BIDS dseg TSV：带表头，含 `index` 与 `name`（或 `abbreviation`）列（制表符分隔）；
  2. FreeSurferColorLUT 风格：无表头，`# ` 注释，每行 `id name R G B A`（空白分隔）；
  3. JSON：`{"标签值": "区域名", ...}`。
标签值口径为**分区图像里的整数体素值**。注意有些 atlas（如 FSL Cerebellum）图像值 =
其 XML index + 1，需按该 atlas 约定把 labels 文件对到图像值，本脚本不替你做偏移猜测。

--composite（可选）：JSON，形如 {"复合区名": ["区域名A", "区域名B", ...]}，按 region_name
匹配后**按体素加权**合并各成员 ROI 的均值（等价于把成员 ROI 的体素并起来求均值，
不是对各 ROI 均值再取简单平均——后者会因 ROI 大小不同而有偏）。缺失的成员名会告警并跳过。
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
    """返回 {int 标签值: str 名称}。自动识别 JSON / BIDS-TSV / FreeSurfer-LUT。"""
    text = Path(path).read_text().strip()
    # 1) JSON
    if text[:1] in "{[":
        obj = json.loads(text)
        return {int(k): str(v) for k, v in obj.items()}
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header = lines[0].lower()
    # 2) BIDS dseg TSV：有表头且含 index/name 列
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
    # 3) FreeSurferColorLUT 风格：# 注释 + `id name R G B A`
    out = {}
    for ln in lines:
        if ln.lstrip().startswith("#"):
            continue
        parts = ln.split()
        if len(parts) >= 2 and parts[0].lstrip("-").isdigit():
            out[int(parts[0])] = parts[1]
    if not out:
        raise ValueError(f"无法解析 labels 文件（既非 JSON / BIDS-TSV / FreeSurfer-LUT）: {path}")
    return out


def extract(suvr_path, dseg_path, out_csv, labels_path=None, min_voxels=1):
    suvr, suvr_aff = load_canonical(suvr_path)
    dseg, dseg_aff = load_canonical(dseg_path)
    suvr = suvr.astype(np.float32)
    if suvr.shape != dseg.shape:
        raise ValueError(
            f"SUVR {suvr.shape} 与 dseg {dseg.shape} 形状不一致；分区须先由 "
            f"cross-modal-registration 配准/重采样到 SUVR 空间，本脚本不做重采样。"
        )
    if not np.allclose(suvr_aff, dseg_aff, atol=1e-3):
        print("警告: SUVR 与 dseg 的 affine 不完全一致（canonical 重排后比较），"
              "请确认二者确在同一空间。", file=sys.stderr)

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
    print(f"已写出 {len(rows)} 个 ROI 的 SUVR 统计: {out_csv}")
    return rows, label_to_mean


def write_composite(label_to_mean, composite_path, out_csv):
    """按 region_name 匹配，把成员 ROI 的体素并起来求加权均值。"""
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
            print(f"警告: 复合区 {cname!r} 缺少成员 {missing}（分区里没有对应 region_name），"
                  f"已按现有 {len(found)} 个成员计算。", file=sys.stderr)
        if den == 0:
            print(f"警告: 复合区 {cname!r} 无任何成员命中，跳过。", file=sys.stderr)
            continue
        rows.append({"composite_name": cname, "n_members": len(found),
                     "n_voxels": int(den), "mean_suvr": round(num / den, 4)})
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["composite_name", "n_members", "n_voxels", "mean_suvr"])
        w.writeheader()
        w.writerows(rows)
    print(f"已写出 {len(rows)} 个复合 ROI 的 SUVR: {out_csv}")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("suvr", help="SUVR 体积（与 dseg 同空间）")
    p.add_argument("dseg", help="分区标签图（整数标签，同空间）")
    p.add_argument("out_csv", help="逐 ROI SUVR 输出 CSV 路径")
    p.add_argument("--labels", default=None,
                   help="标签→名称查表（BIDS dseg.tsv / FreeSurferColorLUT / JSON），不传则用数字标签名")
    p.add_argument("--min-voxels", type=int, default=1, help="ROI 体素数下限，低于则跳过（默认 1）")
    p.add_argument("--composite", default=None, help="复合 ROI 定义 JSON（可选）")
    p.add_argument("--composite-out", default=None, help="复合 ROI 输出 CSV（配合 --composite）")
    args = p.parse_args()

    _, label_to_mean = extract(args.suvr, args.dseg, args.out_csv,
                                labels_path=args.labels, min_voxels=args.min_voxels)
    if args.composite:
        if not args.composite_out:
            args.composite_out = str(Path(args.out_csv).with_name("suvr_composite.csv"))
        write_composite(label_to_mean, args.composite, args.composite_out)


if __name__ == "__main__":
    main()
