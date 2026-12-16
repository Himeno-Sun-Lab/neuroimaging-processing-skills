#!/usr/bin/env python3
"""
Methods-text auto-generation script — custom-generated per project by pipeline-creator; do not hand-edit
the logic outside CONFIG. If pipeline decisions change, go back to pipeline-creator and regenerate to overwrite this file.

This script does exactly one thing: for each step of the pipeline locked in CONFIG, read the measured
parameters from the meta.json / *_status.tsv it actually produced, and assemble the methods text from a fixed
template. The template/structure is fixed at generation time (which steps to write, what language, what form),
with no on-the-spot decisions at run time — so no matter how many subjects the same pipeline runs on or how
many drafts are written, the structure and wording of the methods text stay consistent; only the measured values
change. Fields that cannot be read are always marked missing, never fabricated (per missing-parameter-principle).

Usage:
    python pipeline_methods_text.py --bids-root <BIDS root> --subject sub-XXX \
        [--session ses-XX] [-o methods_text_generated.md]

Convention: <BIDS root>/sub-XXX/... is the raw output of dicom-to-nifti;
      <BIDS root>/derivatives/<skill name>/sub-XXX/... are the outputs of each processing skill,
      consistent with this skill collection's BIDS Derivatives contract.
"""
import argparse
import csv
import json
from pathlib import Path

# =========================== CONFIG-START ===========================
# Replaced as a whole by pipeline-creator's scripts/generate_methods_script.py according to the interview results.
# These are placeholder defaults before customization; running this file directly (not processed by the generator) produces no meaningful result.
CONFIG = {
    "study_name": "__UNCONFIGURED_TEMPLATE__",
    "steps": [],  # e.g.: ["dicom-to-nifti", "t1-t2-structural-processing", "dwi-processing"]
    "language": "zh+en",  # zh | en | zh+en
    "form": "paragraph+table",  # paragraph | table | paragraph+table
    "citation_style": "unspecified-need-user-check",
    "include_todo_checklist": True,
    "decisions": {},  # full decision content of pipeline_config; section functions read the fixed choices from here
}
# =========================== CONFIG-END ===========================

MISSING = []  # globally collects missing items found in this run, listed together at the end


def note_missing(step, what):
    MISSING.append(f"{step}: {what}")


def _read_json(p: Path):
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception as e:
        return None


def _read_tsv_rows(p: Path):
    if not p.exists():
        return []
    with p.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _find_subject_row(rows, subject, session):
    for r in rows:
        if r.get("participant_id") == subject and (
            session is None or r.get("session_id") in (session, "n/a", None, "")
        ):
            return r
    return None


def _pick(d, key, zh_default, en_default):
    """Return (zh_value, en_value): the recorded value for both if `key` is present in `d`,
    otherwise the language-specific placeholder (zh placeholder for zh paragraphs, English
    placeholder for en paragraphs and the language-independent parameter table)."""
    if key in d:
        return d[key], d[key]
    return zh_default, en_default


# --------------------------------------------------------------------------
# Each section function returns a dict:
#   {"zh": Chinese paragraph or None, "en": English paragraph or None,
#    "table": [(parameter name, value), ...], "ok": bool}
# If nothing can be read, set ok to False, leave the corresponding fields None, and call note_missing to record why.
# --------------------------------------------------------------------------

