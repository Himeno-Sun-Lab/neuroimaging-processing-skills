---
name: dwi-processing
description: 用 MRtrix3 做弥散成像（DWI/DTI）完整处理与结构连接分析。触发词：DWI/DTI 处理、弥散预处理、eddy/topup、去噪、纤维追踪/tractography、CSD/FOD、结构连接/connectome、FA/MD/AD/RD、纤维束重建、SIFT2。含预处理（去噪、去 Gibbs、topup/eddy、偏置场校正）、CSD、概率追踪（iFOD2+ACT+SIFT2）、连接矩阵、张量标量图、特定纤维束定量。消费 cross-modal-registration 传播到 DWI 空间的分区作连接组节点。与 cross-modal-registration 是往返关系：本 skill 先预处理产出 mean b0 供配准，配准传回分区后本 skill 再建连接矩阵——用户要求"DWI 一路做到连接矩阵"时，中间需穿插配准步骤。
---

# DWI 处理（预处理、追踪、连接组、标量与纤维束）

用 MRtrix3 从 BIDS 原始 DWI 走到结构连接矩阵、张量标量图和特定纤维束定量。

## 附带脚本（scripts/）

本 skill 把 references 里的命令固化为可直接调用的脚本，优先用脚本、不逐条手敲（脚本内已处理顺序、参数校验、缺失即报错、BIDS 命名、meta.json 记录与 status.tsv）。每个脚本 `--help` 或读脚本头有用法。

| 脚本 | 阶段 | 作用 |
|---|---|---|
| `prepare_pe_params.py` | 1 | 从 BIDS JSON 取 `PhaseEncodingDirection`/`TotalReadoutTime`；**缺相位编码方向即报错不猜** |
| `preprocess_dwi.sh` | 1 | 去噪→去 Gibbs→dwifslpreproc(topup/eddy)→偏置场→脑掩膜+mean b0（有无反相编码自动分支） |
| `estimate_fod.sh` | 2 | 按 shell 结构自动选 tournier+csd（单壳）或 dhollander+msmt_csd+mtnormalise（多壳） |
| `run_tractography.sh` | 2 | 5tt(ACT)→变换到 DWI(线性)→iFOD2 追踪→SIFT2；`--select N` 必填 |
| `build_connectome.sh` | 2 | tck2connectome（SIFT2 加权、对称、去对角）+ 空节点 QC |
| `dwi_scalars.sh` | 2 | 低 b shell→dwi2tensor→FA/MD/AD/RD（多壳自动只取低 b） |

脚本里的 Python 解释器用 `$PYTHON`（默认 `python3`，仅用标准库）；如项目约定专用环境，把 `PYTHON` 指向该环境的 python 可执行文件。纤维束提取（bundles）因 ROI 方案随目标束而异、需逐例确认，未固化为脚本，按 `references/bundles.md` 用 `tckedit` 手工进行。

## 与 cross-modal-registration 的时序（关键，先读）

本 skill 与 `cross-modal-registration` 不是简单上下游，而是**三段式往返**，务必按此顺序，不要指望一次跑完：

1. **本 skill 阶段一 · 预处理**：从 BIDS 原始 DWI 做去噪→去 Gibbs→topup→eddy→偏置场校正，产出预处理后的 DWI 和 **mean b0**。
2. **cross-modal-registration**：用阶段一产出的 mean b0 做 T1→DWI 配准，把 `t1-t2-structural-processing` 的分区传播到 DWI 空间，产出 `space-dwi_desc-<atlas>_dseg.nii.gz`。（配准必须用预处理后的 DWI——未校正数据上配准会去补偿本该由 eddy/topup 解决的畸变。）
3. **本 skill 阶段二 · 追踪与连接**：用预处理后的 DWI 做 CSD、追踪、标量拟合；用配准传播回的 `space-dwi` 分区做连接矩阵。

