#!/usr/bin/env python3
"""Generate a multi-slice QC visualization of the SUVR image overlaid on T1
(sagittal/coronal/axial), with a voxel value distribution histogram below
(marking the threshold and the whole-brain mean).

Usage:
    python plot_suvr_overlay.py <t1.nii.gz> <suvr.nii.gz> <output.png> \
        [--brain-mask mask.nii.gz] [--alpha 0.6] [--n-slices 9] \
        [--suvr-label SUVR] [--threshold 1.11] [--cmap PET|RdYlBu_r]

T1 and SUVR must already be registered to the same space (same shape and affine).

**Default (recommended) approach**: pass the original whole-head T1 as the underlay (not
skull-stripped, keeping skull/scalp as anatomical reference) and pass a separate brain mask via
--brain-mask -- the underlay shows the whole head, making it easy to check registration and
anatomical localization, while the SUVR overlay, colormap window, slice range and histogram
statistics are all restricted to the brain mask, so registration/interpolation noise outside the
brain is neither colored in the overlay nor allowed to skew the colormap range. If you only have a
skull-stripped T1 (voxels outside the brain = 0) and no separate mask, you may omit
--brain-mask; the script then falls back to using the "nonzero T1 region" as the brain mask (the
underlay looks skull-stripped). Both approaches use the same overlay/statistics definitions; the
only difference is whether the underlay includes extracranial structures.

--threshold is the tracer's positivity cutoff (e.g. 1.11 for AV45 with a whole-cerebellum
reference), used only to draw a reference line on the histogram and to compute the fraction of
suprathreshold voxels. **It has no default**: if not passed, no threshold line is drawn (following
the core principle "do not invent missing key parameters"; the threshold varies with
tracer/reference region/cohort and must not be hard-coded). The whole-brain mean is always
computed from the actual data inside the brain mask and annotated, independent of the threshold.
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

# After canonical (RAS+) reorientation, the anatomical meaning of the three array axes is fixed:
# axis0 = L→R (sagittal axis; slicing perpendicular to it gives sagittal planes)
# axis1 = P→A (coronal axis; slicing perpendicular to it gives coronal planes)
# axis2 = I→S (axial axis; slicing perpendicular to it gives axial planes)
# Do not guess the view mapping from the array's original axis order -- different NIfTI files may
# be stored in different orientations; the axes only have a definite anatomical meaning after
# reorienting with nib.as_closest_canonical.
PLANES = [(0, "Sagittal"), (1, "Coronal"), (2, "Axial")]

# Available SUVR colormaps. The same one is shared by overlay/colorbar/histogram so they can be read against each other.
CMAP_CHOICES = ("PET", "RdYlBu_r")


def resolve_cmap(name):
    """Return the colormap by name.
    - PET   : PET rainbow scale common in nuclear medicine (black→blue→cyan→green→yellow→orange→red→white), emphasizing high uptake.
    - RdYlBu_r: blue→yellow→red diverging scale (matplotlib built-in), coloring below/above the reference region differently,
              suited to SUVR centered at 1.0.
    """
    if name == "RdYlBu_r":
        return plt.cm.RdYlBu_r
    if name == "PET":
        return mcolors.LinearSegmentedColormap.from_list("PET", [
            (0.00, "#000000"), (0.12, "#00008f"), (0.25, "#0000ff"),
            (0.375, "#00ffff"), (0.50, "#00ff00"), (0.65, "#ffff00"),
            (0.80, "#ff8000"), (0.90, "#ff0000"), (1.00, "#ffffff"),
        ])
    raise ValueError(f"Unknown colormap: {name!r} (choices: {CMAP_CHOICES})")


def load_canonical(path):
    img = nib.as_closest_canonical(nib.load(str(path)))
    return np.asanyarray(img.dataobj).astype(np.float32), img.affine


def robust_window(values, lo=1, hi=99):
    values = values[np.isfinite(values)]
    if values.size == 0:
        return 0.0, 1.0
    return float(np.percentile(values, lo)), float(np.percentile(values, hi))


def slice_indices_in_bbox(mask, axis, n=9, margin_frac=0.08):
    """Take n equally spaced slice indices within the extent actually occupied by brain tissue (not the whole image).

    Dividing the whole image extent evenly (e.g. 5%~95%) means that if the brain does not fill the
    field of view (common with an uncropped original FOV), the first and last slices fall in empty
    space outside the brain and the QC figure shows blank panels. Taking slices within the brain
    mask's bounding box instead guarantees every panel falls within a meaningful anatomical range.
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
    """Map an SUVR slice to RGBA, forcing everything outside brain tissue to be transparent (alpha=0).

    Without zeroing the alpha outside the brain mask, registration/interpolation noise outside the
    brain gets colored in the overlay together with brain tissue, and the whole image is washed out
    by a colormap range dominated by those noise values, hiding the true uptake contrast inside the brain.
    """
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    rgba = cmap(norm(slice_vals)).copy()
    rgba[..., 3] = np.where(brain_slice, alpha, 0.0)
    return rgba


