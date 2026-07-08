# 方法学写法：PET

## 要素（从 pet-processing 的 pet_status.tsv / meta.json 取）
- 示踪剂（化合物全称）、静态/动态采集；动态则写明取的平衡窗口或所用模型。
- 是否衰变校正。
- SUVR 参考区（按示踪剂，写明具体参考区）。
- 是否做部分容积校正（PVC）及方法（未做则不写做了）。
- 图谱、所提取的目标脑区。

## 成段示例（英文）
"PET images (<tracer>) were <static / dynamic, averaged over the <window> post-injection> and decay-corrected. Standardized uptake value ratios (SUVR) were computed using the <参考区> as reference region, with regional uptake extracted using the <atlas> parcellation. <Partial volume correction was applied using <method>. / No partial volume correction was applied.>"

## 易漏项
- 参考区是 SUVR 可比性的关键，必须写明具体区域。
- PVC 做与不做、用什么方法，直接影响结果解读和文献可比，如实写。
- 多示踪剂分别描述，别混。