数据在各 skill 间通过 BIDS derivatives 文件传递（读对方产出的数据文件是正常数据流）。若用户一次性要求"处理 DWI 到连接矩阵"，需说明中间必须穿插配准步骤，按此三段推进，不要跳过配准直接用未对齐的分区。

## 核心原则（务必遵守）

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**关键参数缺失时，询问用户或明确返回"缺失"，不得使用固定值代替。** 除非该值是领域内公认的惯例（如"多数扫描仪默认交错采集顺序"这类有据可查的标准约定），否则一律不得为了让流程跑通而临时填一个数字、选一个方向、编一个默认路径。使用惯例值时需在输出中明确注明"按惯例假设"，让下游和用户都能看到这是假设而非实测值。宁可中断当前病例、记入待处理清单并询问，也不能悄悄用猜测值继续——这类静默填值最危险，因为下游分析结果会看起来正常却是错的，而且很难被事后发现。所有"从协议/原始数据补齐"的表述，均指"查得到就用查到的值；查不到就问用户或标记缺失"，不是"查不到就估一个"。
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **预处理步骤顺序不可乱。** 去噪（dwidenoise）必须在最前、在任何会改变噪声分布的操作（如 Gibbs 去除、eddy 插值）之前，否则去噪的噪声模型假设被破坏。完整顺序见 `references/preprocessing.md`，不要为图省事跳步或调换顺序。
3. **模型按数据的 shell 结构选择，不猜。** 单壳与多壳数据用不同的响应函数估计和 CSD（单壳单组织 vs 多壳多组织 MSMT-CSD）；张量拟合（FA/MD）只在低 b 值有效，多壳数据必须先提取低 b shell 再拟合，不能对全部 shell 直接拟合张量。数据的 b 值结构不明时先探查确认，不要默认按单壳或多壳处理。见 `references/tractography.md` 和 `references/scalar-metrics.md`。
4. **概率追踪结果有固有随机性，参数必须完整记录。** 概率追踪每次运行结果不完全相同。必须记录 streamline 数量、追踪算法与全部参数、SIFT/SIFT2 设置、随机种子（如工具支持），写入日志，使结果可解释、可复现说明。不得只报告一个连接矩阵而不记录其生成参数。
5. **QC 不通过不放行。** 预处理后（eddy 质控、FOD 合理性）、追踪后（streamline 空间分布）、连接矩阵（是否有异常空行/离群）都要 QC，未通过不交给下游或写入正式 derivatives。见各 `references/*.md` 的 QC 要点。
6. **重采样按数据类型选插值方法。**
<!-- CONVENTIONS:interpolation-methods:START -->
**插值方法由被重采样数据的类型决定，与目标空间（DWI/PET/fMRI/标准空间）无关。** 目标空间只影响用哪种配准，不影响插值方法。重采样任何数据前先判断它属于哪类：
- **离散标签图/分区、二值 mask/ROI**（如 `aparc+aseg`、传播的 dseg、病变 mask、纤维束 ROI）：用**最近邻**（ANTs `NearestNeighbor` / FSL `nearestneighbour`）。线性/样条会在边界产生不存在的中间标签值，破坏离散性。
- **连续强度图**（T1、mean b0、mean BOLD 等）：用**线性或样条**（`Linear`/`BSpline` / `trilinear`/`spline`），不得用最近邻（会产生阶梯伪影）。
- **组织概率图**（灰/白质/CSF 概率）：用线性/样条，且**重采样后必须重新归一化**使各类别概率和为 1。
- **PET 定量图**（SUVR 等）：用**线性**，避免 BSpline 的过冲影响定量。
两个工具的默认插值都不是最近邻，**必须显式指定**，不要依赖默认值。二值 mask 若为下游需要而故意用"线性+阈值"平滑边界，属需用户确认的分析选择，不是默认行为，须在日志注明。
<!-- CONVENTIONS:interpolation-methods:END -->
   本 skill 涉及的具体应用：5tt 图（连续概率）配到 DWI 空间用线性；FA/MD（连续）如需到标准空间用线性/样条；纤维束 ROI（离散）用最近邻。详见对应 `references/*.md`。

