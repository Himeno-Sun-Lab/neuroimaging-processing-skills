# T1 → DWI 空间配准

## 前提
DWI 数据必须已完成涡流校正与场校正（topup/eddy，见 `dwi-processing` 或 `dicom-to-nifti` 的相关步骤），否则残余的 EPI 磁敏感畸变会被误当作需要配准补偿的形变，导致边界配准"过度拟合"畸变而非真实解剖差异。若不确定是否已校正，向用户确认，不要假设已校正就直接开始配准。

## 参考体积的选择
不要直接用原始多方向 DWI 做配准输入，用其代表性的单一体积：
- 优先用 b0（`bval` 为 0 的体积），若有多个 b0，先取平均（`fslmaths` 或 `mrmath mean`）作为配准参考。
- b0 的组织对比度低、边界模糊，是边界配准（BBR）比单纯强度配准更适合这里的原因——BBR 利用 T1 分割出的白质表面，去找 b0 中灰白质边界最匹配的变换，而不是直接比较像素强度。

## 命令示例（FSL epi_reg）

```bash
epi_reg --epi=<mean_b0> --t1=<T1原图> --t1brain=<T1脑提取后> \
        --out=<输出前缀，T1到b0空间>
```

`epi_reg` 内部会用 FreeSurfer 或 FSL 的白质分割做 BBR，因此依赖 `t1-t2-structural-processing` 已产出可靠的白质分割。若该 skill 使用的是 FreeSurfer，也可直接用 FreeSurfer 自带的 `bbregister`：

```bash
bbregister --s <FreeSurfer subject id> --mov <mean_b0> \
           --reg <输出.dat或.lta> --dti
```

`bbregister` 的 `--dti` 参数针对 DWI 对比度做了适配，通常比通用 `epi_reg` 更稳。两者选一，优先用与 `t1-t2-structural-processing` 相同的工具生态（若该 skill 用 FreeSurfer，这里也用 FreeSurfer 工具链，避免坐标系/朝向在工具间转换时出错）。

## 传播 ROI 到 DWI 空间

分区图是离散标签数据，插值方法固定用最近邻；若还需要把 T1 或其他连续强度图重采样到 DWI 空间用于 QC 叠加，插值方法不同，完整对照见 `references/interpolation.md`，这里不重复。

```bash
# 用得到的变换（T1→DWI），对分区图做最近邻重采样
antsApplyTransforms -d 3 -i <T1空间分区.nii.gz> -r <mean_b0参考图> \
  -o <输出_space-dwi_desc-<atlas>_dseg.nii.gz> \
  -t <T1到DWI的变换文件> --interpolation NearestNeighbor
```

若用 FSL 得到的变换（`.mat`），用 `flirt -applyxfm -interp nearestneighbour` 或先转换成 ANTs 可读格式，二选一但全流程保持一致，不要混用不同工具产出的变换格式却不做显式转换。

## QC 要点
- 叠加 b0 与传播后的白质/皮层分区，检查胼胝体、侧脑室等标志性结构边界是否吻合。
- DWI 分辨率通常低于 T1，检查细小 ROI（如海马亚区）传播后是否因体素太大而丢失或严重失真——这种情况下小 ROI 的定量结果需要谨慎解读，属于 `dwi-processing` 分析阶段要考虑的局限性，本 skill 只需在 QC 记录中如实标注。

## 常见坑
- bval/bvec 缺失或方向错误会间接影响这里：如果连 b0 都无法正确识别（bval 解析错误），配准参考体积本身就错了。若怀疑，回到 `dicom-to-nifti` skill 重新核对 DICOM→NIfTI 阶段的 bval/bvec 提取是否正确（该 skill 有专门处理弥散梯度提取的说明），修好上游再回来配准。
- 多 session 数据：每个 session 的 DWI 单独配准，不要用一个 session 的变换套用到另一个 session，即使是同一病人。