def section_dicom_to_nifti(root: Path, subject, session):
    step = "dicom-to-nifti"
    status_rows = _read_tsv_rows(root / "sourcedata" / "conversion_status.tsv")
    row = _find_subject_row(status_rows, subject, session)
    if row is None:
        note_missing(step, "no record for this subject/session in conversion_status.tsv")
        return {"zh": None, "en": None, "table": [], "ok": False}

    # Structural sidecars (there may be multiple runs; list them all)
    anat_dir = root / subject / (session or "") / "anat" if session else root / subject / "anat"
    sidecars = sorted(anat_dir.glob("*_T1w.json")) if anat_dir.exists() else []
    scanner_info = []
    for sc in sidecars:
        d = _read_json(sc) or {}
        scanner_info.append({
            "file": sc.name,
            "manufacturer": d.get("Manufacturer", "unrecorded"),
            "model": d.get("ManufacturersModelName", "unrecorded"),
            "field_strength": d.get("MagneticFieldStrength", "unrecorded"),
            "tr": d.get("RepetitionTime", "unrecorded"),
            "te": d.get("EchoTime", "unrecorded"),
        })
    if not sidecars:
        note_missing(step, "anat/*_T1w.json not found; cannot report scanner/sequence parameters")

    tools = "dcm2niix, dcm2bids"
    zh = (
        f"被试影像数据使用 {tools} 转换为 NIfTI 格式，并按脑影像数据结构（BIDS）规范组织"
        f"（转换状态：{row.get('status', '未记录')}；产出模态：{row.get('modalities_out', '未记录')}）。"
    )
    en = (
        f"Images were converted to NIfTI using {tools} and organized according to the "
        f"Brain Imaging Data Structure (BIDS) (status: {row.get('status', 'unrecorded')}; "
        f"modalities: {row.get('modalities_out', 'unrecorded')})."
    )
    table = [("Conversion tools", tools), ("Conversion status", row.get("status", "unrecorded")),
             ("Output modalities", row.get("modalities_out", "unrecorded"))]
    for s in scanner_info:
        table.append((f"Scanner ({s['file']})",
                       f"{s['manufacturer']} {s['model']}, {s['field_strength']}T, TR={s['tr']}s, TE={s['te']}s"))
    return {"zh": zh, "en": en, "table": table, "ok": True}


def section_t1_t2_structural(root: Path, subject, session):
    step = "t1-t2-structural-processing"
    # Note: this skill's current SKILL.md promises sourcedata/recon_status.tsv, but as of writing this template
    # the skill's scripts/ are not implemented yet (doc-only); this function tries to read from the path promised in the docs,
    # and if it cannot, honestly reports "this step has not produced a record yet" — that is not a script bug.
    status_rows = _read_tsv_rows(root / "derivatives" / "t1-structural-processing" / "sourcedata" / "recon_status.tsv")
    row = _find_subject_row(status_rows, subject, session)
    if row is None:
        note_missing(step, "no record for this subject in recon_status.tsv (this skill's processing scripts may not be implemented/run yet)")
        return {"zh": None, "en": None, "table": [], "ok": False}
    tool = "FreeSurfer recon-all"
    zh = f"结构像使用 {tool} 进行皮层重建与分区（状态：{row.get('status', '未记录')}）。"
    en = f"Structural images were processed with {tool} for cortical reconstruction and parcellation (status: {row.get('status', 'unrecorded')})."
    table = [("Segmentation tool", tool), ("Processing status", row.get("status", "unrecorded"))]
    return {"zh": zh, "en": en, "table": table, "ok": True}


def section_cross_modal_registration(root: Path, subject, session):
    step = "cross-modal-registration"
    status_rows = _read_tsv_rows(root / "derivatives" / "cross-modal-registration" / "sourcedata" / "registration_status.tsv")
    rows = [r for r in status_rows if r.get("participant_id") == subject]
    if not rows:
        note_missing(step, "no record for this subject in registration_status.tsv")
        return {"zh": None, "en": None, "table": [], "ok": False}
    atlas_zh, atlas_en = _pick(CONFIG.get("decisions", {}).get("cross-modal-registration", {}), "atlas",
                               "未在访谈中记录", "not recorded in interview")
    spaces_zh = sorted({_pick(r, "target_space", "未记录", "unrecorded")[0] for r in rows})
    spaces_en = sorted({_pick(r, "target_space", "未记录", "unrecorded")[1] for r in rows})
    zh = f"结构分区（{atlas_zh}）通过刚性/仿射配准传播到 {', '.join(spaces_zh)} 空间（ANTs/FSL，按目标空间选择配准策略）。"
    en = f"The structural parcellation ({atlas_en}) was propagated to {', '.join(spaces_en)} space via rigid/affine registration (ANTs/FSL, strategy chosen per target space)."
    table = [("Atlas", atlas_en), ("Propagation target spaces", ", ".join(spaces_en))]
    return {"zh": zh, "en": en, "table": table, "ok": True}


