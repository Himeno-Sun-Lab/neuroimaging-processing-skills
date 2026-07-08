# 张量标量图（FA/MD/AD/RD）

## 关键：张量模型只在低 b 值有效
扩散张量模型假设高斯扩散，只在低 b 值（通常 b ≤ 1000–1500 s/mm²）成立。**多壳数据不能对全部 shell 直接拟合张量**（SKILL.md 核心原则第 3 条）——高 b shell 违反张量假设，会让 FA/MD 系统性偏差。

多壳数据先提取低 b shell：
```bash
# 探查 shell，选出低 b（含 b0）
dwiextract <preproc_dwi> <lowb_dwi.mif> -shells 0,1000
```
单壳数据若本身就是低 b（如 b=1000），直接用；若单壳是高 b（如 b=2000+），张量标量的可靠性下降，需向用户说明这一局限，不要当作标准 DTI 指标直接交付。

## 拟合与标量
```bash
dwi2tensor <lowb_dwi.mif> <tensor.mif> -mask <brain_mask>
tensor2metric <tensor.mif> -fa <FA.mif> -adc <MD.mif> -ad <AD.mif> -rd <RD.mif>
```
- FA：各向异性分数；MD（ADC）：平均扩散率；AD：轴向扩散率；RD：径向扩散率。
- 都在 DWI 空间，与连接分析同空间。

## 若需重采样到其它空间
FA/MD 等是**连续强度图**，如需配到标准空间（如做 TBSS 或组间比较）用线性或样条插值，**不用最近邻**（最近邻会破坏连续性）。插值方法取决于数据类型（这里是连续图），与目标空间无关。

## 与病变的关系
病变区的张量标量可能因组织破坏而不可靠；若 `t1-t2-structural-processing` 提供了病变 mask，可用于在标量分析中定位或排除病变区，结果中相应标注。

## 输出
`sub-..._model-tensor_param-FA_dwimap.nii.gz`（MD/AD/RD 同式，改 `param-`）。所用 b 值范围（尤其多壳提取了哪些 shell）记入 `meta.json`，供方法学描述。
