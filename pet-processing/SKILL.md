---
name: pet-processing
description: 处理 PET 影像做病理蛋白（tau、amyloid）区域定量。触发词：PET 处理、SUVR、tau/amyloid 定量、示踪剂摄取、参考区归一化、部分容积校正/PVC、病理蛋白分布、FDG/PIB/AV45/AV1451。以静态 SUVR 为主线（帧对齐/平均、参考区归一化、按脑区提取摄取），动态采集作可选分支（取平衡窗口退化为静态，或按需参考组织模型）；PVC 为可选开关；参考区按示踪剂（tau/amyloid）和用户协议选。消费 cross-modal-registration 传播到 PET 空间的分区提取 SUVR。与 cross-modal-registration 是往返关系：本 skill 先产出 PET 参考图供配准，配准传回分区后本 skill 再提取区域 SUVR。
---

# PET 处理（SUVR 与病理蛋白区域定量）

处理 PET 做 tau/amyloid 等病理蛋白的区域定量。主线是静态 SUVR；动态采集作可选分支。

## 与 cross-modal-registration 的时序（关键，先读）

与 DWI 类似，本 skill 与 `cross-modal-registration` 是**往返**关系，按此顺序：

1. **本 skill 阶段一 · 预处理**：帧对齐（多帧时）、生成用于配准的静态 PET 参考图（平衡窗口平均图）。
2. **cross-modal-registration**：用该 PET 参考图做 T1→PET 刚性配准（互信息代价函数），把分区传播到 PET 空间，产出 `space-pet_desc-<atlas>_dseg.nii.gz`。
3. **本 skill 阶段二 · 定量**：用传回的分区提取各脑区摄取，做参考区归一化得 SUVR，可选 PVC。

数据经 BIDS derivatives 文件传递。用户要求"PET 到 SUVR 一步到位"时，说明中间须穿插配准，按三段推进。

## 核心原则（务必遵守）

