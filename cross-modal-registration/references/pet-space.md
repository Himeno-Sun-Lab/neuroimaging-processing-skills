# T1 → PET 空间配准

## 配准性质
T1 与 PET 是同一被试的解剖结构，理论上不存在形变差异（不像 EPI 那样有磁敏感畸变），所以用**刚性配准（6 自由度）**，不需要仿射或非线性。强行用更高自由度的配准反而可能把噪声当作"形变"去拟合，引入不必要的误差。

## 代价函数
PET 图像反映示踪剂摄取，强度分布与 T1 结构像完全不同（不是同一种"对比度"），普通的强度差异代价函数（如 FLIRT 默认的 correlation ratio）效果一般，优先用**互信息（mutual information）**：

```bash
flirt -in <PET图像> -ref <T1脑提取后> -dof 6 -cost mutualinfo \
      -out <PET配准到T1空间，仅用于QC查看> \
      -omat <T1到PET的变换矩阵.mat>
```

注意这里方向是 PET→T1 便于用互信息代价函数收敛（PET 分辨率低、结构信息少，以信息更丰富的 T1 作为参考通常更稳），得到变换矩阵后再用 `-inverse` 得到 T1→PET 方向的变换用于传播 ROI：

```bash
convert_xfm -omat <T1到PET.mat> -inverse <PET到T1.mat>
```

## 传播 ROI 到 PET 空间

分区图是离散标签数据，插值方法固定用最近邻；PET 定量图（SUVR 等连续数据）若需要重采样到其他空间，插值方法不同，见 `references/interpolation.md`，这里不重复。

```bash
flirt -in <T1空间分区.nii.gz> -ref <PET图像> \
      -applyxfm -init <T1到PET.mat> -interp nearestneighbour \
      -out <输出_space-pet_desc-<atlas>_dseg.nii.gz>
```

## PET 分辨率与部分容积效应
PET 空间分辨率远低于 T1/DWI/fMRI（通常几毫米甚至更粗），传播后的 ROI 边界会跨越实际组织边界，产生部分容积效应（一个体素同时包含灰质信号和相邻结构/脑脊液信号，导致 SUVR 被稀释或污染）。

**本 skill 的职责边界**：准确完成解剖配准和 ROI 边界传播；QC 阶段如实记录传播后 ROI 是否明显跨越了低分辨率导致的边界模糊区域。**部分容积校正（PVC）本身属于 `pet-processing` 的分析步骤**，不在本 skill 处理——不要在这里为了"看起来更准"而擅自做平滑或腐蚀 ROI 之类的操作，那是分析选择，应留给 `pet-processing` 并需要用户确认采用哪种 PVC 方法。

## 多示踪剂、多 session 的场景
- 同一被试同一 session 若采集了多种示踪剂（如同次随访做了 tau 和 amyloid 两次 PET），**每种示踪剂的 PET 单独配准**——即使解剖结构相同，两次扫描的头部位置、PET 设备摆位可能不同，不能用一次配准结果套用到另一个示踪剂的 PET 上。
- 纵向多 session：同一被试不同时间点的 PET 各自独立配准到对应 session 的 T1（若每个 session 都有 T1）；若某些随访 session 没有采集 T1，需要向用户确认用哪个 T1（如基线 T1）作为参考，并在 QC 记录里注明这是跨 session 配准，跨度较大时形变假设可能不成立。

## QC 要点
- 叠加 PET 和 T1 的边缘，重点检查脑室、皮层轮廓是否对齐——PET 信号本身边界模糊，配准是否准确主要靠这些结构性标志判断，而不是看 PET 信号本身的边界。
- 检查小脑等常用参考区（用于后续 SUVR 计算）传播后是否完整落在小脑范围内，若明显跨出，配准需要重跑，不要留给 `pet-processing` 去"将就"计算。
