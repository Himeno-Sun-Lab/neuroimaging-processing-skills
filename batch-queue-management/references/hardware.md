# Hardware detection and resource planning

Before running a batch, first establish the available compute resources, and set the degree of parallelism and each job's resource request accordingly - do not pull a parallelism number out of thin air (too high causes OOM / jobs killed by the scheduler, too low wastes resources). Strategy: **auto-detect whatever can be auto-detected; if detection fails, or in the HPC case, ask the user**.

## Local: auto-detection

Before executing locally, detect the machine's resources and suggest a degree of parallelism based on them:
- **CPU cores**: `nproc` (Linux) or read `/proc/cpuinfo`; in Python use `os.cpu_count()`.
- **Memory**: `free -g` or read `/proc/meminfo`; determines how many heavy tasks can run concurrently (a single recon-all or fMRIPrep instance consumes several GB up to more than ten GB).
- **GPU (if any)**: `nvidia-smi` (if present and it returns normally, an NVIDIA GPU is available); relevant to whether eddy_cuda and some tools can use GPU acceleration.
- The detection commands themselves are handled per the "Tool availability and local documentation" principle: if a command is missing or errors, do not guess; ask the user instead.

Plan based on the detection results: `parallel subjects x threads per task <= total cores`, and `parallel subjects x peak memory per task <= total memory` (leave headroom). Memory, not core count, is usually the real bottleneck for heavy tasks (recon-all/fMRIPrep) - derive the safe degree of parallelism from memory.

## HPC: ask the user + query the scheduler

On HPC, "detecting the local machine" is meaningless (login node != compute node). Instead:
- **Query the scheduler for node configuration** (if the commands are available): for SLURM use `sinfo` (partitions, node counts, states), `scontrol show node` (CPU/memory per node), `sinfo -o "%P %c %m %G"` (CPU/memory/GPU per partition). Use these to learn the compute node specs.
- **Ask the user** for information that cannot be obtained from commands: which partition/queue and account to use, per-job resource request limits, whether there is a GPU partition, concurrent job limits, queueing policy, etc. These vary by cluster; if they cannot be detected, ask - do not assume.
- Set each rule's `resources` (mem_mb/runtime/threads) accordingly, for sbatch to request.

## When detection fails or information is insufficient

If any item cannot be detected (command missing, insufficient permissions, HPC nodes cannot be queried), **ask the user for the specific missing item** (How many cores are available? How much memory? Is there a GPU? HPC partition and limits?); do not force a run with a guessed default (per the core principle: if it is missing, ask; do not guess).

## First-run calibration

Even with resource information in hand, each step's actual peak memory/runtime must still be based on measurement: for the first run, do a small trial batch (1-2 subjects), measure each step's actual usage, and then set the `resources` and parallelism for the full batch accordingly. Record the measured values in config, for the full batch and for reproducibility.

## Relationship to parallelism/threads
- Per-tool multithreading parameters (FreeSurfer `-openmp`, MRtrix `-nthreads`, fMRIPrep `--nprocs/--omp-nthreads`, the ANTs threading environment variable, eddy GPU) are documented within each processing skill.
- This skill is responsible for the global trade-off: bring both dimensions - "threads per task" and "number of subjects running in parallel" - under the resource constraint together, so that their product does not exceed the actual hardware.