## 长任务监控

<!-- CONVENTIONS:long-task-monitoring:START -->
对耗时很长的处理步骤（如 recon-all、fMRIPrep、eddy、tractography，动辄数十分钟到数小时），不能启动后就不管、直到结束才发现出错。应在运行期间做间隔检查（heartbeat/进度监控），及时发现卡死或异常：定期查看该步骤的日志/输出是否仍在推进（如日志有新行、临时输出在增长、进程存活），而非仅在结束时判断成败。发现长时间无进展（超过该步骤合理预期而输出/日志停滞）时，判定为疑似卡死，记入 `*_status.tsv`（如标 `stalled` 或 `needs_review`）并提示用户，而不是无限等待。间隔阈值按步骤合理耗时设定，缺少依据时询问用户或用保守值并注明。批量场景下由 `batch-queue-management` 统一监控各作业的存活与进度，单 skill 内则对其长任务步骤做基本的进度检查。
<!-- CONVENTIONS:long-task-monitoring:END -->

## 工具链确认与项目配置

<!-- CONVENTIONS:toolchain-check:START -->
**每个 skill 在某项目第一次运行相关处理时，先向用户确认将要用到的工具链，并把确认结果固化为项目配置文件，供后续所有对话查阅、不再重复询问。**

判断是否"首次"的依据是项目根目录下的配置文件 `.neuroimaging-tools.yaml` 是否存在且包含本 skill 所需工具的条目：
- **存在且完整** → 直接读取其中记录的环境和工具路径使用，不再询问。
- **不存在或缺本 skill 所需条目** → 进入首次确认流程（见下），确认后写入/补全该文件。

首次确认流程：
1. 列出本 skill 将用到的工具链（如 FreeSurfer、MRtrix3、ANTs、FSL、fMRIPrep、dcm2niix、Snakemake、Nilearn 等，按 skill 而定），向用户确认它们的位置/版本。用"工具可用性与本地文档"原则核实实际可用性（查 `--version`/`--help`，不猜）。
2. **特别确认 Python 环境的位置**：明确使用哪个 Python 环境，**默认使用专用的 conda/mamba 环境**；**不要在系统 Python、Homebrew Python、或 FSL 自带 Python 下运行**本套流程的 Python 代码（这些环境的包版本可能与流程要求冲突、或污染 FSL 自身依赖），除非用户主动明确要求用某个特定解释器。若探测到当前默认 python 指向系统/brew/FSL 的解释器，提醒用户并请其指定专用 conda/mamba 环境。
3. 把确认好的、skill 间共通的环境与工具设置写入项目根目录 `.neuroimaging-tools.yaml`（conda 环境名/路径、各工具可执行文件位置与版本、容器镜像、硬件/资源设置等），并在项目的 `CLAUDE.md`（或 `AGENT.md`，若项目用该约定）中加一段说明，指向该 yaml 并注明"已确认的工具链不要重复询问"，使后续任何新对话都能自动获知。

配置文件是 skill 间共享的单一数据源：一个 skill 首次确认并写入后，其它 skill 直接复用其中共通的条目（如 Python 环境、FSL/ANTs 路径），只需补充自己特有的工具。任何一项与记录不符或工具实际不可用时，按"工具可用性与本地文档"原则处理并提示用户更新配置，不静默使用不符的环境。
<!-- CONVENTIONS:toolchain-check:END -->

## 工具可用性与本地文档

