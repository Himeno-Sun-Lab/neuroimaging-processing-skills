# SUVR 定量与参考区选择

SUVR（Standardized Uptake Value Ratio）= 目标区平均摄取 ÷ 参考区平均摄取。参考区的选择直接决定所有 SUVR 值，是最关键的一步。

## 参考区按示踪剂选择（不写死）

参考区应是该示踪剂**特异性摄取低、可作分母基准**的区域，因示踪剂而异。常用选项（供确认，不默认）：

- **amyloid（PIB / AV45 florbetapir 等）**：常用**小脑灰质**（cerebellar gray matter）。部分研究用全小脑或脑桥。
- **tau（AV1451 flortaucipir 等）**：常用**小脑灰质**或**脑桥**；也有研究用**小脑白质**或经惯性掩膜处理的参考。tau 参考区争议和变体比 amyloid 多，尤其要按用户研究协议确认。

**必须按数据的 `trc-` 标签和用户指定选择**（SKILL.md 核心原则第 2 条）。用户未指定时，列出该示踪剂常用参考区请其确认，不替其决定。所选参考区记入 `meta.json`——因为跨研究比较 SUVR 时参考区必须一致，方法学描述也需写明。

## 从传播分区中取参考区与目标区

参考区和目标脑区都从 `cross-modal-registration` 传播来的 `space-pet_desc-<atlas>_dseg.nii.gz` 中按标签提取：
- 确认所选参考区对应的分区标签正确（如小脑灰质在 aseg/aparc+aseg 中的标签）。
- 参考区 ROI 质量直接影响结果：QC 时确认参考区 mask 确实落在目标组织内，未混入相邻的白质、CSF、静脉窦（这些会拉偏分母）。
- 目标脑区按原样使用，不调整边界（核心原则第 5 条）。

## 计算

```
对每个目标脑区 i：
  SUVR_i = mean(PET[分区==标签_i]) / mean(PET[分区==参考区标签])
```
体素级 SUVR 图 = 整幅 PET ÷ 参考区平均摄取，便于可视化和体素级分析。

## QC
- 参考区平均摄取值是否在该示踪剂预期范围（异常低/高提示参考区勾画或配准问题）。
- 各脑区 SUVR 是否生理合理（如 amyloid 阳性被试皮层 SUVR 升高的模式是否符合预期分布）。
- 病变脑区（`t1-t2-structural-processing` 标记）的 SUVR 标注不可靠。
- **数值合理不代表空间分布正确**：还须用 `scripts/plot_suvr_overlay.py` 生成 SUVR 叠加 T1 的多切片图目视核查——配准偏移、参考区勾画混入相邻组织等问题，数值 QC 未必能发现，但看图通常一眼可辨。生成方式见 SKILL.md「阶段二」步骤 5。

## 输出
各脑区 SUVR 存为 `sub-..._trc-<示踪剂>_desc-<atlas>_suvr.tsv`；参考区选择、计算方式记入 `meta.json`。