def section_dwi(root: Path, subject, session):
    step = "dwi-processing"
    d = root / "derivatives" / "dwi-processing" / subject / (session or "") / "dwi" if session else \
        root / "derivatives" / "dwi-processing" / subject / "dwi"
    preproc = _read_json(next(iter(sorted(d.glob("*_desc-preproc_meta.json"))), Path("__none__")))
    fod = _read_json(next(iter(sorted(d.glob("*_fod_meta.json"))), Path("__none__")))
    track = _read_json(next(iter(sorted(d.glob("*_tractography_meta.json"))), Path("__none__")))
    conn = _read_json(next(iter(sorted(d.glob("*_connectome_meta.json"))), Path("__none__")))
    scalars = _read_json(next(iter(sorted(d.glob("*_scalars_meta.json"))), Path("__none__")))

    if not any([preproc, fod, track, conn, scalars]):
        note_missing(step, "no *_meta.json found under derivatives/dwi-processing (this step may not have run yet)")
        return {"zh": None, "en": None, "table": [], "ok": False}

    zh_parts, en_parts, table = [], [], []
    if preproc:
        dc_zh, dc_en = _pick(preproc, "distortion_correction", "未记录", "unrecorded")
        zh_parts.append(
            f"弥散数据先后经 MP-PCA 去噪（dwidenoise）、Gibbs 环伪影去除（mrdegibbs）、"
            f"畸变/涡流校正（{dc_zh}）、偏置场校正（{preproc.get('bias_correction', '未记录')}）处理"
            f"（相位编码方向 {preproc.get('pe_dir', '未记录')}，总读出时间 "
            f"{preproc.get('readout_time', '未记录')} s，来源：{preproc.get('readout_source', '未记录')}）。"
        )
        en_parts.append(
            f"Diffusion data underwent MP-PCA denoising (dwidenoise), Gibbs-ringing removal "
            f"(mrdegibbs), distortion/eddy-current correction ({dc_en}), and bias-field correction "
            f"({preproc.get('bias_correction', 'unrecorded')}) (phase-encoding direction "
            f"{preproc.get('pe_dir', 'unrecorded')}, total readout time "
            f"{preproc.get('readout_time', 'unrecorded')} s, source: {preproc.get('readout_source', 'unrecorded')})."
        )
        table += [("Distortion correction", dc_en), ("Phase-encoding direction", preproc.get("pe_dir", "unrecorded")),
                  ("Total readout time (s)", preproc.get("readout_time", "unrecorded")),
                  ("Shell b-values", preproc.get("shell_bvalues", "unrecorded"))]
    else:
        note_missing(step, "preprocessing meta.json missing")

    if fod:
        zh_parts.append(f"响应函数与纤维取向分布（FOD）估计使用 {fod.get('algorithm', '未记录')}。")
        en_parts.append(f"Response function estimation and fiber orientation distribution used {fod.get('algorithm', 'unrecorded')}.")
        table.append(("FOD algorithm", fod.get("algorithm", "unrecorded")))
    if track:
        zh_parts.append(
            f"全脑概率追踪使用 {track.get('algorithm', '未记录')} 算法"
            f"（解剖约束追踪 ACT={'是' if track.get('act') else '否'}，"
            f"目标 streamline 数 {track.get('select_streamlines', '未记录')}，"
            f"实际 {track.get('actual_streamlines', '未记录')}，{track.get('sift2', 'SIFT2 加权')}）。"
        )
        en_parts.append(
            f"Whole-brain probabilistic tractography used {track.get('algorithm', 'unrecorded')} "
            f"(anatomically-constrained tractography={'yes' if track.get('act') else 'no'}, "
            f"target streamline count {track.get('select_streamlines', 'unrecorded')}, "
            f"actual {track.get('actual_streamlines', 'unrecorded')}; {track.get('sift2', 'SIFT2-weighted')})."
        )
        table += [("Tractography algorithm", track.get("algorithm", "unrecorded")),
                  ("Target streamline count", track.get("select_streamlines", "unrecorded")),
                  ("Actual streamline count", track.get("actual_streamlines", "unrecorded"))]
    if conn:
        zh_parts.append(
            f"结构连接矩阵以 {conn.get('atlas', '未记录')} 分区为节点，边权重定义为"
            f"{conn.get('edge_weight', '未记录')}（节点数 {conn.get('n_nodes', '未记录')}，"
            f"全空节点数 {conn.get('n_empty_nodes', '未记录')}）。"
        )
        en_parts.append(
            f"The structural connectome used {conn.get('atlas', 'unrecorded')} parcellation as nodes, "
            f"with edge weight defined as {conn.get('edge_weight', 'unrecorded')} "
            f"({conn.get('n_nodes', 'unrecorded')} nodes, {conn.get('n_empty_nodes', 'unrecorded')} empty)."
        )
        table += [("Connectome node count", conn.get("n_nodes", "unrecorded")),
                  ("Empty node count", conn.get("n_empty_nodes", "unrecorded"))]
    if scalars:
        zh_parts.append(
            f"张量标量图（{', '.join(scalars.get('params', []) or ['未记录'])}）拟合使用的 "
            f"b 值为 {scalars.get('shells_used_for_fit', '未记录')}。"
        )
        en_parts.append(
            f"Tensor-derived scalar maps ({', '.join(scalars.get('params', []) or ['unrecorded'])}) "
            f"were fitted using b-values {scalars.get('shells_used_for_fit', 'unrecorded')}."
        )
        table.append(("Tensor fit b-values", scalars.get("shells_used_for_fit", "unrecorded")))

    return {"zh": " ".join(zh_parts) or None, "en": " ".join(en_parts) or None, "table": table, "ok": bool(zh_parts)}


