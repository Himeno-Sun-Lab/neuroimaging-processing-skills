# 方法学写法：DWI

## 要素（从 dwi-processing 的 dwi_status.tsv / meta.json 取）
- 预处理顺序：去噪（MP-PCA/dwidenoise）、去 Gibbs、topup（如有反相位编码）、eddy、偏置场校正。
- 响应函数与 CSD：单壳/多壳（dhollander + MSMT-CSD 或 tournier + CSD）；mtnormalise（如做）。
- 追踪：iFOD2、ACT（5tt）、streamline 数、SIFT2。
- 连接矩阵：图谱、边权重定义（SIFT2 加权等）。
- 标量：张量拟合的 b 值范围（多壳提取的低 b shell）、FA/MD 等。

## 成段示例（英文）
"Diffusion data were denoised (MP-PCA), corrected for Gibbs ringing, susceptibility (topup) and eddy-current/motion distortions (eddy), and bias-field corrected, using MRtrix3 (v<版本>) and FSL (v<版本>). <Multi-shell multi-tissue/Single-shell> constrained spherical deconvolution estimated fiber orientation distributions. Probabilistic tractography (iFOD2) with anatomically-constrained tractography generated <N> streamlines, weighted by SIFT2. Structural connectomes were constructed using the <atlas> parcellation. Diffusion tensor metrics (FA, MD) were computed from the b≤<值> shell."

## 易漏项
- streamline 数、SIFT2、ACT 都是复现关键参数，从 meta 取实测值。
- 多壳数据 FA/MD 用了哪些 shell 要写明（否则读者无法判断张量拟合是否恰当）。
- 无反相位编码时未做 topup 的局限，如实写。
