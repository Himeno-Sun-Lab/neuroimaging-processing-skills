---
name: cross-modal-registration
description: 把 T1 解剖分区（FreeSurfer 原生分区，或 Schaefer/AAL 等标准空间图谱）配准并传播到 DWI/PET/fMRI 各模态空间，并提供个体空间↔MNI 的双向变换。触发词：跨模态配准、T1 配准到 DWI/PET/fMRI、ROI/图谱传播、变形场、空间对齐、结构-功能/结构-代谢联合分析准备、把分区/分割结果用到某模态上；用户没说"配准"二字也应触发。综合用 ANTs 和 FSL 按目标空间选配准策略（刚性/BBR/非线性），fMRI 变换复用 fMRIPrep 不重算。本 skill 是 t1-t2-structural-processing 与 dwi/pet/fmri-processing 之间的枢纽，产出严格 BIDS Derivatives 的双向变换与传播后的 ROI。
---

# 跨模态配准（枢纽 skill）

把 T1 的解剖分区结果配准、传播到 DWI、PET、fMRI 各自的空间。这是所有需要"结构像 ROI + 其他模态信号"的分析（结构/功能连接、病理蛋白区域分布、功能活动定位）共同依赖的一步。上游依赖 `dicom-to-nifti`（提供 BIDS 原始数据）和 `t1-t2-structural-processing`（提供 T1 分割/分区结果）；下游被 `dwi-processing`、`pet-processing`、`fmri-processing` 消费。

## 核心原则（务必遵守）

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**关键参数缺失时，询问用户或明确返回"缺失"，不得使用固定值代替。** 除非该值是领域内公认的惯例（如"多数扫描仪默认交错采集顺序"这类有据可查的标准约定），否则一律不得为了让流程跑通而临时填一个数字、选一个方向、编一个默认路径。使用惯例值时需在输出中明确注明"按惯例假设"，让下游和用户都能看到这是假设而非实测值。宁可中断当前病例、记入待处理清单并询问，也不能悄悄用猜测值继续——这类静默填值最危险，因为下游分析结果会看起来正常却是错的，而且很难被事后发现。所有"从协议/原始数据补齐"的表述，均指"查得到就用查到的值；查不到就问用户或标记缺失"，不是"查不到就估一个"。
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **图谱选择不猜测**。原生 FreeSurfer 分区（Desikan-Killiany/Destrieux）和标准空间图谱（Schaefer/AAL 等）适用场景不同，且流程步骤不同（是否需要先做 T1→MNI 非线性配准）。用户没有明确指定分析要用哪套图谱时，必须询问，不得默认选一套——选错图谱会让整个下游连接性/定量分析的 ROI 定义都是错的。见 `references/atlas-selection.md`。
3. <!-- CONVENTIONS:interpolation-methods:START -->
**插值方法由被重采样数据的类型决定，与目标空间（DWI/PET/fMRI/标准空间）无关。** 目标空间只影响用哪种配准，不影响插值方法。重采样任何数据前先判断它属于哪类：
- **离散标签图/分区、二值 mask/ROI**（如 `aparc+aseg`、传播的 dseg、病变 mask、纤维束 ROI）：用**最近邻**（ANTs `NearestNeighbor` / FSL `nearestneighbour`）。线性/样条会在边界产生不存在的中间标签值，破坏离散性。
- **连续强度图**（T1、mean b0、mean BOLD 等）：用**线性或样条**（`Linear`/`BSpline` / `trilinear`/`spline`），不得用最近邻（会产生阶梯伪影）。
- **组织概率图**（灰/白质/CSF 概率）：用线性/样条，且**重采样后必须重新归一化**使各类别概率和为 1。
- **PET 定量图**（SUVR 等）：用**线性**，避免 BSpline 的过冲影响定量。
两个工具的默认插值都不是最近邻，**必须显式指定**，不要依赖默认值。二值 mask 若为下游需要而故意用"线性+阈值"平滑边界，属需用户确认的分析选择，不是默认行为，须在日志注明。
<!-- CONVENTIONS:interpolation-methods:END -->
   完整对照表（含每种工具的确切参数写法、二值 mask 特殊情况、ANTs MultiLabel 选项、重采样前检查清单）见 `references/interpolation.md`，动手前先查一遍。