def draw_histogram(ax, values, cmap, vmin, vmax, mean_val, threshold, suvr_label):
    """Draw the in-brain voxel value distribution histogram on ax: bars are colored by value with the
    same cmap as the overlay, a solid yellow line marks the whole-brain mean, a dashed white line
    marks the threshold (if given).

    The colormap normalization (vmin/vmax) is identical to the overlay/colorbar above, so histogram
    bar colors, brain overlay colors and the colorbar all match; the mean line is always drawn, the
    threshold line only when threshold is passed.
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
            f"T1 {t1.shape} and SUVR {suvr.shape} shapes differ; they must be registered to the same space before overlaying"
        )
    if not np.allclose(t1_affine, suvr_affine, atol=1e-3):
        print(
            "Warning: T1 and SUVR affines are not identical (compared after canonical reorientation); "
            "the overlay position may be off; make sure both are really registered to the same space.",
            file=sys.stderr,
        )

    if brain_mask_path:
        mask, mask_affine = load_canonical(brain_mask_path)
        if mask.shape != t1.shape:
            raise ValueError(f"Brain mask shape {mask.shape} does not match T1 {t1.shape}")
        brain = mask > 0
    else:
        brain = t1 > 0

    t1_vmin, t1_vmax = robust_window(t1[brain], 1, 99)
    suvr_vmin, suvr_vmax = robust_window(suvr[brain], 1, 99)
    cmap = resolve_cmap(cmap_name)
    brain_vals = suvr[brain]
    brain_vals = brain_vals[np.isfinite(brain_vals)]
    mean_val = float(brain_vals.mean()) if brain_vals.size else 0.0

    # Layout: top part has 3 rows of three-view slices (above bottom=0.30), bottom part has one
    # full-width histogram (0.06~0.24); the colorbar only spans the slice area height, not the histogram area.
    fig = plt.figure(figsize=(n_slices * 2.2, 10.0), facecolor="black")
    # Explicitly disable the layout engine: if the runtime's global matplotlib config enables
    # constrained_layout, it takes over all axes positions and ignores the GridSpec margins set
    # manually below, so the colorbar/histogram axes added separately via fig.add_axes overlap the images.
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
            # Do not use ax.axis("off"): it also hides the y axis, so the row labels set below
            # (Sagittal/Coronal/Axial) would disappear too. Only turn off ticks and spines instead.
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)
            if col == 0:
                ax.set_ylabel(label, color="white", fontsize=10)

    # Colorbar: spans only the slice area (top=0.93, bottom=0.32), not extending into the histogram area below.
    cax = fig.add_axes((0.92, 0.34, 0.014, 0.57))
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=mcolors.Normalize(suvr_vmin, suvr_vmax))
    cb = fig.colorbar(sm, cax=cax)
    cb.set_label(suvr_label, color="white", fontsize=10)
    cb.ax.yaxis.set_tick_params(color="white")
    plt.setp(cb.ax.yaxis.get_ticklabels(), color="white", fontsize=8)
    cb.outline.set_edgecolor("white")

    # Full-width histogram: shares the suvr_vmin/vmax normalization with the colorbar above, so bar colors match.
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
    print(f"QC overlay figure (with distribution histogram) saved: {out}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("t1", help="T1 image path (recommended: original whole-head T1, together with --brain-mask)")
    p.add_argument("suvr", help="SUVR image path (same space as T1)")
    p.add_argument("output", help="Output PNG path")
    p.add_argument("--brain-mask", default=None,
                   help="Brain mask path (recommended by default): the underlay uses the whole-head T1, overlay/statistics are restricted to this mask; "
                        "if omitted, falls back to using the nonzero T1 region as the mask (only suitable for a skull-stripped T1)")
    p.add_argument("--alpha", type=float, default=0.6, help="Overlay opacity (default 0.6)")
    p.add_argument("--n-slices", type=int, default=9, help="Number of slices per view (default 9)")
    p.add_argument("--suvr-label", default="SUVR", help="Colorbar/histogram axis label, e.g. naming the reference region")
    p.add_argument("--threshold", type=float, default=None,
                   help="Tracer positivity threshold (e.g. AV45=1.11), used only for the histogram reference line and suprathreshold fraction; "
                        "if omitted, no threshold line is drawn (no invented default)")
    p.add_argument("--cmap", choices=CMAP_CHOICES, default="PET",
                   help="SUVR colormap: PET (nuclear-medicine rainbow scale, default) or RdYlBu_r (blue-yellow-red diverging, suited to SUVR centered on the reference region)")
    args = p.parse_args()
    plot_suvr_overlay(
        args.t1, args.suvr, args.output,
        brain_mask_path=args.brain_mask, alpha=args.alpha,
        n_slices=args.n_slices, suvr_label=args.suvr_label, threshold=args.threshold,
        cmap_name=args.cmap,
    )


if __name__ == "__main__":
    main()
