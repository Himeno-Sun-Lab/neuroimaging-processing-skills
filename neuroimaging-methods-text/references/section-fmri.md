# 方法学写法：fMRI 功能连接

## 要素（从 fmri-processing 的 fmri_status.tsv / meta.json 取；优先用 fMRIPrep boilerplate）
- 预处理：fMRIPrep 版本 + 输出空间（MNI152NLin2009cAsym）；优先整合 fMRIPrep 自动生成的 boilerplate。
- 去噪：aCompCor + 24 运动参数 + 高通滤波 + 高运动帧 censoring（阈值）；是否 GSR（默认未做，做了必写）。
- 功能连接：图谱（与结构分析同图谱）、相关类型（Pearson/偏相关）、Nilearn 版本。
- 高运动被试排除情况、样本量。

## 成段示例（英文）
"Functional data were preprocessed with fMRIPrep (v<版本>) and normalized to MNI152NLin2009cAsym space. Nuisance regression included anatomical CompCor components, 24 motion parameters, and high-pass filtering; volumes exceeding a framewise displacement of <阈值> mm were censored. Global signal regression was not applied. Functional connectivity was computed with Nilearn (v<版本>) as <Pearson/partial> correlations between mean time series of the <atlas> regions."

## 易漏项
- 是否 GSR 必须写明（争议点，影响可比性）。
- censoring 阈值、被排除的高运动被试数（来自 status）。
- 功能连接图谱要和结构侧一致并写明（结功对照前提）。
- fMRIPrep boilerplate 已含大量该引用的组件文献，优先采用可减少遗漏。