1. <!-- CONVENTIONS:missing-parameter-principle:START -->
**关键参数缺失时，询问用户或明确返回"缺失"，不得使用固定值代替。** 除非该值是领域内公认的惯例（如"多数扫描仪默认交错采集顺序"这类有据可查的标准约定），否则一律不得为了让流程跑通而临时填一个数字、选一个方向、编一个默认路径。使用惯例值时需在输出中明确注明"按惯例假设"，让下游和用户都能看到这是假设而非实测值。宁可中断当前病例、记入待处理清单并询问，也不能悄悄用猜测值继续——这类静默填值最危险，因为下游分析结果会看起来正常却是错的，而且很难被事后发现。所有"从协议/原始数据补齐"的表述，均指"查得到就用查到的值；查不到就问用户或标记缺失"，不是"查不到就估一个"。
<!-- CONVENTIONS:missing-parameter-principle:END -->
2. **参考区按示踪剂和研究协议选择，不写死。** tau（如 AV1451）与 amyloid（如 PIB/AV45）的标准参考区不同（amyloid 常用小脑灰质，tau 常用小脑灰质或脑桥/白质），且同一示踪剂不同研究可能用不同参考区。必须按数据的 `trc-` 标签和用户指定选择，用户未指定时给出该示踪剂的常用选项并请其确认，不默认套一个。选错参考区会让全部 SUVR 系统性偏移。见 `references/suvr.md`。
3. **静态/动态按帧信息判断，不猜。** 用 `dicom-to-nifti` 阶段记录的帧信息（`FrameTimesStart`/`FrameDuration`）判断是静态还是动态采集。动态数据默认取示踪剂平衡窗口帧平均退化为静态 SUVR（最常见）；仅在用户明确需要动态建模（DVR/BP）时才做参考组织模型。帧信息缺失时按核心原则第 1 条询问，不假设采集类型。见 `references/dynamic.md`。
4. **PVC 是可选分析步骤，默认不开、需评估后由用户决定。** 部分容积效应在 PET 低分辨率下影响小 ROI 和薄皮层的 SUVR，但 PVC 本身引入假设与误差，做不好更糟，且不同研究惯例不同。不得默认替用户开启或关闭：向用户说明其数据是否可能明显受部分容积影响（小 ROI、tau 皮层薄带等）、建议评估，由用户决定是否做及用哪种方法，开启时记录方法。见 `references/pvc.md`。
5. **本 skill 不做 ROI 边界调整来"改善"定量。** 传播来的分区若因 PET 低分辨率跨越组织边界，正确应对是 PVC（可选）或如实报告局限，**不得**擅自腐蚀/平滑 ROI 或挑体素——那会掩盖问题并引入选择偏倚。ROI 边界由 `cross-modal-registration` 准确传播，本 skill 按原样使用。
6. **QC 不通过不放行。** 配准对齐（由配准 skill QC）、参考区勾画是否落在正确组织、SUVR 数值是否在生理合理范围，都要 QC，未通过不交付。数值/阈值检查之外，还须生成 SUVR 叠加 T1 的多切片可视化图供目视核查（见下）——数值在"合理范围"不代表空间分布正确，配准偏移、参考区勾画错误等问题往往要看图才能发现。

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
# 依赖示踪剂定量工具链，如 PETPVC（PVC 用）、FSL/ANTs（帧对齐、图像操作）
fslmaths           # 图像运算
# PVC 如启用：PETPVC 工具包
```

确认上游输入：`dicom-to-nifti` 产出的 BIDS PET（`sub-..._trc-<化合物全称>_pet.nii.gz` + `.json`，含示踪剂信息、帧时间、是否衰变校正）。**先核对 `.json` 的 `ImageDecayCorrected`**——SUVR 假设数据已衰变校正，未校正会系统性偏差；缺失或未校正时按核心原则第 1 条处理，不假设已校正。

## 标准流程

### 阶段一：预处理（生成配准参考图）
- 多帧数据：先帧间对齐（去除帧间头动），再取示踪剂平衡窗口帧平均，得静态 PET 参考图。
- 单帧静态数据：直接作参考图（仍核对衰变校正）。
- 动态判断与窗口选择见 `references/dynamic.md`。
产出的静态 PET 参考图供 `cross-modal-registration` 做 T1→PET 配准。

### （穿插）cross-modal-registration
由配准 skill 用 PET 参考图完成 T1→PET 配准与分区传播，产出 `space-pet_desc-<atlas>_dseg.nii.gz`。本 skill 待其完成后继续。

### 阶段二：SUVR 定量
1. **参考区**：按 `trc-` 和用户指定选参考区，从传播的分区中取对应 ROI，计算参考区平均摄取。见 `references/suvr.md`。
2. **区域 SUVR**：各目标脑区平均摄取 ÷ 参考区平均摄取 = SUVR。用传播来的分区按原样提取（核心原则第 5 条）。得到体素级 SUVR 图后，用 `scripts/extract_roi_suvr.py` 按分区逐 ROI 聚合，输出**各 ROI 平均 SUVR 的 CSV**（含体素数/均值/标准差/中位数）——这是本 skill 面向下游统计的核心定量产物。

   ```bash
   python scripts/extract_roi_suvr.py <suvr.nii.gz> <dseg.nii.gz> <suvr_by_region.csv> \
       --labels <labels.tsv> [--min-voxels 10] \
       [--composite <composite.json> --composite-out <suvr_composite.csv>]
   ```

   `<dseg.nii.gz>` 是 `cross-modal-registration` 传回、已在 SUVR 同空间的分区（`space-pet_desc-<atlas>_dseg.nii.gz`）；脚本**不做重采样**（重采样标签属配准职责），形状不一致直接报错、affine 不符告警。`--labels` 把整数标签映射到区域名（自动识别 BIDS `dseg.tsv` / FreeSurferColorLUT / JSON 三种格式；标签值口径为分区图像里的整数体素值，注意部分 atlas 图像值 = XML index+1），不传则用数字标签名。可选 `--composite`（JSON：`{"复合区名": ["成员区名", ...]}`）按 region_name 匹配、**按体素加权**合并成员 ROI（等价并集求均值，非各 ROI 均值再平均，避免 ROI 大小造成偏倚），缺失成员告警跳过。合理性自检：参考区（如小脑）各子区的 SUVR 应聚集在 ~1.0。
3. **可选 PVC**：若用户决定做，按选定方法在提取前施加。见 `references/pvc.md`。
4. **可选动态建模**：仅在明确需要时。见 `references/dynamic.md`。
5. **QC 可视化**：用 `scripts/plot_suvr_overlay.py` 生成 SUVR 图叠加 T1 的矢状/冠状/轴位多切片 PNG，**下方附一条通栏体素值分布直方图**（标注全脑均值与阳性阈值位置），供目视核查空间分布是否合理、配准是否对齐、参考区/目标区是否落在正确组织。

   ```bash
   python scripts/plot_suvr_overlay.py <t1.nii.gz> <suvr.nii.gz> <output.png> \
       --brain-mask <brain_mask.nii.gz> \
       --suvr-label "SUVR (<参考区名称>)" [--threshold 1.11] [--cmap PET|RdYlBu_r]
   ```

   `--cmap` 选 SUVR 色标，两种可选（overlay/色标/直方图三处共用同一个，保证可对读）：`PET`（默认，核医学彩虹标度 黑→蓝→绿→黄→红→白，突出高摄取）、`RdYlBu_r`（蓝→黄→红发散标度，以 ~1.0 为中心两侧分色，低于参考区偏蓝、高于偏红）。

   **默认方式（推荐）：底图传原始整颗 T1（未脑提取，保留颅骨/头皮做解剖参照），并用 `--brain-mask` 传入独立脑掩膜**——底图显示全头、便于核查配准与解剖定位，而 SUVR 叠加、色标窗宽、切片范围、直方图统计**全部限定在脑掩膜内**，脑外的配准/插值噪声不会被着色叠加、也不会拉偏色标范围。若手头只有已脑提取的 T1（脑外体素为 0）、又没有单独掩膜，则可省略 `--brain-mask`，脚本回退为拿"T1 非零区"当脑掩膜（底图即为脑提取后的样子）。两种方式的叠加/统计口径一致，区别只在底图是否带颅外结构。脚本内部先用 `nib.as_closest_canonical` 把图像重排到标准方向再切三视图，避免因不同文件存储方向不同导致矢状/轴位切反；色标范围与切片位置均从脑掩膜内的实际数据算，不按整幅图像的固定比例猜测。

   **底部直方图**：柱子按 SUVR 值用与上方叠加图/色标**同一 colormap、同一归一化**上色（三者一致可对读）；**黄色实线**标全脑均值（`mean`，永远从脑掩膜内实际体素算出并标注）、**白色虚线**标阳性阈值（`--threshold`），并在标题给出超阈体素占比与阳/阴性判定。`--threshold` **不设默认值**：阈值随示踪剂/参考区/队列而变，不传则只画均值线、不臆造阈值（核心原则第 1 条）。产出图存入 `sub-..._trc-<示踪剂>_desc-<atlas>_suvroverlay.png`，随 SUVR 结果一并交付、并计入 QC 记录。

### 运行日志与恢复
维护 `<BIDS根>/derivatives/pet-processing/sourcedata/pet_status.tsv`（`status`：`in_progress`/`done`/`needs_review`/`failed`，区分阶段），并记录关键参数：示踪剂、参考区、是否 PVC 及方法、静态/动态及窗口。断点恢复方式同前序 skill。跨被试调度归 `batch-queue-management`。

## 输出（BIDS Derivatives）

放在 `derivatives/pet-processing/`：

```
<BIDS根>/derivatives/pet-processing/
├── dataset_description.json
├── sourcedata/pet_status.tsv
└── sub-<label>/[ses-<label>/]pet/
    sub-..._trc-<示踪剂>_space-pet_desc-ref_pet.nii.gz      ← 用于配准的静态参考图
    sub-..._trc-<示踪剂>_desc-suvr_pet.nii.gz               ← SUVR 图（体素级）
    sub-..._trc-<示踪剂>_desc-<atlas>_suvr.tsv              ← 各脑区 SUVR 表（extract_roi_suvr.py 产出，逐 ROI 均值/标准差/中位数/体素数）
    sub-..._trc-<示踪剂>_desc-<atlas>_suvrcomposite.tsv     ← 复合 ROI SUVR 表（可选，体素加权合并）
    sub-..._trc-<示踪剂>_desc-<atlas>_meta.json             ← 参考区、PVC、窗口等参数
    sub-..._trc-<示踪剂>_desc-<atlas>_suvroverlay.png       ← SUVR 叠加 T1 QC 图（三视图 + 分布直方图）
