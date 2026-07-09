# _shared — 开发维护工具（不随 skill 分发）

这个目录是整套 skill 的**开发期维护工具**，**不属于任何 skill 的分发包**，也不要放进 Claude 的 skills 目录。它的作用是让 8 个 skill 在维护时保持一致，同时每个 skill 分发时仍然自包含。

## 文件

- **conventions.md** — 共享约定的单一来源。日常只改这里。
  - `missing-parameter-principle`：参数缺失时询问或标记，不用固定值代替
  - `bids-output-contract`：BIDS 输出目录/命名契约（dicom-to-nifti 产出、下游消费）
  - `registration-derivatives-contract`：配准双向变换契约（含 fMRIPrep 复用）
  - `interpolation-methods`：插值方法按数据类型选（离散最近邻、连续线性等）
  - `methods-text-prompt`：处理步骤完成后询问用户是否生成方法学文本
  - `registration-similarity-qc-alert`：配准相似度指标异常低时生成三视图提示，提醒核查原始数据而非只调参重跑
  - `long-task-monitoring`：长任务需间隔检查进度，防止卡死无人察觉
  - `toolchain-check`：项目首次用到某工具链时向用户确认并固化到 `.neuroimaging-tools.yaml`
  - `prefer-local-tool-docs`：工具用法不确定时查本地帮助文档，不靠训练知识/网络搜索猜

- **sync_conventions.py** — 把 conventions.md 各段落同步内联进各 skill SKILL.md 的
  `<!-- CONVENTIONS:<id>:START -->` 与 `<!-- CONVENTIONS:<id>:END -->` 之间。
  ```
  python3 sync_conventions.py --conventions conventions.md --root <skills父目录>
  ```
  幂等：内容一致时报“无变化”。

- **check_references.py** — 检测两类问题：悬空引用（引用的文件在本 skill 内不存在）、
  跨 skill 引用（指向别的 skill 文件夹内部文件，运行时读不到）。
  ```
  python3 check_references.py --root <skills父目录>
  ```
  只检查 skill 内部文档引用（.md 互引、references//scripts//assets/ 路径），
  自动忽略数据产物文件名和外部工具命令。

## 典型维护流程

1. 要改一条通用约定 → 编辑 conventions.md → 跑 sync_conventions.py → 所有引用该约定的 skill 同步更新。
2. 新增一个 skill、或某 skill 要引用某条约定 → 在其 SKILL.md 放对应的 START/END marker（内容可先留空）→ 跑 sync_conventions.py 灌入正文。
3. 改动任何 skill 后 → 跑 check_references.py 确认无悬空/跨 skill 引用。
4. 确认无误后重新打包各 skill 分发。

## 为什么这样设计

“整套分发”下仍坚持每个 skill 自包含（约定内联而非跨文件引用），是因为运行时每个 skill 只能稳定读到自己文件夹内的文件——即使打包在一起，运行时也读不到隔壁 skill 或上层目录的文件。marker + 同步脚本让“单一来源维护”和“分发自包含”两个目标同时成立。
