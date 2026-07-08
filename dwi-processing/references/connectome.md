# 结构连接矩阵（connectome）

用 `cross-modal-registration` 传播到 DWI 空间的分区作为节点，把 tractogram 汇总成节点×节点的连接矩阵。

## 前提
- 已有预处理后的 tractogram（`tracks.tck`）和 SIFT2 权重（见 `tractography.md`）。
- 已有 `space-dwi_desc-<atlas>_dseg.nii.gz`（由 `cross-modal-registration` 产出，读其数据文件即可）。**分区已在 DWI 空间，本 skill 不再重采样它**——它由配准用最近邻传播而来，直接作节点用。

## 构建

```bash
tck2connectome <tracks.tck> <space-dwi_desc-<atlas>_dseg.nii.gz> <connectome.csv> \
  -tck_weights_in <sift2_weights.txt> \
  -symmetric -zero_diagonal \
  -out_assignments <assignments.txt>
```
- `-tck_weights_in`：用 SIFT2 权重，使边权重反映 SIFT2 校正后的连接密度，而非原始 streamline 计数。
- `-symmetric -zero_diagonal`：结构连接通常对称、无自连接。
- 边权重可选多种定义（SIFT2 加权计数、平均长度、按节点体积归一化等），选哪种取决于后续分析目的，向用户确认，不默认一种就交付；所选定义记入 `meta.json`。

## 节点定义的一致性
- 连接矩阵的行列顺序对应分区标签的整数顺序，需与 `_dseg.tsv`（`t1-t2-structural-processing` 产出、随分区传递）的标签-脑区对照一致，否则节点身份会错位。交付连接矩阵时一并附上或引用对应的节点标签表。
- 若某些节点因病变被 `t1-t2-structural-processing` 标记为不可靠（见其 lesion 处理），这些节点对应的连接需在结果中标注，供下游分析排除或谨慎解读——不可靠标记要一路带到连接矩阵这一层。

## QC
- 检查连接矩阵有无异常全空行/列：某节点完全无连接，常提示该分区在 DWI 空间未被 tractogram 覆盖（配准错位、分区落在信号缺失区、或该节点体素太少）。
- 与预期的对称性、稀疏度对比，离群值排查。
- QC 结果记入 `dwi_status.tsv`。

## 输出
连接矩阵存为 `sub-..._desc-<atlas>_connectome.tsv`，`desc-<atlas>` 与配准/分区用的图谱标签一致。生成参数（边权重定义、streamline 数、SIFT2 设置、图谱）记入配套 `meta.json`，供 `neuroimaging-methods-text` 生成方法学描述。