<!-- CONVENTIONS:prefer-local-tool-docs:START -->
当已有工具无法按需求使用时（报错、版本不符、依赖缺失、参数不被识别等），**优先查询该工具的本地帮助文档与自带信息**（如 `--help`/`-h`、`man`、`--version`、工具自带的 usage/文档、已安装的 README），据此判断正确用法和当前环境下的实际能力——**不要依托训练知识或网络搜索去猜测**某个参数、版本行为或用法（训练知识可能过时，网络信息可能与本地实际安装的版本不符，猜测会导致用错参数或误判能力）。只有在通过本地帮助文档确认该工具在当前环境下**确实无法**满足需求后，才向用户反馈：说明具体问题（哪个工具、什么版本、缺什么依赖、哪个功能不可用），并给出推荐的解决方案（如升级到某版本、安装某依赖、改用某替代方案），供用户决定。不擅自用猜测的用法硬跑、也不静默降级。
<!-- CONVENTIONS:prefer-local-tool-docs:END -->

## 输入契约（BIDS raw）

<!-- CONVENTIONS:bids-input-contract:START -->
**处理类 skill（`t1-t2-structural-processing` / `dwi-processing` / `pet-processing` / `fmri-processing` / `cross-modal-registration`）的原始输入必须来自 `dicom-to-nifti` 产出的 BIDS raw，不得在本 skill 内私自把 DICOM 转成 NIfTI 绕过 BIDS 层。** 这条与 `bids-output-contract` 配对：一个负责产出规范 raw，其余负责只从规范 raw 消费。

**适用范围（重要，避免把轻量使用卡死）**：本约定针对**从 DICOM 起步**或**已有一个 BIDS 数据集在多 skill 间流转**的情形——此时转换必须走 `dicom-to-nifti`，且不得只处理手头有的模态而把别的留在 BIDS 之外。判据是"**有没有 DICOM 要转 / 是不是在一条 BIDS 流水线里**"，不是"文件名像不像 BIDS"。若用户只是**临时**递来一个（或几个）已有的 NIfTI 让某个 skill 单独跑一下（如"把这个 T1 分个区""给这两幅图配个准"），既不涉及 DICOM 转换、也不要求纳入某个 BIDS 数据集，则**直接处理即可，属正常轻量用法，不必强套 dcm2bids/conversion_status 全套仪式**；只需做到：(a) 不臆造缺失的元数据（缺就问或标缺失，见 `missing-parameter-principle`）、(b) 在输出里注明输入不是来自标准 BIDS raw。换言之，这条堵的是"有 DICOM/有流水线却私自绕过"，不是给一次性小任务强加流程负担。

开工前的**输入前置检查**（缺失即停，不得跳过）：
1. 确认本 skill 所需模态的 BIDS raw 存在：`<BIDS根>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/` 下有对应的 `*.nii.gz` 及其 sidecar（DWI 另需 `.bval/.bvec`），并核对 `sourcedata/conversion_status.tsv` 中该被试/模态状态为 `done`。
2. **若所需模态的 raw 不在 BIDS 里**：回到 `dicom-to-nifti` 把该模态补转进 BIDS（更新 `conversion_status.tsv`），再回来处理。**严禁**为了"先跑通"而临时用 `dcm2niix`/自制脚本把 DICOM 直接转进工作区——这会造成 raw 只有部分模态进 BIDS、数据集不一致、不可复核。也不得只处理手头已有的模态而默默把缺的模态留在 BIDS 之外。
3. 状态为 `needs_review`/`failed` 的模态按其性质处理（人工确认 / 排错重转），不要拿半成品或存疑数据往下跑。

**输出布局**：处理产物一律写入 `derivatives/<skill-name>/sub-<label>[/ses-<label>]/{anat,dwi,pet,func}/`（BIDS-Derivatives 命名，derivatives 根目录含带 `GeneratedBy` 的 `dataset_description.json`）。不得把 raw、中间、最终产物混在一个扁平 `work/` 目录，也不得把衍生 NIfTI 回写进 raw 的 `sub-` 目录污染原始数据。纯中间/临时文件放该 skill 自己的 `derivatives/<skill>/sub-.../work/`（或独立 scratch 区），最终交付物用 BIDS-Derivatives 命名与目录。

