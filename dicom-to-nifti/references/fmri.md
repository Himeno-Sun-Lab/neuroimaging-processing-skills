# fMRI（func）：静息态与任务态转换要点

你的数据同时包含静息态和任务态，两者 BIDS 命名和必需元数据不同。

## BIDS 命名
- 静息态：`sub-<label>[_ses-<label>]_task-rest_bold.nii.gz`
- 任务态：`sub-<label>[_ses-<label>]_task-<任务名>_bold.nii.gz`（任务名用简短小写，如 `task-nback`、`task-faces`）
- 多次运行用 `run-<index>`；多回波用 `echo-<index>`。
- **任务态必须配套事件文件**：`sub-..._task-<任务名>_events.tsv`，含 onset、duration、trial_type 列。这是任务态分析的前提，静息态不需要。事件信息通常来自实验刺激程序的日志（E-Prime/PsychoPy 等），不在 DICOM 里——转换后需从实验记录单独整理生成。

## 转换后必须核对

### 1. Slice timing（切片时间）
下游切片时间校正依赖 sidecar 的 `SliceTiming` 数组（每个切片的采集时刻）。dcm2niix 通常能提取，但确认：
- `SliceTiming` 数组长度与切片数一致
- 多波段采集时，同一波段内的切片时间相同（见下）
若 `SliceTiming` 缺失，先尝试从协议的采集顺序（顺序/交错/多波段）手动重建；**若协议信息也拿不到，向用户询问采集顺序，不得假设"常见的交错采集"之类的通用值**，否则切片时间校正会在错误假设下静默进行。

### 2. 多波段（multiband / SMS）
现代 fMRI 常用多波段同时采集多个切片。确认 sidecar 中 `MultibandAccelerationFactor`（或等价字段）存在。多波段会改变 `SliceTiming` 的结构（成组同时采集），若下游工具未正确识别多波段因子，切片时间校正会出错。

### 3. TR 与场校正相关字段
- `RepetitionTime`（TR）：必需，几乎所有下游步骤都用。**缺失时向用户核实协议参数，不得套用某一常见 TR 值（如 2 秒）顶替**。
- 若采集了反相位编码或 fieldmap 用于畸变校正：`PhaseEncodingDirection`、`TotalReadoutTime` 必须存在，缺失处理原则与 DWI 一致（见同目录下 `dwi.md`：查不到就问，不猜测）。fieldmap 按 BIDS `fmap/` 规范单独组织，并在 sidecar 用 `IntendedFor` 指向对应的 bold 文件。

## 与下游的衔接
- `cross-modal-registration` 会把 T1 解剖分区配准到 fMRI 空间（注意 EPI 几何畸变，配准前可能需先做畸变校正）。
- `fmri-processing` 做运动校正、切片时间校正、配准、平滑、功能连接分析。
- 静息态与任务态在下游分析路径不同：静息态走功能连接/网络分析，任务态走 GLM 建模（依赖 events.tsv）。转换阶段保证 `task-` 标签和 events.tsv 正确，下游才能正确分流。
