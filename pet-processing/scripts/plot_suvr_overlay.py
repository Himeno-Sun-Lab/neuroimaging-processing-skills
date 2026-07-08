#!/usr/bin/env python3
"""生成 SUVR 图叠加在 T1 上的多切片 QC 可视化（矢状/冠状/轴位），并在下方附一张
体素值分布直方图（标注阈值 threshold 与全脑均值 mean 的位置）。

用法:
    python plot_suvr_overlay.py <t1.nii.gz> <suvr.nii.gz> <output.png> \
        [--brain-mask mask.nii.gz] [--alpha 0.6] [--n-slices 9] \
        [--suvr-label SUVR] [--threshold 1.11] [--cmap PET|RdYlBu_r]

要求 T1 与 SUVR 已配准到同一空间（相同形状与 affine）。

**默认（推荐）方式**：底图传原始整颗 T1（未脑提取，保留颅骨/头皮做解剖参照），并用
--brain-mask 传入独立脑掩膜——底图显示全头、便于核查配准与解剖定位，而 SUVR 叠加、
色标窗宽、切片范围、直方图统计全部限定在脑掩膜内，脑外的配准/插值噪声不会被着色叠加、
也不会拉偏色标范围。若手头只有已脑提取的 T1（脑外体素为 0）、又没有单独掩膜，可省略
--brain-mask，脚本回退为拿"T1 非零区"当脑掩膜（底图即脑提取后的样子）；两种方式叠加/
统计口径一致，区别只在底图是否带颅外结构。

--threshold 是示踪剂的阳性截断值（如 AV45 全脑小脑参考的 1.11），仅用于在直方图上
画一条参考线并统计超阈体素占比。**不设默认值**：不传则不画阈值线（遵守"关键参数
缺失时不臆造"的核心原则，阈值随示踪剂/参考区/队列而变，不可写死）。全脑均值（mean）
永远从脑掩膜内实际数据算出并标注，不依赖阈值。
"""
import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np

# canonical (RAS+) 重排后，三个数组轴的解剖学含义固定：
# axis0 = L→R（矢状轴，垂直于此轴切片得到矢状面）
# axis1 = P→A（冠状轴，垂直于此轴切片得到冠状面）
# axis2 = I→S（轴位轴，垂直于此轴切片得到轴位面）
# 不能按数组形状的原始轴序猜测三视图对应关系——不同 NIfTI 文件的存储方向可能不同，
# 必须先用 nib.as_closest_canonical 统一重排，三个轴的解剖学含义才确定。
PLANES = [(0, "Sagittal"), (1, "Coronal"), (2, "Axial")]

# 可选 SUVR 色标。overlay/色标/直方图三处共用同一个，保证可对读。
CMAP_CHOICES = ("PET", "RdYlBu_r")


def resolve_cmap(name):
    """按名称返回 colormap。
    - PET   : 核医学常见 PET 彩虹标度（黑→蓝→青→绿→黄→橙→红→白），突出高摄取。
    - RdYlBu_r: 蓝→黄→红 发散标度（matplotlib 内置），低于/高于参考区两侧分色，
              适合以 1.0 为中心的 SUVR。
    """
    if name == "RdYlBu_r":
        return plt.cm.RdYlBu_r
    if name == "PET":
        return mcolors.LinearSegmentedColormap.from_list("PET", [
            (0.00, "#000000"), (0.12, "#00008f"), (0.25, "#0000ff"),
            (0.375, "#00ffff"), (0.50, "#00ff00"), (0.65, "#ffff00"),
            (0.80, "#ff8000"), (0.90, "#ff0000"), (1.00, "#ffffff"),
        ])
    raise ValueError(f"未知 colormap: {name!r}（可选 {CMAP_CHOICES}）")


def load_canonical(path):
    img = nib.as_closest_canonical(nib.load(str(path)))
    return np.asanyarray(img.dataobj).astype(np.float32), img.affine


def robust_window(values, lo=1, hi=99):
    values = values[np.isfinite(values)]
    if values.size == 0:
        return 0.0, 1.0
    return float(np.percentile(values, lo)), float(np.percentile(values, hi))


def slice_indices_in_bbox(mask, axis, n=9, margin_frac=0.08):
    """在脑组织实际占据的范围（而非整幅图像的范围）内取 n 个等间距切片索引。

    直接按图像整体尺寸等分（如 5%~95%）时，若脑组织没有充满整个视野（常见于未裁剪的
    原始 FOV），首尾几张切片会落在脑外空白区，QC 图里出现空白格。改为按脑掩膜的
    包围盒取切片，保证每张图都落在有意义的解剖范围内。
    """
    idx_along_axis = np.where(mask)[axis]
    if idx_along_axis.size == 0:
        size = mask.shape[axis]
        return [int(v) for v in np.linspace(0, size - 1, n)]
    lo, hi = int(idx_along_axis.min()), int(idx_along_axis.max())
    margin = int((hi - lo) * margin_frac)
    lo2, hi2 = lo + margin, hi - margin
    if hi2 <= lo2:
        lo2, hi2 = lo, hi
    return [int(v) for v in np.linspace(lo2, hi2, n)]


