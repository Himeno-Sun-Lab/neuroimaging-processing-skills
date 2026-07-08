# DWI（dwi）：弥散数据转换要点

## BIDS 命名与配套文件
- `sub-<label>[_ses-<label>]_dwi.nii.gz`
- 每个 dwi.nii.gz **必须**配套：
  - `_dwi.bval`：b 值（每个方向一个数值）
  - `_dwi.bvec`：梯度方向（3×N）
  - `_dwi.json`：sidecar 元数据

缺少 bval/bvec，下游 `dwi-processing`（涡流校正、纤维追踪）无法进行。

## 转换后必须核对的三件事

### 1. bval/bvec 是否成功提取
dcm2niix 一般能从标准 DICOM 提取梯度信息，但某些厂商（尤其 Philips、部分 GE 协议）把梯度方向放在私有标签里，可能提取失败或为空。转换后检查：
- bval 文件行数/列数与体积数一致
- bvec 不全为 0（全 0 说明未提取成功）
- b0 体积（bval=0）数量与协议预期一致

若失败，尝试：更新 dcm2niix 版本、检查是否为 enhanced DICOM、或从厂商导出的原始梯度表手动补齐。

### 2. 梯度方向是否正确
方向错误会导致纤维追踪结果整体错误但不报错——最隐蔽的坑。确认：
- bvec 坐标系与 NIfTI 图像方向一致（dcm2niix 通常已转到图像坐标系，但跨工具时需复核）
- 如与已知解剖结构（如胼胝体、皮质脊髓束）追踪结果矛盾，优先怀疑方向翻转（某一轴符号相反）

### 3. 多壳 / 反相位编码
- 多壳（multi-shell）数据：确认所有 shell 的 b 值都进入了 bval，不同 shell 未被拆成多个序列。
- 若采集了反相位编码 b0（用于 topup 场校正），单独转换并命名，BIDS 中用 `dir-<label>` 实体（如 `dir-AP` / `dir-PA`），sidecar 中 `PhaseEncodingDirection` 与 `TotalReadoutTime` 必须存在——这两个字段是 topup/eddy 场校正的前提。

## sidecar 必需字段
下游校正依赖：`PhaseEncodingDirection`、`TotalReadoutTime`（或 `EffectiveEchoSpacing` + 矩阵）、`EchoTime`。缺失时先尝试从协议文档或原始 DICOM 私有标签中查找。**查不到时向用户询问具体值，或在 sidecar/日志中明确标记该字段缺失，不得填入猜测值或行业"典型值"顶替**——错误的相位编码方向或读出时间会让场校正结果看起来正常但实际是错的，属于最难事后发现的错误类型。