4. **配准结果必须过 QC 才能放行**，不得只要流程跑完不报错就默认配准正确。至少目视检查一次配准后的边缘对齐（叠加轮廓线），并记录进日志（见"运行日志与 QC"）。配准是这套流程里最容易"看起来对、实际上偏了几毫米"的一步，静默错误会污染所有下游 ROI 结果。
5. **变形场组合优先一步到位，避免多次重采样**。图谱在标准空间、目标是目标模态空间时，应组合 T1→标准空间的变形场和 T1→目标空间的变换成单个复合变换，对图谱做一次重采样，而不是先重采样到 T1 空间、再重采样到目标空间——多次重采样会累积插值误差，边界会明显变糊。见 `references/atlas-selection.md`。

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
antsRegistration --version
flirt -version   # FSL
epi_reg           # FSL，用于 T1-to-EPI 边界配准
```

**多线程加速**：ANTs 通过环境变量 `ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=<N>` 控制线程数，非线性配准（SyN，`antsRegistrationSyN.sh` 的 `-n` 选项）最耗时、并行收益最大。实际选项以本地工具 `--help` 为准（按"工具可用性与本地文档"原则）。

确认上游依赖已就绪：`t1-t2-structural-processing` 是否已产出分割/分区结果（FreeSurfer `aparc+aseg` 或等价物）；目标模态数据是否已完成必要的预处理（DWI 需已做涡流/场校正，否则配准会去补偿本该由预处理解决的形变，效果不可靠）——若这些前置步骤未完成，向用户说明依赖关系，不要在未校正的数据上直接配准。fMRI 不在本 skill 单独配准（复用 fMRIPrep 变换，见双向变换一节），但需确认 fMRIPrep 已完成且其配准 QC 通过。

## 工具分工（按目标空间）

不同目标空间的配准性质不同，采用不同工具和策略，不是任选：

| 目标空间 | 配准性质 | 工具 | 原因 |
|---|---|---|---|
| T1 → PET | 刚性（6 自由度） | FSL FLIRT（互信息代价函数） | 同一被试解剖结构不变形，PET 与结构像强度关系差异大，互信息代价函数适合跨模态 |
| T1 → DWI | 边界配准（BBR），仿射 | FSL `epi_reg` 或 ANTs | DWI（尤其 b0）有 EPI 磁敏感畸变，边界配准利用组织边界对齐，比单纯强度配准更鲁棒 |
| T1 → fMRI (BOLD) | 复用 fMRIPrep 变换，本 skill 不重算 | fMRIPrep 产出 | fMRIPrep 已用 BBR 算好 BOLD↔T1↔MNI 变换，重算是浪费且可能不一致 |
| T1 → 标准空间（MNI） | 非线性（SyN） | ANTs `antsRegistrationSyN.sh` | 仅在需要标准空间图谱（如 Schaefer）时才需要，个体解剖差异大，需非线性形变场 |

具体命令、参数和易错点见对应 `references/*.md`。选哪些配准要跑，取决于本次分析需要哪些目标空间和哪套图谱（见下一节），不要不管三七二十一把所有配准都跑一遍。

**双向变换与 fMRI 的特殊处理**：本 skill 保存的每个配准都双向可用（正向+反向），支持数据在个体空间与 MNI 空间之间按需流动——个体空间结果（DWI 的 FA、PET 的 SUVR）可搬到 MNI 与 fMRI 对照，MNI 空间结果（fMRI 图谱、统计图）可搬回个体空间与 DWI/PET 对照。fMRI 的 BOLD↔T1↔MNI 变换**复用 fMRIPrep 已产出的**，本 skill 不重算。双向变换、fMRIPrep 复用、跨空间组合变换的具体做法见 `references/bidirectional.md`。

## 标准流程

### 第 1 步：确认分析需求

问清楚（或从上下文/用户既往说明中提取）本次需要：
- 传播到哪些目标空间（DWI / PET / fMRI，可多选）
- 用哪套图谱（原生 FreeSurfer 分区，还是标准空间图谱如 Schaefer；见 `references/atlas-selection.md` 帮助用户判断，但最终选择需用户确认，不能替用户决定）

这一步直接决定后面要跑哪些配准，缺失时按核心原则第 2 条询问，不要猜。

### 第 2 步：配准到所需目标空间

按"工具分工"表，对本次分析实际需要的目标空间执行对应配准。若图谱是标准空间图谱，额外执行 T1→MNI 非线性配准（见 `references/atlas-selection.md`）。

### 第 3 步：传播图谱

用第 2 步得到的变换（或组合变换），把所选图谱重采样到目标空间。**必须最近邻插值**（核心原则第 3 条）。

### 第 4 步：QC

- 目视检查配准叠加图（结构像轮廓叠在目标模态上，检查脑室、脑皮层边缘是否对齐）。
- 检查传播后的 ROI mask 是否落在目标图像的脑组织范围内（是否有 ROI 大片落到颅骨外或图像边缘，提示配准失败）。
- <!-- CONVENTIONS:registration-similarity-qc-alert:START -->
配准完成后，除目视检查边缘对齐外，还应计算一个与所用代价函数/配准方法匹配的定量相似度指标（如 FSL FLIRT 的代价函数值、ANTs 配准收敛日志中的最终 metric 值，或对配准后图像独立复算的归一化互信息/相关比作为交叉核验），并与该指标在本项目同类配准（同工具、同目标空间、同代价函数）已知合格结果的分布做比较。**当指标明显低于该分布（提示对齐异常）时**，除按"QC 不通过不放行"标记该配准为 `needs_review` 外，还需**生成一张三视图（轴位/矢状/冠状）叠加图**（目标空间图像为底，源图像轮廓线或半透明叠加），随异常记录一并提供给用户查看。相似度指标异常低，很多时候根因**不在配准算法本身，而在原始数据**（受试者体位/覆盖范围问题、运动或其他伪影、误用的序列、甚至被试/session 错配），需要用户结合三视图目视判断根因，而不能默认"换个代价函数/初始化重跑"就想当然地解决——盲目重跑掩盖不了原始数据问题，还可能把一个数据错误"配"成看似过关的结果。具体截断线不设放之四海而皆准的固定数值（不同指标/工具的数值范围不可比），应参照该指标在本项目已知合格配准中的经验分布；缺少参照时向用户确认或明确标注"按经验假定"（呼应"关键参数缺失"原则），不得凭空定一个数字草率判定。
<!-- CONVENTIONS:registration-similarity-qc-alert:END -->
- 记录 QC 结果，见下节。**QC 不通过的配准不得放行给下游 skill 使用**，需重跑（换代价函数、检查输入质量）或标记为失败并询问用户。

### 第 5 步：写入运行日志

维护 `<BIDS根>/derivatives/cross-modal-registration/sourcedata/registration_status.tsv`，格式与 `dicom-to-nifti` 的 `conversion_status.tsv` 一致（`status` 取值：`in_progress`/`done`/`needs_review`/`failed`），额外增加 `target_space` 与 `atlas` 两列区分具体跑的是哪个配准。同样用于中断后的断点恢复，恢复方式与 `dicom-to-nifti` 的"中断与恢复"一节相同：跳过 done、清理重跑 in_progress、不静默跳过 failed/needs_review。因相似度指标过低标记 `needs_review` 时，在 tsv 备注列写明触发原因（"相似度低于经验分布"），三视图另存为 `sub-..._from-<源>_to-<目标>_desc-lowsim_qc.png`，路径也记入该行，方便用户直接打开核查。

## 输出（BIDS Derivatives）

<!-- CONVENTIONS:registration-derivatives-contract:START -->
本 skill 的输出遵循 BIDS Derivatives 规范，放在 `derivatives/cross-modal-registration/` 下：

```
<BIDS根>/derivatives/cross-modal-registration/
├── dataset_description.json        ← 含 GeneratedBy 字段说明处理链
└── sub-<label>/
    └── [ses-<label>/]
        ├── anat/
        │   sub-..._from-T1w_to-MNI152NLin2009cAsym_mode-image_xfm.h5   ← T1↔MNI（含反向）
        ├── dwi/
        │   sub-..._from-T1w_to-dwi_mode-image_xfm.txt
        │   sub-..._from-dwi_to-T1w_mode-image_xfm.txt                  ← 反向
        │   sub-..._space-dwi_desc-<atlas>_dseg.nii.gz
        ├── pet/
        │   sub-..._from-T1w_to-pet_mode-image_xfm.txt
        │   sub-..._from-pet_to-T1w_mode-image_xfm.txt                  ← 反向
        │   sub-..._space-pet_desc-<atlas>_dseg.nii.gz
        └── func/
            （fMRI 的 BOLD↔T1↔MNI 变换复用 fMRIPrep 产出，不在此重复生成，见下）
            sub-..._space-bold_desc-<atlas>_dseg.nii.gz                 ← 如需在 BOLD 原生空间的分区
```

- **变换双向可用**：每个个体模态（DWI/PET）与 T1 之间、以及 T1 与 MNI 之间的配准都保存正向和反向变换。ANTs 的 `.h5` 复合变换本身含正反向；FSL 线性变换额外存 `-inverse` 得到的反向 `.txt`。命名遵循 `from-<源>_to-<目标>_mode-image_xfm`，反向就是源目标对调。这样数据可按需在个体空间与 MNI 空间之间双向流动（个体结果→MNI 做跨模态对照，MNI 图谱→个体空间做结构连接）。
- **fMRI 变换复用 fMRIPrep，不重复生成**：fMRIPrep 已产出 BOLD↔T1w、T1w↔MNI152NLin2009cAsym 的高质量变换（在其 derivatives 的 `*_from-*_to-*_mode-image_xfm.h5`/`.txt`）。本 skill 不为 fMRI 重算配准，而是记录/引用 fMRIPrep 的变换路径，供跨模态数据流动使用。仅当需要在 BOLD 原生空间获得分区（如个体空间功能连接）时，用 fMRIPrep 的 MNI→BOLD 或 T1→BOLD 变换把分区传播过去。
- **跨模态数据流动的组合变换**：把个体空间结果（如 DWI 的 FA、PET 的 SUVR）搬到 MNI，用 `from-<模态>_to-T1w` 接 `from-T1w_to-MNI`；把 MNI 空间结果（如 fMRI 图谱或统计图）搬到某个体模态，用反方向组合。多段变换应组合成一次重采样，避免多次插值（见 interpolation 约定与本 skill 核心原则）。
- 传播后的离散图谱用 `space-<目标空间>_desc-<atlas标签>_dseg.nii.gz` 命名，`<atlas>` 标注具体图谱（如 `aparcaseg`、`schaefer400`），一次分析用了多套图谱就有多个 `desc-` 文件，不覆盖彼此。
- `desc-` 标签值必须与 `dicom-to-nifti` 输出契约中的模态命名及 `sourcedata/conversion_status.tsv` 中记录的病人/session 编码保持一致，便于下游按 `sub-`/`ses-` 直接对齐。
- 只有通过 QC 的配准结果才写入正式 derivatives 目录；未通过的记录在 `sourcedata/registration_status.tsv` 中并标记，不生成或不使用对应的 `_dseg.nii.gz`。
<!-- CONVENTIONS:registration-derivatives-contract:END -->

## 与下游 skill 的衔接

- `dwi-processing`：直接读取 `dwi/*_space-dwi_desc-<atlas>_dseg.nii.gz` 作为纤维追踪的 ROI 定义，构建结构连接矩阵。
- `pet-processing`：读取 `pet/*_space-pet_desc-<atlas>_dseg.nii.gz` 提取各脑区 SUVR，注意 PET 分辨率较低，小 ROI 的部分容积效应由 `pet-processing` 处理，本 skill 只负责准确传播 ROI 边界。
- `fmri-processing`：功能连接主要在 MNI 空间做（fMRIPrep 输出空间），直接用 MNI 空间的标准图谱（如 Schaefer），无需本 skill 传播；仅个体空间功能连接才需要把分区传到 BOLD 空间（用 fMRIPrep 变换）。跨模态对照（结构连接 vs 功能连接、tau 分布 vs 功能）通过双向变换搬运，见 `references/bidirectional.md`。

## 完成后

<!-- CONVENTIONS:methods-text-prompt:START -->
处理步骤成功完成后（尤其一个 skill 的主要产出已生成并通过 QC），主动**询问用户**是否要为刚完成的步骤生成或更新论文方法学描述文本——因为本套 skill 已在每步记录了 `meta.json`（参数）和 `*_status.tsv`（状态/样本），正是生成方法学的数据来源，趁数据新、上下文清晰时生成最准确。这是**询问**，不是自动生成：得到用户肯定答复后，再由 `neuroimaging-methods-text` skill 处理；用户不需要就跳过，不擅自生成、也不反复追问。方法学文本的生成逻辑不在本步 skill 内实现，只发出询问。
<!-- CONVENTIONS:methods-text-prompt:END -->

## 常见问题排查

- 配准结果整体偏移一个固定方向：检查输入图像的朝向（orientation）标签是否一致（RAS/LAS 等），方向标签错误会让配准在错误的坐标假设下"收敛"到一个看似合理但整体错位的结果。
- DWI/fMRI 边界配准效果差：优先怀疑输入是否已做畸变校正；边界配准不能替代场校正，两者要求不同——BBR 假设畸变已基本校正，只处理残余的刚性/仿射偏差。
- 传播后 ROI 出现"棋盘状"或锯齿边界：确认用了最近邻插值而非默认的线性/样条插值。
- 标准空间图谱传播到目标空间后明显模糊、边界不清：检查是否做了多次重采样而非组合变换一次重采样（核心原则第 5 条）。
