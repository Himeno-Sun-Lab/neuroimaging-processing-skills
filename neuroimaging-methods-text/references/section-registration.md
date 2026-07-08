# 方法学写法：跨模态配准

## 要素（从 cross-modal-registration 的 registration_status.tsv / meta 取）
- 各目标空间的配准方法：T1→PET 刚性+互信息；T1→DWI 边界配准（BBR）；T1→MNI 非线性（ANTs SyN）。
- fMRI 配准复用 fMRIPrep（写明未单独重算）。
- 插值：离散分区用最近邻传播。
- 双向变换用于个体空间与 MNI 之间的数据流动（如涉及结功对照）。
- 所用图谱及其空间。

## 成段示例（英文）
"Anatomical parcellations were registered to each modality's native space. T1w-to-PET registration used a rigid-body transform with mutual information; T1w-to-DWI registration used boundary-based registration. Parcellations were propagated using nearest-neighbor interpolation to preserve label discreteness. Nonlinear T1w-to-MNI152NLin2009cAsym registration was performed with ANTs (v<版本>, SyN). Transformations for fMRI were reused from fMRIPrep rather than recomputed."

## 易漏项
- 每个配准的性质（刚性/BBR/非线性）和代价函数要具体。
- 最近邻插值这一点在方法学里常被要求写明（保证 ROI 完整性）。
- fMRIPrep 变换复用要说明，避免读者以为重复配准。