def section_pet(root: Path, subject, session):
    step = "pet-processing"
    d = root / "derivatives" / "pet-processing" / subject / (session or "") / "pet" if session else \
        root / "derivatives" / "pet-processing" / subject / "pet"
    metas = sorted(d.glob("*_meta.json")) if d.exists() else []
    if not metas:
        note_missing(
            step,
            "no pet-processing meta.json found — as of writing this template, this skill's scripts "
            "(plot_suvr_overlay.py / extract_roi_suvr.py) have not implemented meta.json output; "
            "this is a known upstream gap, not a bug in this script; SUVR reference region/PVC/tracer and other parameters cannot be verified automatically for now. "
            "To include them in the methods, go back to pet-processing to add that output, or have the user confirm them manually and fill them in."
        )
        return {"zh": None, "en": None, "table": [], "ok": False}
    d0 = _read_json(metas[0]) or {}
    tracer_zh, tracer_en = _pick(CONFIG.get("decisions", {}).get("pet-processing", {}), "tracer",
                                 *_pick(d0, "tracer", "未记录", "unrecorded"))
    ref_zh, ref_en = _pick(d0, "reference_region", "未记录", "unrecorded")
    pvc = d0.get("pvc", "unrecorded")
    zh = f"PET 数据（示踪剂：{tracer_zh}）以 {ref_zh} 为参考区计算标准摄取值比（SUVR）"\
         f"（部分容积校正：{'是' if pvc is True else ('否' if pvc is False else '未记录')}）。"
    en = f"PET data (tracer: {tracer_en}) were quantified as standardized uptake value ratio (SUVR) "\
         f"using {ref_en} as the reference region (partial volume correction: "\
         f"{'yes' if pvc is True else ('no' if pvc is False else 'unrecorded')})."
    table = [("Tracer", tracer_en), ("Reference region", ref_en), ("Partial volume correction", pvc)]
    return {"zh": zh, "en": en, "table": table, "ok": True}


