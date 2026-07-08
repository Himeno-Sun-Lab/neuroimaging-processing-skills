# DWI 预处理

预处理顺序有严格要求，尤其去噪必须最先做。以下顺序不要调换或跳步（SKILL.md 核心原则第 2 条）。

## 顺序与命令

### 1. 去噪（必须最先）
```bash
dwidenoise <原始dwi.nii.gz> <den.nii.gz> -noise <noise.nii.gz>
```
基于 MP-PCA，利用数据冗余估计并去除热噪声。**必须在任何其它处理之前**——一旦做过会改变噪声统计的操作（Gibbs 去除、eddy 的插值、平滑），MP-PCA 的噪声模型假设就不再成立，去噪效果和后续不确定性估计都会受损。用 `-noise` 输出噪声图供 QC（噪声图应无解剖结构残留；若有结构残留说明去噪过度或不当）。

### 2. 去 Gibbs 振铃
```bash
mrdegibbs <den.nii.gz> <degibbs.nii.gz>
```
去除因 k 空间截断产生的振铃伪影（在组织边界附近的条纹）。适用于全 k 空间采集数据；部分傅里叶采集需注意（`mrdegibbs` 文档有相应说明），不确定采集方式时确认，不默认适用。

### 3. topup + eddy（一步封装）
```bash
dwifslpreproc <degibbs.nii.gz> <preproc.nii.gz> \
  -rpe_pair -se_epi <反相位编码b0对> \
  -pe_dir <相位编码方向> -readout_time <读出时间> \
  -eddy_options " --slm=linear"
```
- `dwifslpreproc` 封装 FSL 的 topup（磁敏感畸变场校正，需反相位编码 b0）和 eddy（涡流+头动校正）。
- `-pe_dir`、`-readout_time` 来自 BIDS sidecar 的 `PhaseEncodingDirection`、`TotalReadoutTime`——**必须用数据实际的值**，缺失时按核心原则第 1 条询问或标记，绝不猜测（方向或读出时间错误会让校正朝错误方向进行，结果看似完成实则错误）。
- 无反相位编码数据时只能做 eddy、无法做 topup 场校正，需向用户说明这一局限（残余磁敏感畸变会留在数据里，影响后续配准和追踪），而不是假装已完成完整校正。
- eddy 的质控输出（运动参数、离群切片）用于 QC，见下。

### 4. 偏置场校正
```bash
dwibiascorrect ants <preproc.nii.gz> <preproc_unbiased.nii.gz> -bias <bias.nii.gz>
```
校正 B1 场不均导致的强度偏移，对后续响应函数估计和 CSD 的组织类型区分很重要。

### 5. 脑掩膜与 mean b0
```bash
dwi2mask <preproc_unbiased.nii.gz> <brain_mask.nii.gz>
dwiextract <preproc_unbiased.nii.gz> - -bzero | mrmath - mean <mean_b0.nii.gz> -axis 3
```
mean b0 供 `cross-modal-registration` 做 T1→DWI 配准（SKILL.md 时序一节）。脑掩膜 QC：检查是否完整覆盖脑、无大块漏洞或溢出。

## QC 要点
- **去噪**：noise 图无解剖结构残留。
- **eddy**：运动参数无极端跳变；离群切片比例不过高（过高提示采集质量问题，需评估是否纳入）。
- **偏置场**：校正后强度更均匀，白质信号在全脑趋于一致。
- **mean b0 / 掩膜**：mean b0 对比合理、掩膜贴合脑边界。
QC 不通过的被试标记进 `dwi_status.tsv`，不进入后续阶段。

## 多 session
每个 session 的 DWI 独立预处理，不跨 session 复用校正参数（头动、涡流每次不同）。
