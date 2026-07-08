# FreeSurfer 输出与空间对齐

## recon-all 关键输出

FreeSurfer 结果在 `SUBJECTS_DIR/<subject id>/` 下，与本 skill 相关的主要是：

- `mri/aparc+aseg.mgz`：Desikan-Killiany 皮层分区 + aseg 皮层下结构（最常用的分区）。
- `mri/aparc.a2009s+aseg.mgz`：Destrieux 皮层分区（更细，74 区/半球）+ 皮层下。
- `mri/aseg.mgz`：仅皮层下结构分割。
- `mri/orig.mgz`、`mri/rawavg.mgz`：conformed 空间与原始输入空间的参考体积（用于空间转换，见下）。
- `surf/`、`label/`、`stats/`：表面、标签、统计，做表面分析或提取 stats 时用。

对照表：各整数标签对应的脑区名见 FreeSurfer 自带的 `FreeSurferColorLUT.txt`，导出 `_dseg.tsv` 时据此生成。

## conformed 空间 vs 原生 T1w 空间（关键坑）

FreeSurfer 内部把输入 T1 重采样成 **conformed 空间**（256³、1mm 各向同性、特定朝向）。因此 `aparc+aseg.mgz` 等分区在 conformed 空间，**不等于**原始 BIDS `sub-..._T1w.nii.gz` 的空间（原始 T1 可能是各向异性、不同矩阵、不同朝向）。

直接把 conformed 空间的分区当作原生 T1w 空间用，会导致与其它模态配准时坐标错位。本 skill 的输出契约要求分区在**原生 T1w 空间**，所以需要显式转换。

## 转回原生 T1w 空间

用 FreeSurfer 的 `mri_label2vol` 或 `mri_vol2vol`，以原始 T1w 为目标几何，**最近邻插值**（分区是离散标签，见 SKILL.md 核心原则第 4 条）：

```bash
mri_vol2vol \
  --mov $SUBJECTS_DIR/<id>/mri/aparc+aseg.mgz \
  --targ <原始 sub-..._T1w.nii.gz> \
  --regheader --nearest \
  --o <sub-..._desc-aparcaseg_dseg.nii.gz>
```

- `--regheader`：利用两个体积的 header 几何信息直接对齐（同一被试、无需额外配准，因为 conformed 和原始 T1 只差一个 header 层面的重采样关系）。
- `--nearest`：最近邻插值，必须。用默认三线性会破坏标签离散性。
- 转换后核对：分区 nii.gz 的维度、体素尺寸、朝向应与原始 T1w 一致；抽查几个标签值仍是整数（没有出现小数标签，若有说明误用了插值）。

对 Destrieux（`aparc.a2009s+aseg.mgz`）、`aseg.mgz` 同法处理，产出对应 `desc-destrieux` / `desc-aseg` 的 `_dseg.nii.gz`。

## 生成 _dseg.tsv 标签对照表

BIDS 规范要求离散分割配套 `_dseg.tsv`，至少含 `index`（整数标签）和 `name`（脑区名）两列，可增加备注列标记异常解剖。名称来源于 `FreeSurferColorLUT.txt` 中与该分区相关的条目。异常解剖被标记为不可靠的脑区，在备注列注明（见 `lesion-handling.md`）。

## 给 cross-modal-registration 的两种对接方式

1. **用本 skill 导出的 `desc-*_dseg.nii.gz`（原生 T1w 空间）**：直接作为待传播的分区，`cross-modal-registration` 用原始 T1w 作参考，坐标一致。
2. **用保留的 FreeSurfer subject 目录**：`cross-modal-registration` 的 `bbregister` 直接吃 FreeSurfer 的 conformed 空间数据。此时不需要先转回原生空间，但要保证整个 subject 目录完整保留、未被清理。

两种方式选哪种由 `cross-modal-registration` 决定，本 skill 两样都提供（导出的 dseg + 保留的 subject 目录），确保下游无论用哪种都有对应输入。
