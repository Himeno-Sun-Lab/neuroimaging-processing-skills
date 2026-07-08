# 方法学写法：结构分割（T1/T2）

## 要素（从 t1-t2-structural-processing 的 recon_status.tsv / meta 取）
- FreeSurfer 版本与 recon-all 流程；所用分区图谱（Desikan-Killiany / Destrieux）。
- T2/FLAIR 是否用于 pial 精修（用了写明用的是 T2 还是 FLAIR）。
- 病变/畸形数据的处理：人工编辑、标记为不可靠的区域、是否用病变 mask（如做）。
- 样本量、因分割 QC 失败排除的数量。

## 成段示例（英文）
"Cortical reconstruction and volumetric segmentation were performed with FreeSurfer (v<版本>) using the recon-all pipeline; pial surfaces were refined using <T2w/FLAIR> images where available. Cortical parcellation used the <Desikan-Killiany/Destrieux> atlas. In cases with lesions, segmentations were manually inspected and edited; regions that could not be reliably segmented were flagged and excluded from downstream analyses."

## 易漏项
- pial 精修用没用、用哪个序列，影响可复现。
- 病变区不可靠标记如何处理（排除/谨慎）应写明——关系结果解读。
- 不写没做的（如没做病变填充就别提 lesion filling）。