**偏离须显式获批**：确无 DICOM、只拿到第三方散装 NIfTI 等特殊情况下要偏离本约定，先向用户说明并取得同意，并在 `sourcedata/` 的状态文件里注明数据来源与偏离原因，不静默走捷径。
<!-- CONVENTIONS:bids-input-contract:END -->

## 前置检查

```bash
mrconvert -version      # MRtrix3
dwifslpreproc           # MRtrix3 封装，底层调用 FSL topup/eddy
flirt -version          # FSL（eddy/topup 依赖）
```

确认上游输入：`dicom-to-nifti` 产出的 BIDS DWI（`dwi.nii.gz` + `.bval`/`.bvec` + `.json`，且 `.json` 含 `PhaseEncodingDirection`、`TotalReadoutTime`——topup/eddy 必需，缺失按核心原则第 1 条询问或标记，不猜测）。若采集了反相位编码 b0（`dir-<label>` 命名），一并确认可用于 topup。

**多线程加速**：MRtrix3 命令普遍支持 `-nthreads <N>` 指定线程数（dwidenoise、dwi2fod、tckgen、tcksift2 等，其中追踪 tckgen 最耗时、并行收益最大）。FSL eddy 支持多线程（`OMP_NUM_THREADS`）及 GPU 版（`eddy_cuda`，若环境有 GPU 可大幅加速）。实际可用选项/GPU 是否可用以本地各工具的 `--help` 与环境为准（按"工具可用性与本地文档"原则确认，不凭记忆）。批量时单任务线程数与并行被试数的权衡见 `batch-queue-management`。

## 标准流程

### 阶段一：预处理

去噪 → 去 Gibbs → topup（有反相编码时）→ eddy → 偏置场校正 → 生成 mean b0。用 `scripts/preprocess_dwi.sh` 一步跑完（内部按 `prepare_pe_params.py` 取 PE/读出时间，有无反相编码 b0 自动走 topup 或仅 eddy 分支并告警）；详细命令、顺序与 QC 见 `references/preprocessing.md`。产出预处理后 DWI 与 mean b0，供配准使用。

```bash
scripts/preprocess_dwi.sh <raw_dwi.nii.gz> <deriv_root> <sub-label> [--rpe-b0 <b0>] [--nthreads N]
```

### （穿插）cross-modal-registration

由 `cross-modal-registration` 用 mean b0 完成 T1→DWI 配准与分区传播（见"时序"一节）。本 skill 在此暂停，待其产出 `space-dwi_desc-<atlas>_dseg.nii.gz` 后继续。

### 阶段二：CSD、追踪、连接、标量、纤维束

1. **响应函数 + CSD**：`scripts/estimate_fod.sh <preproc_dwi> <mask> <outdir> <prefix>` 按 shell 结构自动选算法估 FOD。见 `references/tractography.md`。
2. **纤维追踪**：`scripts/run_tractography.sh --fod <wmfod.mif> --ref <meanb0> --select <N> --aparc <aparc+aseg> --transform <T1→DWI仿射> --outdir <d> --prefix <sub>`——iFOD2+ACT+SIFT2；5tt 从 T1/FreeSurfer 生成并用配准变换（线性插值）对齐到 DWI 空间，`--select` 必填。见 `references/tractography.md`。
3. **连接矩阵**：`scripts/build_connectome.sh --tck <tracks> --weights <sift2> --dseg <space-dwi_desc-<atlas>_dseg> --out <connectome.tsv>`——SIFT2 加权、对称、去对角，附空节点 QC。见 `references/connectome.md`。
4. **张量标量图**：`scripts/dwi_scalars.sh <preproc_dwi> <mask> <outdir> <prefix>`——低 b shell 拟合张量得 FA/MD/AD/RD（多壳自动取低 b）。见 `references/scalar-metrics.md`。
5. **特定纤维束**：从全脑 tractogram 用 ROI 提取或自动分割，做沿束定量（ROI 方案逐例确认，用 `tckedit` 手工进行）。见 `references/bundles.md`。