def overlay_rgba(slice_vals, cmap, vmin, vmax, brain_slice, alpha):
    """把 SUVR 切片映射为 RGBA，脑组织外强制透明（alpha=0）。

    若不按脑掩膜置零透明度，脑外的配准/插值噪声会跟脑内组织一起被着色叠加，
    整幅图会被这些噪声值主导的色标范围冲淡，看不出脑内真实的摄取分布对比。
    """
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    rgba = cmap(norm(slice_vals)).copy()
    rgba[..., 3] = np.where(brain_slice, alpha, 0.0)
    return rgba


def draw_histogram(ax, values, cmap, vmin, vmax, mean_val, threshold, suvr_label):
    """在 ax 上画脑内体素值分布直方图：柱子按值用 overlay 同一 cmap 上色，
    黄色实线标全脑均值，白色虚线标阈值（若提供）。

    色标归一化（vmin/vmax）与上方 overlay/colorbar 完全一致，使直方图柱色、
    脑图叠加色、色标三者对得上；均值线永远画，阈值线仅在传入 threshold 时画。
    """
    values = values[np.isfinite(values)]
    pad = (vmax - vmin) * 0.15
    lo, hi = vmin - pad, vmax + pad
    counts, edges = np.histogram(values, bins=80, range=(lo, hi))
    centers = (edges[:-1] + edges[1:]) / 2
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    ax.bar(centers, counts, width=edges[1] - edges[0],
           color=cmap(norm(centers)), alpha=0.95, linewidth=0)

    ax.axvline(mean_val, color="yellow", lw=1.6, ls="-", label=f"Mean = {mean_val:.3f}")
    title = f"{suvr_label} distribution (brain mask)"
    if threshold is not None:
        ax.axvline(threshold, color="white", lw=1.6, ls="--", label=f"Threshold = {threshold:g}")
        pos_pct = float((values >= threshold).sum()) / max(values.size, 1) * 100.0
        status = "POSITIVE" if mean_val >= threshold else "NEGATIVE"
        title += f"  |  >thr voxels: {pos_pct:.1f}%  |  {status}"

    ax.set_title(title, color="white", fontsize=10)
    ax.set_xlabel(suvr_label, color="white", fontsize=9)
    ax.set_ylabel("Voxel count", color="white", fontsize=9)
    ax.set_facecolor("black")
    ax.tick_params(colors="white", labelsize=8)
    for spine in ax.spines.values():
        spine.set_edgecolor("gray")
    ax.legend(fontsize=8, framealpha=0.3, labelcolor="white", facecolor="black", loc="upper right")


