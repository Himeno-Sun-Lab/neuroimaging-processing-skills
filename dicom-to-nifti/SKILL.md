---
name: dicom-to-nifti
description: 把 DICOM 影像转换为 NIfTI 并整理成严格 BIDS 结构。触发词：DICOM 转换、dcm2niix、dcm2bids、转成 nii/nifti、BIDS 化、整理原始扫描数据、导入病人影像、去标识化/PHI。用 dcm2bids（底层 dcm2niix），支持单/多 session，含 PHI 去标识化，按 DICOM header（非文件名）判断模态。这是所有下游模态处理（结构像、DWI、PET、fMRI）的上游归一化步骤：用户即使没说"BIDS/转换"，只要提到把原始 DICOM/扫描数据变成可分析格式，就用本 skill。注意区分：本 skill 只负责转换本身；把整条处理链在一批病人上编排调度是 batch-queue-management 的事。
---

# DICOM 转 NIfTI（BIDS 归一化）

这个 skill 把命名混乱、来源各异的 DICOM 数据统一转换成严格符合 BIDS 规范的 NIfTI 数据集。它是整个神经影像流程的**上游边界**：一旦这一步完成，所有下游 skill（`t1-t2-structural-processing`、`dwi-processing`、`pet-processing`、`fmri-processing`、`cross-modal-registration`）都可以假设输入是干净、规范、可预测的，无需再关心原始命名有多乱。

## 核心原则（务必遵守）

1. **按 header 判断模态，不按文件名或路径**。真实临床数据的文件名和目录命名几乎从不规整（`病人3_2023检查`、`Ax_T1_BRAVO`、平铺目录等），仅凭文件名判断会误分类。始终读取 DICOM 标签 `Modality`、`SeriesDescription`、`ProtocolName`、`ImageType` 来判断序列类型。文件名只作为辅助线索。
2. **输出必须是严格 BIDS**。不管输入多乱，交给下游的一定是标准 BIDS 命名与目录结构。见下文"输出契约"。
3. **无法可靠判断时询问，绝不静默猜测**。如果从 header 和文件名都无法确定某序列属于哪个模态，向用户列出该序列的关键 header（`SeriesDescription`、`TR`、`TE`、`Modality`、帧数）并询问，而不是自行猜测继续。批量场景下，一次误判可能污染几十个病人的数据。
4. **先去标识化，再交付**。任何离开本流程的数据都不得包含 PHI。见下文"去标识化"。
5. <!-- CONVENTIONS:missing-parameter-principle:START -->
**关键参数缺失时，询问用户或明确返回"缺失"，不得使用固定值代替。** 除非该值是领域内公认的惯例（如"多数扫描仪默认交错采集顺序"这类有据可查的标准约定），否则一律不得为了让流程跑通而临时填一个数字、选一个方向、编一个默认路径。使用惯例值时需在输出中明确注明"按惯例假设"，让下游和用户都能看到这是假设而非实测值。宁可中断当前病例、记入待处理清单并询问，也不能悄悄用猜测值继续——这类静默填值最危险，因为下游分析结果会看起来正常却是错的，而且很难被事后发现。所有"从协议/原始数据补齐"的表述，均指"查得到就用查到的值；查不到就问用户或标记缺失"，不是"查不到就估一个"。
<!-- CONVENTIONS:missing-parameter-principle:END -->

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

## 前置检查

在开始前确认工具可用（缺失则提示用户安装）：

```bash
dcm2niix --version      # 底层转换器
dcm2bids --version      # BIDS 组织层
```

如需去标识化，另需 `pydicom`（Python）或 `deid`/`gdcm` 等工具，见"去标识化"一节。

## 标准流程

### 第 1 步：探查 DICOM 结构

不要假设目录布局。先用 dcm2bids 的辅助工具扫描并列出所有序列：

```bash
dcm2bids_helper -d <原始DICOM目录> -o <临时探查目录>
```

这会把每个序列转成临时 NIfTI + JSON，让你看到每个序列真实的 `SeriesDescription`、`ProtocolName` 等 header 字段。**基于这些 header（而非文件名）来规划每个序列映射到哪个 BIDS 模态。**

