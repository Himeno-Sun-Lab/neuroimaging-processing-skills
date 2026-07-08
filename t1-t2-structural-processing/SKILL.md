---
name: t1-t2-structural-processing
description: 用 FreeSurfer recon-all 对结构像做皮层重建与解剖分区。触发词：T1/T2 分割、皮层重建、recon-all、FreeSurfer、脑区分区/parcellation、aparc/aseg、Desikan-Killiany/Destrieux、提取解剖 ROI、结构像预处理、T2/FLAIR pial 精修、病变勾画/lesion mask；用户只说"把结构像分好区"也应触发。以 T1 为主、T2/FLAIR 作常规辅助改善软脑膜表面，产出被试原生 T1 空间的分区图供 cross-modal-registration 传播。特别针对临床/病人数据处理病变（肿瘤、卒中灶、白质病变）和皮层发育畸形（如多小脑回）对分割的干扰，支持基于 T2/FLAIR 的病变 mask 勾画。本 skill 是所有 ROI 分析的上游源头，分割质量决定全部下游结果。（暂不做 T2/FLAIR 的独立 WMH 定量。）
---

# T1-T2 结构像处理（分割与分区）

用 FreeSurfer recon-all 把结构像重建成皮层表面并做解剖分区，产出被试原生 T1 空间的分区图。以 T1 为主序列，T2/FLAIR 作为常规辅助输入改善软脑膜（pial）表面重建。**这是整套流程里所有解剖 ROI 的唯一源头**——本 skill 的分区一旦出错，`cross-modal-registration` 传播出去的 ROI、以及 DWI/PET/fMRI 基于这些 ROI 的全部定量都会跟着错，且下游很难发现。因此本 skill 对 QC 和异常解剖处理的要求特别高。

上游依赖 `dicom-to-nifti`（提供 BIDS anat 下的 T1w、T2w/FLAIR）；下游被 `cross-modal-registration` 消费。

**范围说明**：本 skill 做 T1 主导、T2/FLAIR 辅助的分割与分区。T2/FLAIR 的独立白质高信号（WMH）定量目前不在范围内——若将来需要，作为一条与 T1 分区并列的独立产出线另行扩展，不影响当前流程。

## 核心原则（务必遵守）

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**关键参数缺失时，询问用户或明确返回"缺失"，不得使用固定值代替。** 除非该值是领域内公认的惯例（如"多数扫描仪默认交错采集顺序"这类有据可查的标准约定），否则一律不得为了让流程跑通而临时填一个数字、选一个方向、编一个默认路径。使用惯例值时需在输出中明确注明"按惯例假设"，让下游和用户都能看到这是假设而非实测值。宁可中断当前病例、记入待处理清单并询问，也不能悄悄用猜测值继续——这类静默填值最危险，因为下游分析结果会看起来正常却是错的，而且很难被事后发现。所有"从协议/原始数据补齐"的表述，均指"查得到就用查到的值；查不到就问用户或标记缺失"，不是"查不到就估一个"。
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **分割是所有下游的源头，QC 不通过不得放行。** 不能因为 recon-all 跑完没报错就认为分割正确——FreeSurfer 在正常脑上通常可靠，但在临床/病人数据上经常出现看不出报错、结果却是错的分割。每个被试都必须过视觉 QC（见 `references/qc.md`），未通过的不写入正式 derivatives、不交给下游。
3. **异常解剖区域必须显式标记，不得当作正常分区交付。** 病变（肿瘤/卒中/白质病变）和皮层发育畸形会让 FreeSurfer 在该区域的分割不可靠。若某脑区分割不可信又无法通过人工编辑修复，标记该区域为不可靠并告知用户，让下游分析能排除或谨慎处理该 ROI——绝不把不可靠的分区当作正常结果静默交付（这是核心原则第 1 条在解剖异常场景下的延伸：不确定就标记/询问，不假装正常）。见 `references/lesion-handling.md`。
4. **重采样按数据类型选插值方法。**
<!-- CONVENTIONS:interpolation-methods:START -->
**插值方法由被重采样数据的类型决定，与目标空间（DWI/PET/fMRI/标准空间）无关。** 目标空间只影响用哪种配准，不影响插值方法。重采样任何数据前先判断它属于哪类：
- **离散标签图/分区、二值 mask/ROI**（如 `aparc+aseg`、传播的 dseg、病变 mask、纤维束 ROI）：用**最近邻**（ANTs `NearestNeighbor` / FSL `nearestneighbour`）。线性/样条会在边界产生不存在的中间标签值，破坏离散性。
- **连续强度图**（T1、mean b0、mean BOLD 等）：用**线性或样条**（`Linear`/`BSpline` / `trilinear`/`spline`），不得用最近邻（会产生阶梯伪影）。
- **组织概率图**（灰/白质/CSF 概率）：用线性/样条，且**重采样后必须重新归一化**使各类别概率和为 1。
- **PET 定量图**（SUVR 等）：用**线性**，避免 BSpline 的过冲影响定量。
两个工具的默认插值都不是最近邻，**必须显式指定**，不要依赖默认值。二值 mask 若为下游需要而故意用"线性+阈值"平滑边界，属需用户确认的分析选择，不是默认行为，须在日志注明。
<!-- CONVENTIONS:interpolation-methods:END -->
   本 skill 的具体应用：把分区从 FreeSurfer conformed 空间（256³、1mm）转回 BIDS 原始 T1w 空间时，分区是离散标签，必须用最近邻。见 `references/freesurfer-outputs.md`。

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
recon-all --version
export SUBJECTS_DIR=<存放 FreeSurfer 结果的目录>
```

确认输入是 `dicom-to-nifti` 产出的 BIDS anat T1w（`sub-..._T1w.nii.gz`）。若同一被试有多个 T1（多 run），需与用户确认用哪一个或是否做多次采集平均，不要默认取第一个。

**T2/FLAIR 常规辅助输入**：本 skill 以 T1 为主序列，并把 T2/FLAIR 作为常规辅助纳入——只要 `dicom-to-nifti` 产出了配套的 `sub-..._T2w.nii.gz` 或 `sub-..._FLAIR.nii.gz`，就用它做 pial 表面精修（见第 1 步）。这不再限定于病变数据：T2/FLAIR pial 精修对普通数据的软脑膜边界也有改善，是常规推荐步骤。FLAIR 与 T2 按本被试实际采集的序列来用，两个都有时选质量更好、与 T1 配准更准的那个。仅在没有可用 T2/FLAIR、或其质量差到会拖累精修时，回退到纯 T1 流程，并在日志注明。对病变数据，T2/FLAIR 还额外用于病变 mask 勾画定位（见 `references/lesion-handling.md`）。

## 标准流程

### 第 1 步：运行 recon-all

```bash
recon-all -s <FreeSurfer subject id，用去标识编码如 sub-001[_ses-01]> \
  -i <sub-..._T1w.nii.gz> -all
