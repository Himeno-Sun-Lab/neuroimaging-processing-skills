# 响应函数、CSD 与纤维追踪

## 响应函数估计与 CSD（按 shell 结构选择）

**先探查数据的 b 值结构**（`mrinfo -shell_bvalues <dwi>`），据此选择，不要默认（SKILL.md 核心原则第 3 条）。

### 多壳数据（推荐，MSMT-CSD）
多个非零 b 值时，用多组织多壳约束球面反卷积，能分离白质/灰质/CSF 信号，减少灰质和 CSF 的虚假 FOD 峰：
```bash
dwi2response dhollander <preproc_dwi> <wm.txt> <gm.txt> <csf.txt>
dwi2fod msmt_csd <preproc_dwi> <wm.txt> <wmfod.mif> <gm.txt> <gm.mif> <csf.txt> <csf.mif> -mask <brain_mask>
mtnormalise <wmfod.mif> <wmfod_norm.mif> <gm.mif> <gm_norm.mif> <csf.mif> <csf_norm.mif> -mask <brain_mask>
```
`mtnormalise` 做多组织强度归一化，对跨被试可比性重要（连接分析常需要）。

### 单壳数据（单组织 CSD）
只有一个非零 b 值时，无法做多组织分离，用单壳单组织：
```bash
dwi2response tournier <preproc_dwi> <response.txt>
dwi2fod csd <preproc_dwi> <response.txt> <wmfod.mif> -mask <brain_mask>
```
单壳数据在灰质/CSF 区域的 FOD 更易有虚假峰，追踪时依赖 ACT 约束来抑制。

## ACT 的 5tt 图（解剖约束）

Anatomically-Constrained Tractography 用五组织类型（5tt）图约束追踪只在合理组织中进行、在灰白质边界正确起止。

```bash
# 从 T1（或 FreeSurfer 输出）生成 5tt，在 T1 空间
5ttgen fsl <T1> <5tt_T1space.mif>       # 或 5ttgen freesurfer <aparc+aseg>
```

5tt 生成在 T1 空间，需用 `cross-modal-registration` 产出的 **T1→DWI 变换**对齐到 DWI 空间后才能用于追踪：
```bash
# 用配准变换把 5tt 配到 DWI 空间；5tt 是连续的多组织概率图，用线性插值（非最近邻）
mrtransform <5tt_T1space.mif> -linear <T1到DWI变换> <5tt_dwispace.mif> -interp linear
```
注意：5tt 是连续概率图，重采样用**线性**插值；这与传播离散分区（dseg）用最近邻不同——插值方法取决于数据类型（连续 vs 离散），不取决于目标空间。

## 纤维追踪（iFOD2 + ACT + SIFT2）

```bash
tckgen <wmfod_norm.mif> <tracks.tck> \
  -act <5tt_dwispace.mif> -backtrack -seed_dynamic <wmfod_norm.mif> \
  -select <streamline数，如 10M> -algorithm iFOD2
```
- streamline 数量是关键参数，必须记录（核心原则第 4 条）。常用几百万到千万量级，具体数值向用户确认或按其研究惯例，不擅自定一个。
- `-backtrack` 允许在遇到不良区域时回溯，配合 ACT 使用。
- `-seed_dynamic` 动态种子，配合 SIFT2 使用效果更好。

### SIFT2 加权
```bash
tcksift2 <tracks.tck> <wmfod_norm.mif> <sift2_weights.txt>
```
SIFT2 给每条流线一个权重，使流线密度更符合底层 FOD 幅度，改善连接强度的生物学合理性。连接矩阵构建时用这些权重（见 `connectome.md`）。SIFT2 的设置也要记录。

## QC 要点
- FOD 目视：白质内 FOD 峰方向与已知纤维走向一致（如胼胝体、皮质脊髓束）；灰质/CSF 无大量虚假峰（有则回看响应函数与是否用了多组织 CSD）。
- Tractogram 空间分布：streamline 覆盖全脑白质、无大片缺失或异常聚集；起止点符合 ACT 约束（止于灰白质边界，不穿出脑外或深入 CSF）。
- 概率追踪的固有变异：不同运行结果有差异属正常，通过完整记录参数保证可解释性，不要因两次结果不完全一致就误判为错误。
