# 双向变换与跨空间数据流动

本 skill 支持数据在个体原生空间（DWI/PET 追踪、定量所在）与 MNI 标准空间（fMRI、标准图谱所在）之间双向流动。核心是：配准变换可逆，保存并规范提供两个方向，让数据按需搬运。

## 变换是可逆的，算一次得两向

一次配准同时给出正反两个方向的变换，不需要算两遍：
- **ANTs**（非线性，如 T1↔MNI）：`antsRegistrationSyN.sh` 输出的复合变换本身包含正向 warp 和反向 warp。用 `antsApplyTransforms` 时按需选方向，`[warp,1]` 表示用反向。保存 `.h5` 复合变换即含两向。
- **FSL**（线性，如 T1↔DWI/PET）：正向 `.mat` 用 `convert_xfm -inverse` 得反向 `.mat`。两个都存，命名用 `from-A_to-B` 和 `from-B_to-A` 区分。

按契约（registration-derivatives-contract）DWI/PET 与 T1、T1 与 MNI 的变换都要存正反两向。

## fMRI 变换复用 fMRIPrep，不重算

fMRIPrep 在预处理时已经算好并保存了高质量的 BOLD↔T1w、T1w↔MNI152NLin2009cAsym 变换（在 fMRIPrep derivatives 里，命名同为 `from-*_to-*_mode-image_xfm`）。本 skill：
- **不为 fMRI 重跑 T1→BOLD 配准**——重算既浪费又可能与 fMRIPrep 内部使用的变换不一致，导致 fMRI 预处理结果和后续跨模态搬运用了两套不同的对齐。
- 而是记录/引用 fMRIPrep 变换的路径，纳入跨空间数据流动。
- 仅当需要在 BOLD 原生空间得到分区（个体空间功能连接）时，用 fMRIPrep 的 MNI→BOLD 或 T1→BOLD 变换把分区传播到 BOLD 空间；分区是离散标签，用最近邻（见 interpolation 约定）。

读 fMRIPrep 的变换是读其产出的数据文件，属正常数据流（不是跨 skill 读文档）。

## 跨空间搬运的组合变换

要把某空间的数据搬到另一空间，把途经的变换组合成**一次**重采样（多次重采样累积插值误差，见本 skill 核心原则第 5 条与 interpolation 约定）。

### 个体空间 → MNI（如 DWI 的 FA、PET 的 SUVR 搬到 MNI 与 fMRI 对照）
链路：模态原生空间 → T1w → MNI。组合 `from-<模态>_to-T1w` 与 `from-T1w_to-MNI`，一次 `antsApplyTransforms` 提供两个变换：
```bash
antsApplyTransforms -d 3 -i <个体空间图，如FA.nii.gz> -r <MNI模板> \
  -o <space-MNI_...nii.gz> \
  -t <from-T1w_to-MNI的warp.h5> \
  -t <from-模态_to-T1w变换> \
  --interpolation <按数据类型：FA等连续图用Linear>
```
（ANTs 变换从右到左应用：先模态→T1，再 T1→MNI。顺序执行前用已知位置的测试 ROI 核对，见 `atlas-selection.md`。）

### MNI → 个体空间（如 MNI 定义的 fMRI 结果/图谱搬到 DWI 或 PET 空间）
反方向组合：`from-MNI_to-T1w`（T1↔MNI 的反向）接 `from-T1w_to-<模态>`。插值按数据类型：图谱/分区用最近邻，统计图等连续量用线性。

### fMRI 与个体模态对照
- 若在 MNI 做对照：DWI/PET 结果按上面"个体→MNI"搬到 MNI，与 fMRIPrep 输出的 MNI 空间 BOLD/连接结果直接对照。
- 若在个体空间做对照：把 fMRI 的 MNI 空间结果按"MNI→个体空间"搬到目标模态原生空间。
两个方向按分析需要选，本 skill 都支持（变换双向齐备）。

## QC
- 每个方向的变换都要验证：用已知解剖位置的测试点/ROI 确认搬运后落点正确，防止方向用反（用反通常导致整体错位或镜像，QC 可辨）。
- 组合变换后检查结果图与目标空间参考图对齐。
- fMRIPrep 变换复用前，确认其预处理本身 QC 通过（fMRIPrep 的玻璃箱报告），坏的配准不要纳入跨模态流动。
