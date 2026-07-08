# 特定纤维束重建与定量

从全脑 tractogram 中提取特定纤维束（如皮质脊髓束、弓状束、胼胝体），做沿束定量。

## 提取方式（两类）

### 基于 ROI 的提取
用 include/exclude/waypoint ROI 从全脑 tractogram 筛出目标束：
```bash
tckedit <whole_brain.tck> <bundle.tck> \
  -include <ROI1> -include <ROI2> -exclude <排除区>
```
- ROI 可来自传播的分区（`space-dwi_desc-<atlas>_dseg` 的特定标签），或手动/图谱定义的 waypoint。
- ROI 是离散 mask，若需从别的空间取来，重采样用最近邻（与分区同理，连续图才用线性）。
- 该方法依赖对目标束解剖走行的正确定义，include/exclude 的选择需有解剖依据，不同束的方案不同，向用户确认目标束和 ROI 方案，不套用一个通用模板。

### 自动分割
若用自动纤维束分割工具（如基于深度学习的方法），按其流程；产出的束仍建议用上述 QC 目视确认，自动分割在异常解剖/病变数据上可能失效。

## 沿束定量
对提取的束采样标量（FA/MD 等）：
- 全束平均：整束的平均 FA/MD，简单但丢失沿束空间信息。
- 沿束 profile：把束按解剖位置分段，得到 FA/MD 沿束的变化曲线，对定位局部异常更敏感。
选哪种取决于研究问题，向用户确认。

## QC
- 提取的束形态是否符合已知解剖（走行、起止）。
- 病变/畸形数据中，束可能被病变打断或改道，如实记录，不强行"补全"出一条看似完整实则虚假的束。

## 输出
`sub-..._desc-<bundle>_tractography.tck` 及对应标量定量结果；束定义（ROI 方案）、定量方式记入 `meta.json`。
