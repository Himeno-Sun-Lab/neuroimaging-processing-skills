# fMRI（BOLD）空间：复用 fMRIPrep 变换

**本 skill 不自己做 T1→BOLD 配准**——fMRI 走 fMRIPrep，其预处理已用 BBR 算好并保存了 BOLD↔T1w、T1w↔MNI 的高质量变换。重算既浪费又可能与 fMRIPrep 内部对齐不一致。本文件说明如何复用这些变换，而非如何自己配准。详见 `bidirectional.md`。

## fMRIPrep 已提供的变换
在 fMRIPrep 的 derivatives 里，每个被试有：
- `from-<BOLD参考>_to-T1w_mode-image_xfm.txt`（及反向）
- `from-T1w_to-MNI152NLin2009cAsym_mode-image_xfm.h5`（含反向）
- 预处理后的 BOLD 通常已在 MNI152NLin2009cAsym 空间输出（`space-MNI152NLin2009cAsym_..._bold.nii.gz`）。

读这些是读 fMRIPrep 产出的数据文件，属正常数据流。

## 功能连接的空间选择
- **MNI 空间（最常见）**：功能连接直接在 fMRIPrep 输出的 MNI 空间 BOLD 上做，用 MNI 空间定义的标准图谱（如 Schaefer），**无需本 skill 传播分区**——图谱和数据本就同在 MNI。
- **个体 BOLD 空间**：若要在 BOLD 原生空间做功能连接，用 fMRIPrep 的 `MNI→BOLD` 或 `T1→BOLD` 反向变换把图谱/分区传到 BOLD 空间。分区是离散标签，用最近邻（interpolation 约定）。

## 静息态 vs 任务态
空间处理不区分静息态和任务态，两者都是 fMRIPrep 输出的 BOLD。分析路径差异（功能连接 vs 事件建模）属 `fmri-processing`，与空间/配准无关。

## 跨模态对照
把 fMRI 结果与 DWI/PET 对照时，通过双向变换在个体空间与 MNI 之间搬运，见 `bidirectional.md`。

## QC
复用 fMRIPrep 变换前，确认 fMRIPrep 自身的配准 QC 通过（其玻璃箱报告中的 BOLD-T1 对齐、T1-MNI 配准图）。坏的 fMRIPrep 配准不要纳入跨模态流动。
