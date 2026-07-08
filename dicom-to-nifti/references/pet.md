# PET（pet）：转换要点与多示踪剂处理

PET 的 BIDS 规范（BIDS-PET）纳入标准较晚，字段要求比 MR 更严格，尤其是示踪剂和放射性相关信息。

## BIDS 命名
- `sub-<label>[_ses-<label>]_trc-<tracer>_pet.nii.gz`
- `trc-<tracer>` 实体标识示踪剂，**使用化合物全称**，且整个数据集内保持统一一致。注意：BIDS 实体 label 只允许字母数字，化合物名内**不加连字符**。
  - tau 类（flortaucipir / AV1451）：`trc-tau18FAV1451`
  - amyloid 类（florbetapir / AV45）：`trc-beta18FAV45`；PIB：`trc-beta11CPIB`
  - FDG（若有）：`trc-18FFDG`
- 命名前缀语义：amyloid 用 `beta`（amyloid-beta），tau 用 `tau`，便于下游一眼区分病理蛋白类型，后接放射性核素+化合物代号。
- 下游按此 `trc-` 标签区分 tau vs amyloid 分析。建议在 dcm2bids 配置里用 header 的示踪剂信息（`Radiopharmaceutical` 标签，`(0018,0031)`）自动映射，而非依赖序列名。

## 转换后必须核对

### 1. 衰变校正（decay correction）
放射性示踪剂随时间衰变，强度值是否已做衰变校正直接影响 SUVR 定量。确认 sidecar 中 `ImageDecayCorrected` 与 `ImageDecayCorrectionTime` 存在且正确。若原始数据未校正而下游假设已校正，SUVR 会系统性偏差。

### 2. 帧时间信息（frame timing）
动态 PET（多帧）需要每帧的时间信息用于建模或加窗求和。BIDS-PET 要求 sidecar 提供 `FrameTimesStart` 与 `FrameDuration`。这些常藏在 DICOM 私有标签，dcm2niix 默认可能提取不全——转换后务必核对帧数与时间数组长度一致。静态扫描（单帧 SUVR）此项要求较松，但仍建议记录采集窗口。

### 3. 放射性与注射信息
BIDS-PET 要求（用于定量与方法学描述）：`TracerName`、`TracerRadionuclide`、`InjectedRadioactivity`、`InjectedMass`、`MolarActivity`、`InjectionStart`。这些多来自扫描记录或 DICOM 剂量标签。**查不到时向用户索取扫描单/PACS 记录中的原始值，或在 sidecar/日志中标记缺失；不得用同类示踪剂的"行业典型剂量"等固定值顶替**——`InjectedRadioactivity` 等字段直接影响 SUVR 定量计算，填错值比留空更危险，因为错误会被当作真实数据一路传到分析结果。

## 与下游的衔接
- `cross-modal-registration` 会把 T1 解剖分区配准到 PET 空间，用于提取各脑区示踪剂摄取。
- `pet-processing` 计算 SUVR 时，**参考区因示踪剂而异**：amyloid 常用小脑灰质，tau 常用小脑灰质或脑桥/白质参考——这是领域内公认惯例，`pet-processing` 可作为默认参考起点，但仍需向用户确认所用参考区是否符合其研究协议，不应不加说明地固定使用某一种；这一步属于 `pet-processing` 的分析逻辑，但转换阶段要保证 `trc-` 标签准确，否则下游会选错参考区。
- 多示踪剂同一被试：确保 tau 和 amyloid 扫描的 `trc-` 与（如适用）`ses-` 正确区分，不要混淆。

## 去标识化注意
PET 常与 CT（衰减校正用）一同采集，CT 若含头部可重建面部，去标识时一并考虑（见同目录下 `anat.md` 的 defacing 讨论）。