### 运行日志与恢复

维护 `<BIDS根>/derivatives/dwi-processing/sourcedata/dwi_status.tsv`，格式与前序 skill 一致（`status`：`in_progress`/`done`/`needs_review`/`failed`），并区分阶段（预处理/追踪/连接）。断点恢复方式同前序 skill：跳过 done、清理重跑 in_progress、不静默跳过 failed/needs_review。追踪的关键参数（streamline 数、SIFT2 设置等，核心原则第 4 条）一并记入。跨被试调度归 `batch-queue-management`。

## 输出（BIDS Derivatives）

放在 `derivatives/dwi-processing/`：

```
<BIDS根>/derivatives/dwi-processing/
├── dataset_description.json
├── sourcedata/dwi_status.tsv
└── sub-<label>/[ses-<label>/]dwi/
    sub-..._desc-preproc_dwi.nii.gz (+ .bval/.bvec/.json)   ← 预处理后 DWI
    sub-..._desc-brain_mask.nii.gz
    sub-..._space-dwi_desc-meanb0_dwi.nii.gz                ← mean b0（供配准）
    sub-..._model-tensor_param-FA_dwimap.nii.gz             ← FA（MD/AD/RD 同式）
    sub-..._desc-<atlas>_connectome.tsv                     ← 连接矩阵
    sub-..._desc-<atlas>_meta.json                          ← 追踪/SIFT2 参数记录
    sub-..._desc-<bundle>_tractography.tck                  ← 特定纤维束（如需）
```

- 预处理后 DWI、mean b0 是配准和后续分析的输入；命名保持 `sub-`/`ses-` 与上游一致。
- 连接矩阵的 `desc-<atlas>` 与 `cross-modal-registration` 传播用的 atlas 标签一致，便于对应。
- 每个连接矩阵配套 `meta.json` 记录生成参数（核心原则第 4 条）。
- 只有通过 QC 的结果写入；未通过的在 `dwi_status.tsv` 标记。

## 与下游 skill 的衔接

- `neuroimaging-methods-text` 会读取 `meta.json` 和 `dwi_status.tsv` 生成方法学描述（预处理步骤、追踪参数、图谱等），因此参数记录务必完整准确。
- 连接矩阵和标量图供用户做后续统计分析，本 skill 不做组间统计（那属于分析层，非本 skill 范围）。

## 完成后

<!-- CONVENTIONS:methods-text-prompt:START -->
处理步骤成功完成后（尤其一个 skill 的主要产出已生成并通过 QC），主动**询问用户**是否要为刚完成的步骤生成或更新论文方法学描述文本——因为本套 skill 已在每步记录了 `meta.json`（参数）和 `*_status.tsv`（状态/样本），正是生成方法学的数据来源，趁数据新、上下文清晰时生成最准确。这是**询问**，不是自动生成：得到用户肯定答复后，再由 `neuroimaging-methods-text` skill 处理；用户不需要就跳过，不擅自生成、也不反复追问。方法学文本的生成逻辑不在本步 skill 内实现，只发出询问。
<!-- CONVENTIONS:methods-text-prompt:END -->

## 常见问题排查

- eddy 后仍有明显畸变：检查是否有反相位编码数据做了 topup；BBR 配准不能替代场校正（见 `cross-modal-registration` 的相关说明）。
- FOD 在灰质/CSF 出现大量虚假峰：多为响应函数估计不当或未用多组织 CSD，见 `references/tractography.md`。
- 连接矩阵大量空行：常为分区与 DWI 空间未对齐（配准问题）或分区标签与节点定义不匹配，回到配准步骤核对。
- FA 值整体异常偏高/低：检查是否误用多壳全部数据拟合张量，见 `references/scalar-metrics.md`。