```

- `trc-<示踪剂>` 与 `dicom-to-nifti` 的化合物全称命名一致（如 `trc-tau18FAV1451`、`trc-beta18FAV45`）。
- 多示踪剂同一被试：每种示踪剂独立处理、独立输出，`trc-` 区分，不混淆。
- 每个 SUVR 结果配套 `meta.json` 记录参考区、是否 PVC、静态/动态窗口等，供 `neuroimaging-methods-text`。
- 被 `t1-t2-structural-processing` 标记为不可靠（病变）的脑区，其 SUVR 一并标注，供下游谨慎解读。
- 只有通过 QC 的结果写入。

## 与下游 skill 的衔接
- `neuroimaging-methods-text` 读 `meta.json`/`pet_status.tsv` 生成方法学描述（示踪剂、参考区、PVC 与否、窗口等），参数记录须完整准确。
- 区域 SUVR 表供用户做后续统计，本 skill 不做组间统计。

## 完成后

<!-- CONVENTIONS:methods-text-prompt:START -->
处理步骤成功完成后（尤其一个 skill 的主要产出已生成并通过 QC），主动**询问用户**是否要为刚完成的步骤生成或更新论文方法学描述文本——因为本套 skill 已在每步记录了 `meta.json`（参数）和 `*_status.tsv`（状态/样本），正是生成方法学的数据来源，趁数据新、上下文清晰时生成最准确。这是**询问**，不是自动生成：得到用户肯定答复后，再由 `neuroimaging-methods-text` skill 处理；用户不需要就跳过，不擅自生成、也不反复追问。方法学文本的生成逻辑不在本步 skill 内实现，只发出询问。
<!-- CONVENTIONS:methods-text-prompt:END -->

## 常见问题排查
- SUVR 整体偏移：优先查参考区是否选对、参考区 ROI 是否准确落在目标组织（如小脑灰质未含入白质/静脉窦）。
- 小 ROI 或皮层 SUVR 偏低：部分容积效应，评估是否需要 PVC（核心原则第 4 条）。
- 强度非定量/异常：查衰变校正、帧平均窗口是否正确。
- 分区在 PET 空间大片错位：配准问题，回配准步骤核对。