常见但非标准的命名线索（仅供识别参考，最终以 header 综合判断为准）：
- 结构像 T1：`MPRAGE`、`BRAVO`、`SPGR`、`3D_T1`、`T1w`、`FSPGR`
- 结构像 T2：`T2w`、`SPACE`、`CUBE_T2`、`FLAIR`（FLAIR 属于 T2 加权但 BIDS 中单独命名为 `FLAIR`）
- DWI：`DTI`、`DWI`、`b1000`、`ep2d_diff`、多个 b 值方向
- PET：`Modality` 标签为 `PT`；序列名常含示踪剂名（如 `FDG`、`PIB`、`AV1451`、`Tau`、`Amyloid`）
- fMRI：`BOLD`、`rest`、`task`、`ep2d_bold`、`Modality` 为 `MR` 且为长时程 4D 序列

### 第 2 步：去标识化（PHI）

在转换前或转换后立即去除受保护健康信息。关键 DICOM 标签包括患者姓名、ID、出生日期、检查日期、机构信息等，以及可能藏在 `(0008,xxxx)`、`(0010,xxxx)` 组和私有标签里的信息。

- 对于**结构像（T1/T2）**，像素数据本身可能通过面部重建暴露身份，需考虑 **defacing**（人脸去除），见 `references/anat.md`。
- 具体标签清单、私有标签处理、defacing 工具见 `references/deidentify.md`。

**在批量场景下，去标识化失败的病例必须记录进待人工处理清单，绝不静默跳过或带 PHI 继续。**

### 第 3 步：编写 dcm2bids 配置

dcm2bids 用一个 JSON 配置把序列（按 header 中的 `SeriesDescription`/`criteria`）映射到 BIDS 实体。配置模板见 `assets/dcm2bids_config_template.json`，按你数据中真实的序列描述修改 `criteria`。

配置的核心是：用 header 字段（不是文件名）作为匹配条件，输出到正确的 `datatype`（anat/dwi/func/pet）和 `suffix`（T1w/T2w/dwi/bold/pet）。

### 第 4 步：转换

**单 session**：

```bash
dcm2bids -d <原始DICOM目录> -p <参与者ID> \
  -c <配置文件.json> -o <BIDS输出根目录>
```

**多 session**（同一病人多次扫描，纵向/随访）：加上 `-s`：

```bash
dcm2bids -d <该次扫描的DICOM目录> -p <参与者ID> -s <sessionID> \
  -c <配置文件.json> -o <BIDS输出根目录>
```

参与者 ID 和 session ID 使用去标识化后的编码（如 `sub-001`、`ses-01`、`ses-baseline`、`ses-followup`），**不得**使用原始病人姓名或医院 ID。维护一份"原始ID ↔ 去标识ID"的映射表，单独安全存放，不进入 BIDS 数据集。

### 第 5 步：模态特定元数据核对

不同模态有各自容易丢失、但下游必需的元数据。转换后按需查阅并核对：
- DWI：bval/bvec 是否正确提取、方向是否符合协议 → `references/dwi.md`
- PET：衰变校正、帧时间、示踪剂信息 → `references/pet.md`
- fMRI：slice timing、多波段（multiband）、TR、任务事件 → `references/fmri.md`
- 结构像：一般无额外要素，但注意 defacing → `references/anat.md`

### 第 6 步：验证输出

- 确认目录结构符合 BIDS：每个 NIfTI 都有配套 JSON sidecar，DWI 有 bval/bvec。
- 运行 BIDS validator（若可用）：`bids-validator <BIDS输出根目录>`。
- 检查 JSON sidecar 是否包含下游必需字段（各模态见对应 reference）。
- 生成一份转换小结：每个病人转出了哪些序列、映射到哪个模态、有无缺失或存疑序列。

### 第 7 步：写入运行日志（兼断点状态）

维护一个结构化状态文件 `<BIDS根>/sourcedata/conversion_status.tsv`，每处理完一个 病人/session 就追加/更新一行。它同时承担两个作用：**运行过程检查** 和 **中断后断点恢复的状态来源**。建议列：

```
participant_id  session_id  status         modalities_out              timestamp            note
sub-001         ses-01      done           T1w,T2w,dwi,bold,pet        2026-07-01T09:12:03
sub-002         ses-01      needs_review    T1w,dwi                     2026-07-01T09:15:41  PET 序列示踪剂标签缺失，待确认
sub-003         ses-02      failed          -                          2026-07-01T09:18:10  bval/bvec 提取为空
```

