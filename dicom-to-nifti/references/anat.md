# 结构像（anat）：T1/T2 转换要点与 defacing

## BIDS 命名
- T1 加权：`sub-<label>[_ses-<label>]_T1w.nii.gz`
- T2 加权：`sub-<label>[_ses-<label>]_T2w.nii.gz`
- FLAIR：`sub-<label>[_ses-<label>]_FLAIR.nii.gz`（BIDS 中单独命名，不归入 T2w）
- 同一模态多次采集用 `run-<index>` 区分；不同采集参数用 `acq-<label>`。

## 元数据核对
结构像通常无特殊必需字段，但确认 JSON sidecar 至少包含扫描仪信息、序列参数（TR/TE/TI）、体素尺寸。这些字段下游配准和分割一般不强制依赖，但对论文方法学描述有用（后续 `neuroimaging-methods-text` 会引用）。

## Defacing（可选，人脸去除）

结构像的像素数据可通过面部重建暴露被试身份——删除 DICOM 标签防不住这一点。是否 defacing 取决于你的场景：

**建议启用 defacing 的情况：**
- 数据将对外共享、上传公共数据库或用于多中心研究
- 伦理/IRB 要求去除可识别的面部特征
- 高分辨率 T1（如 MPRAGE），面部重建风险最高

**可以不做 defacing 的情况：**
- 数据仅在本地封闭环境使用、不外传
- 原始数据已在采集端做过物理去面
- 后续分析强依赖眶额、鼻窦附近结构（defacing 可能误切到脑组织边缘，需谨慎）

**常用工具：**
- `pydeface`（基于配准模板遮盖面部，常用）
- `mri_deface`（FreeSurfer 自带）
- `mideface`（FreeSurfer 较新，对脑组织更保守）

**重要：** defacing 必须在结构像上完成，但要注意——如果后续 `cross-modal-registration` 用 T1 作为配准参考，应确认 defacing 没有影响脑区边界。通常在去面后目视检查一张中矢状位切片确认脑组织完整。defaced 与原始版本的对应关系需记录，原始（含面）数据单独安全存放。