def plot_suvr_overlay(t1_path, suvr_path, out_path, brain_mask_path=None,
                       alpha=0.6, n_slices=9, suvr_label="SUVR", threshold=None,
                       cmap_name="PET"):
    t1, t1_affine = load_canonical(t1_path)
    suvr, suvr_affine = load_canonical(suvr_path)

    if t1.shape != suvr.shape:
        raise ValueError(
            f"T1 {t1.shape} 与 SUVR {suvr.shape} 形状不一致，需先配准到同一空间才能叠加显示"
        )
    if not np.allclose(t1_affine, suvr_affine, atol=1e-3):
        print(
            "警告: T1 与 SUVR 的 affine 不完全一致（已按 canonical 重排后比较），"
            "叠加位置可能有偏差，请确认二者确已配准到同一空间。",
            file=sys.stderr,
        )

    if brain_mask_path:
        mask, mask_affine = load_canonical(brain_mask_path)
        if mask.shape != t1.shape:
            raise ValueError(f"脑掩膜形状 {mask.shape} 与 T1 {t1.shape} 不一致")
        brain = mask > 0
    else:
        brain = t1 > 0

    t1_vmin, t1_vmax = robust_window(t1[brain], 1, 99)
    suvr_vmin, suvr_vmax = robust_window(suvr[brain], 1, 99)
    cmap = resolve_cmap(cmap_name)
    brain_vals = suvr[brain]
    brain_vals = brain_vals[np.isfinite(brain_vals)]
    mean_val = float(brain_vals.mean()) if brain_vals.size else 0.0

    # 布局：上半 3 行三视图切片（bottom=0.30 之上），下半一条通栏直方图（0.06~0.24），
    # 色标只覆盖切片区高度、不伸进直方图区。
    fig = plt.figure(figsize=(n_slices * 2.2, 10.0), facecolor="black")
    # 显式关闭布局引擎：若运行环境的 matplotlib 全局配置开启了 constrained_layout，
    # 它会重新接管所有 axes 的位置、无视下面手动设置的 GridSpec 边距，导致用
    # fig.add_axes 单独加的色标轴/直方图轴与图像重叠。
    fig.set_layout_engine(None)
    gs = fig.add_gridspec(
        3, n_slices, hspace=0.03, wspace=0.02,
        left=0.03, right=0.90, top=0.93, bottom=0.32,
    )

    for row, (axis, label) in enumerate(PLANES):
        indices = slice_indices_in_bbox(brain, axis, n=n_slices)
        for col, i in enumerate(indices):
            t1_sl = np.rot90(np.take(t1, i, axis=axis))
            suvr_sl = np.rot90(np.take(suvr, i, axis=axis))
            brain_sl = np.rot90(np.take(brain, i, axis=axis))
            ax = fig.add_subplot(gs[row, col])
            ax.imshow(t1_sl, cmap="gray", vmin=t1_vmin, vmax=t1_vmax,
                      interpolation="bilinear", aspect="equal")
            ax.imshow(
                overlay_rgba(suvr_sl, cmap, suvr_vmin, suvr_vmax, brain_sl, alpha),
                interpolation="bilinear", aspect="equal",
            )
            # 不用 ax.axis("off")：它会连同 y 轴一起隐藏，导致下面设的行标签
            # （Sagittal/Coronal/Axial）也一并消失。改为只关闭刻度和边框。
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)
            if col == 0:
                ax.set_ylabel(label, color="white", fontsize=10)

    # 色标：只覆盖切片区（top=0.93, bottom=0.32），不伸进下方直方图区。
    cax = fig.add_axes((0.92, 0.34, 0.014, 0.57))
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=mcolors.Normalize(suvr_vmin, suvr_vmax))
    cb = fig.colorbar(sm, cax=cax)
    cb.set_label(suvr_label, color="white", fontsize=10)
    cb.ax.yaxis.set_tick_params(color="white")
    plt.setp(cb.ax.yaxis.get_ticklabels(), color="white", fontsize=8)
    cb.outline.set_edgecolor("white")

    # 通栏直方图：与上方色标共用 suvr_vmin/vmax 归一化，柱色一致。
    ax_hist = fig.add_axes((0.06, 0.06, 0.84, 0.18))
    draw_histogram(ax_hist, brain_vals, cmap, suvr_vmin, suvr_vmax,
                   mean_val, threshold, suvr_label)

    thr_txt = f"  |  threshold {threshold:g}" if threshold is not None else ""
    fig.suptitle(
        f"{suvr_label} overlay on T1 (α={alpha})  |  "
        f"window {suvr_vmin:.2f}–{suvr_vmax:.2f} (brain-masked 1st–99th pct)  |  "
        f"mean {mean_val:.3f}{thr_txt}",
        color="white", fontsize=11, y=0.965,
    )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out), dpi=160, facecolor="black", bbox_inches="tight")
    plt.close(fig)
    print(f"QC 叠加图（含分布直方图）已保存: {out}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("t1", help="T1 图像路径（推荐传原始整颗 T1，配合 --brain-mask）")
    p.add_argument("suvr", help="SUVR 图路径（与 T1 同空间）")
    p.add_argument("output", help="输出 PNG 路径")
    p.add_argument("--brain-mask", default=None,
                   help="脑掩膜路径（推荐默认提供）：底图用整颗 T1、叠加/统计限定在此掩膜内；"
                        "不传则回退为拿 T1 非零区当掩膜（仅适用于已脑提取的 T1）")
    p.add_argument("--alpha", type=float, default=0.6, help="叠加透明度（默认 0.6）")
    p.add_argument("--n-slices", type=int, default=9, help="每个视图的切片数（默认 9）")
    p.add_argument("--suvr-label", default="SUVR", help="色标/直方图轴标签，如指明参考区")
    p.add_argument("--threshold", type=float, default=None,
                   help="示踪剂阳性阈值（如 AV45=1.11），仅用于直方图参考线与超阈占比；"
                        "不传则不画阈值线（不臆造默认值）")
    p.add_argument("--cmap", choices=CMAP_CHOICES, default="PET",
                   help="SUVR 色标：PET（核医学彩虹标度，默认）或 RdYlBu_r（蓝-黄-红发散，适合以参考区为中心的 SUVR）")
    args = p.parse_args()
    plot_suvr_overlay(
        args.t1, args.suvr, args.output,
        brain_mask_path=args.brain_mask, alpha=args.alpha,
        n_slices=args.n_slices, suvr_label=args.suvr_label, threshold=args.threshold,
        cmap_name=args.cmap,
    )


if __name__ == "__main__":
    main()