`status` 取值约定：`in_progress`（开始但未完成）、`done`（转换+验证通过）、`needs_review`（存疑序列待人工确认）、`failed`（失败，note 记原因）。保持格式简单、可直接用文本或表格工具查看。

## 中断与恢复

批量转换可能跑很久（数十至上百病人），中途可能因超时、报错或会话结束而中断。恢复时**不要从头重跑**，按以下步骤续跑：

1. 读取 `sourcedata/conversion_status.tsv`。
2. 跳过 `status=done` 的 病人/session。
3. 对 `status=in_progress` 的条目：说明上次在此中断且未完成，其 BIDS 输出可能是半成品——先删除或核对该 病人/session 的不完整输出，再重新转换，避免残留文件污染。
4. `status=needs_review` 和 `failed` 的条目按其性质处理（人工确认 / 排错重试），不要静默跳过。
5. 续跑新的 病人/session 前，先把其状态标为 `in_progress`，完成后再更新为终态——这样任何时刻中断都能从状态文件准确判断进度。

跨病人的整体调度、并行、失败重试策略由 `batch-queue-management` skill 负责，本 skill 只保证状态文件足够支撑上层据此续跑。

## 输出契约（对下游 skill 的保证）

<!-- CONVENTIONS:bids-output-contract:START -->
本套 skill 集合中，凡是消费或产出 BIDS 数据的 skill，均遵循以下目录与命名约定（由 `dicom-to-nifti` skill 产出，其余 skill 消费）：

```
<BIDS根>/
├── dataset_description.json
├── sub-<label>/
│   └── [ses-<label>/]              ← 多 session 时存在
│       ├── anat/  sub-..._T1w.nii.gz (+ .json), sub-..._T2w.nii.gz
│       ├── dwi/   sub-..._dwi.nii.gz (+ .json/.bval/.bvec)
│       ├── func/  sub-..._task-<x>_bold.nii.gz (+ .json)
│       └── pet/   sub-..._trc-<化合物全称>_pet.nii.gz (+ .json)
└── sourcedata/
    └── conversion_status.tsv       ← 运行日志兼断点状态
```

- 所有文件名符合 BIDS 命名，不含 PHI。
- 每个影像有完整 JSON sidecar。
- PET 的 `trc-` 标签使用化合物全称（如 `trc-tau18FAV1451`、`trc-beta18FAV45`），label 内不含连字符。
- `sourcedata/conversion_status.tsv` 记录每个 病人/session 的转换状态（in_progress/done/needs_review/failed），供批量调度和断点恢复使用。
- 模态判断基于 DICOM header，存疑序列已经人工确认或列入清单，不依赖文件名/路径命名。
<!-- CONVENTIONS:bids-output-contract:END -->

## 批量处理衔接

大批量患者由 `batch-queue-management` skill 调度，本 skill 负责单个（或单次）转换逻辑。凡是自动模态分类失败或置信度低的序列，输出到"待人工确认"清单交由用户复核，而不是跳过或错分类却无提示——静默失败在大批量中最难发现。

## 完成后

<!-- CONVENTIONS:methods-text-prompt:START -->
处理步骤成功完成后（尤其一个 skill 的主要产出已生成并通过 QC），主动**询问用户**是否要为刚完成的步骤生成或更新论文方法学描述文本——因为本套 skill 已在每步记录了 `meta.json`（参数）和 `*_status.tsv`（状态/样本），正是生成方法学的数据来源，趁数据新、上下文清晰时生成最准确。这是**询问**，不是自动生成：得到用户肯定答复后，再由 `neuroimaging-methods-text` skill 处理；用户不需要就跳过，不擅自生成、也不反复追问。方法学文本的生成逻辑不在本步 skill 内实现，只发出询问。
<!-- CONVENTIONS:methods-text-prompt:END -->

## 常见问题排查

- 转出的 NIfTI 只有一帧 / 4D 序列被拆成多个 3D：多为 enhanced DICOM（单文件多帧）或序列被打断，检查 dcm2niix 的合并选项与 `SeriesInstanceUID`。
- DWI 没有 bval/bvec：厂商私有标签未被识别，见 `references/dwi.md`。
- PET 强度异常：多为衰变/帧校正未正确应用，见 `references/pet.md`。
- 同一模态多个序列冲突命名：用 BIDS 的 `run-`、`acq-`、`echo-` 实体区分，在 dcm2bids 配置中指定。