```

- subject id 用与 BIDS 一致的去标识编码；多 session 数据把 session 并入 id（如 `sub-001_ses-01`），保持与 `dicom-to-nifti` 的病人/session 编码对齐，便于下游按 `sub-`/`ses-` 对应。
- recon-all `-all` 单个被试通常耗时数小时。批量场景务必配合断点恢复（见"运行日志与恢复"）。
- **多线程加速**：recon-all 支持 `-parallel`（两半球并行）和 `-openmp <N>`（每阶段用 N 线程），可显著缩短单被试耗时。实际支持的选项和线程上限以本地 `recon-all --help` 为准（按"工具可用性与本地文档"原则，不凭记忆假设参数）。批量时注意单被试线程数 × 并行被试数不要超过机器核数/内存，权衡见 `batch-queue-management`。

**T2/FLAIR pial 精修（常规步骤，有则用）**：若被试有配套 T2/FLAIR，加上对应选项让 recon-all 用它精修软脑膜表面：

```bash
# 用 FLAIR 精修
recon-all -s <id> -i <T1w.nii.gz> -FLAIR <sub-..._FLAIR.nii.gz> -FLAIRpial -all
# 或用 T2 精修
recon-all -s <id> -i <T1w.nii.gz> -T2 <sub-..._T2w.nii.gz> -T2pial -all
```

只选其一（FLAIR 或 T2），对应本被试实际采集且质量更好的那个。精修后必须 QC 对比精修前后的 pial 表面（见 `references/qc.md`）：绝大多数情况精修改善边界，但若 T2/FLAIR 本身质量差或配准不准，可能把 pial 拉偏，此时回退纯 T1 结果并在日志注明。是否回退这类判断按核心原则第 1 条，不确定时以 QC 结果为准、必要时询问用户，不默认强行采用精修结果。

### 第 2 步：QC 与异常解剖检查

recon-all 完成后**必须**做视觉 QC，重点看皮层表面是否贴合、aseg 是否有明显错分。临床数据额外检查病变/畸形区域。QC 要点见 `references/qc.md`，异常解剖的识别与处理见 `references/lesion-handling.md`。

QC 发现问题时的处理分两类：
- 可通过人工编辑修复（control points、wm.mgz/brainmask 编辑）→ 编辑后重跑相应阶段，再次 QC。
- 无法可靠修复 → 按核心原则第 3 条标记该区域/该被试不可靠，记入日志，告知用户。

### 第 3 步：导出分区到原生 T1 空间

把 FreeSurfer 的分区（`aparc+aseg`、`aparc.a2009s+aseg` 等）从 conformed 空间转回 BIDS 原始 T1w 空间，用最近邻插值（核心原则第 4 条）。具体命令与空间对齐细节见 `references/freesurfer-outputs.md`。

### 第 4 步：写入运行日志

维护 `<BIDS根>/derivatives/t1-structural-processing/sourcedata/recon_status.tsv`，格式与前序 skill 的状态文件一致（`status`：`in_progress`/`done`/`needs_review`/`failed`），并增加一列记录异常解剖标记（如某被试哪个脑区被标为不可靠）。用于批量断点恢复，恢复方式同前序 skill：跳过 done、清理并重跑 in_progress、不静默跳过 failed/needs_review。

## 运行日志与恢复

recon-all 单被试数小时，批量时中断风险高。恢复时：读 `recon_status.tsv`，跳过 `done`；对 `in_progress`（上次中断在半途）的被试，FreeSurfer 支持从中断阶段续跑（`recon-all -s <id> -make all` 或按需指定阶段），但续跑前确认该 subject 目录未损坏，损坏则清理后重跑；`needs_review`/`failed` 按其性质人工处理，不静默跳过。跨被试的整体调度归 `batch-queue-management`。

## 输出（BIDS Derivatives）

本 skill 输出放在 `derivatives/t1-structural-processing/`，供 `cross-modal-registration` 消费：

```
<BIDS根>/derivatives/t1-structural-processing/
├── dataset_description.json
├── sourcedata/
│   └── recon_status.tsv
└── sub-<label>/
    └── [ses-<label>/]
        └── anat/
            sub-..._desc-aparcaseg_dseg.nii.gz      ← Desikan-Killiany + 皮层下，原生 T1w 空间
            sub-..._desc-aparcaseg_dseg.tsv          ← 标签-脑区名对照表
            sub-..._desc-destrieux_dseg.nii.gz       ← Destrieux（a2009s），如需
            sub-..._desc-aseg_dseg.nii.gz            ← 仅皮层下结构，如需
            sub-..._desc-lesion_mask.nii.gz          ← 病变 mask（原生 T1w 空间），仅病变数据启用 T2/FLAIR 辅助时产出