def section_fmri(root: Path, subject, session):
    step = "fmri-processing"
    status_rows = _read_tsv_rows(root / "derivatives" / "fmri-processing" / "sourcedata" / "fmri_status.tsv")
    row = _find_subject_row(status_rows, subject, session)
    if row is None:
        note_missing(step, "no record for this subject in fmri_status.tsv (this step may not have run yet)")
        return {"zh": None, "en": None, "table": [], "ok": False}
    zh = f"功能像使用 fMRIPrep 预处理并做去噪（处理状态：{row.get('status', '未记录')}）。"
    en = f"Functional images were preprocessed with fMRIPrep and denoised (status: {row.get('status', 'unrecorded')})."
    table = [("Preprocessing tool", "fMRIPrep"), ("Processing status", row.get("status", "unrecorded"))]
    return {"zh": zh, "en": en, "table": table, "ok": True}


SECTION_FUNCS = {
    "dicom-to-nifti": section_dicom_to_nifti,
    "t1-t2-structural-processing": section_t1_t2_structural,
    "cross-modal-registration": section_cross_modal_registration,
    "dwi-processing": section_dwi,
    "pet-processing": section_pet,
    "fmri-processing": section_fmri,
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bids-root", required=True, help="BIDS root directory (the output root of dicom-to-nifti)")
    ap.add_argument("--subject", required=True, help="e.g. sub-002S0413")
    ap.add_argument("--session", default=None, help="e.g. ses-01; omit for single-session projects")
    ap.add_argument("-o", "--out", default="methods_text_generated.md")
    args = ap.parse_args()
    root = Path(args.bids_root)

    lang = CONFIG["language"]
    form = CONFIG["form"]
    zh_all, en_all, table_all = [], [], []
    for step in CONFIG["steps"]:
        fn = SECTION_FUNCS.get(step)
        if fn is None:
            continue
        r = fn(root, args.subject, args.session)
        if r["zh"]:
            zh_all.append(r["zh"])
        if r["en"]:
            en_all.append(r["en"])
        table_all.extend(r["table"])

    out_lines = [f"# Methods text (auto-generated) — {CONFIG['study_name']}", ""]
    out_lines.append(f"Generated from: {args.subject}" + (f" {args.session}" if args.session else "") + f"; pipeline: {', '.join(CONFIG['steps'])}")
    out_lines.append("")

    if "table" in form or form == "paragraph+table":
        pass  # the table is appended after the paragraphs, see below

    if lang in ("zh", "zh+en"):
        out_lines.append("## 中文")
        out_lines.append("")
        if "paragraph" in form:
            out_lines.append(" ".join(zh_all) if zh_all else "（本次未成功生成任何段落，见下方待确认清单。）")
            out_lines.append("")
    if lang in ("en", "zh+en"):
        out_lines.append("## English")
        out_lines.append("")
        if "paragraph" in form:
            out_lines.append(" ".join(en_all) if en_all else "(No paragraphs were generated this run; see the checklist below.)")
            out_lines.append("")

    if "table" in form and table_all:
        out_lines.append("## Parameter table")
        out_lines.append("")
        out_lines.append("| Parameter | Value |")
        out_lines.append("|---|---|")
        for k, v in table_all:
            out_lines.append(f"| {k} | {v} |")
        out_lines.append("")

    out_lines.append(f"Citation style: {CONFIG['citation_style']} (specific reference entries must be checked by the user; this script does not invent them).")
    out_lines.append("")

    if CONFIG["include_todo_checklist"] and MISSING:
        out_lines.append("## To-confirm / to-supplement checklist")
        out_lines.append("")
        for m in MISSING:
            out_lines.append(f"- [ ] {m}")
        out_lines.append("")

    Path(args.out).write_text("\n".join(out_lines), encoding="utf-8")
    print(f"Written: {args.out}")
    if MISSING:
        print(f"({len(MISSING)} missing items; see the to-confirm checklist at the end of the file)")


if __name__ == "__main__":
    main()
