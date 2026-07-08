# 方法学写法：DICOM 转换与 BIDS

## 要素（从 dicom-to-nifti 的 conversion_status.tsv 及相关记录取）
- 转换工具与版本（dcm2niix/dcm2bids）。
- 数据组织为 BIDS 标准。
- 去标识化处理（如做了 defacing 需写明）。
- 样本量、纳入的模态、多少序列因存疑被排除或人工确认。

## 成段示例（英文，占位处按实际填）
"DICOM images were converted to NIfTI format using dcm2niix (v<版本>) and organized according to the Brain Imaging Data Structure (BIDS). Protected health information was removed, and structural images were defaced where applicable. Of <N> acquired sessions, <n> were included after quality review."

## 易漏项
- 去标识/defacing 与否是伦理与可复现相关信息，别漏。
- 因序列存疑而排除的情况应在样本描述里体现（数据来自 status 文件）。
- 未记录的项标"待补"，不编造。