```

- 分区图在被试**原生 T1w 空间**（与 `dicom-to-nifti` 输出的 `anat/sub-..._T1w.nii.gz` 同空间），这样 `cross-modal-registration` 用原始 T1 作参考时坐标一致。
- `desc-` 标签（`aparcaseg`/`destrieux`/`aseg`）与 `cross-modal-registration` 传播后输出用的 `desc-` 标签一致，下游可直接对应。
- 每个分区图配套 `_dseg.tsv` 标签对照表（BIDS 规范），标注每个整数标签对应的脑区名。
- 被标记为不可靠的脑区（异常解剖）在 `recon_status.tsv` 中记录，并建议在对应 `_dseg.tsv` 的备注列注明，让下游能识别哪些 ROI 需谨慎。
- 只有通过 QC 的结果写入本目录；未通过的留在 `sourcedata/recon_status.tsv` 标记，不产出对应 `_dseg.nii.gz`。

保留完整的 FreeSurfer subject 目录（`SUBJECTS_DIR/<id>/`）作为 sourcedata 或单独归档，供 `cross-modal-registration` 的 `bbregister` 直接使用（它需要 FreeSurfer 原生的 conformed 空间数据），也便于日后重新导出其它分区或做表面分析。

## 与下游 skill 的衔接

- `cross-modal-registration` 有两种消费方式：读本 skill 的 `desc-*_dseg.nii.gz`（原生 T1w 空间）作为待传播的分区；或直接用保留的 FreeSurfer subject 目录做 `bbregister`（用 conformed 空间）。两种方式都依赖本 skill 的分割正确，因此本 skill 的 QC 是整条链的第一道也是最关键的质量关口。

## 完成后

<!-- CONVENTIONS:methods-text-prompt:START -->
处理步骤成功完成后（尤其一个 skill 的主要产出已生成并通过 QC），主动**询问用户**是否要为刚完成的步骤生成或更新论文方法学描述文本——因为本套 skill 已在每步记录了 `meta.json`（参数）和 `*_status.tsv`（状态/样本），正是生成方法学的数据来源，趁数据新、上下文清晰时生成最准确。这是**询问**，不是自动生成：得到用户肯定答复后，再由 `neuroimaging-methods-text` skill 处理；用户不需要就跳过，不擅自生成、也不反复追问。方法学文本的生成逻辑不在本步 skill 内实现，只发出询问。
<!-- CONVENTIONS:methods-text-prompt:END -->

## 常见问题排查

- 皮层表面在某区域"跑飞"或明显偏离灰白质边界：多为该区域有病变或畸形，见 `references/lesion-handling.md`；或原始 T1 该处有运动伪影/信号不均。
- aseg 把病变误分类为某个正常结构：FreeSurfer 的图谱先验不认识病变，会强行套最接近的正常标签，需人工识别并标记，见 `references/lesion-handling.md`。
- 分区转回 T1w 空间后出现锯齿/非法标签值：确认用了最近邻插值而非默认插值（核心原则第 4 条）。
- 多 session 同一被试：每个 session 的 T1 独立跑 recon-all，不要跨 session 复用结果，纵向分析如需可另用 FreeSurfer 纵向流程（longitudinal stream），但那是分析选择，需与用户确认后再用。
