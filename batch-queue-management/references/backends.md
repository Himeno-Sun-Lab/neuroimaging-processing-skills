# Execution backends: local and HPC

The same set of Snakemake rules adapts to local and HPC by switching the execution mode; the rules themselves do not change (this is one of the main reasons for choosing Snakemake).

## Local (multiprocessing)
```bash
snakemake --cores <N> --use-conda   # or --use-singularity (for container steps such as fMRIPrep)
```
`--cores` controls the degree of parallelism. Note that heavy steps (recon-all, fMRIPrep) use a lot of memory, so parallelism is limited by memory; do not max it out by CPU core count alone and cause OOM.

## HPC (job scheduler, e.g. SLURM)
Use the corresponding Snakemake profile to submit each job as a cluster job:
```bash
snakemake --profile <slurm_profile> --jobs <max_concurrent_jobs>
```
- The profile defines how rules are turned into sbatch submissions (partition, account, resource mapping, etc.); configure it for your cluster.
- Each rule declares its resource requirements for the scheduler to allocate:
```python
rule recon_all:
    resources:
        mem_mb = 8000,
        runtime = 600      # minutes; recon-all takes hours, allocate enough based on actual usage
    threads: 4
```
- Set resource requirements according to each step's actual behavior (core principle: verify uncertain values, do not fill in an arbitrary one) - recon-all and fMRIPrep have high memory and time requirements; too little gets the job killed by the scheduler, too much wastes queue time. For the first run, do a small trial batch to measure actual usage before deciding.

## Containers (fMRIPrep, etc.)
For steps that run in containers, such as fMRIPrep, use Singularity/Apptainer locally and the cluster-supported container solution on HPC; use Snakemake's `--use-singularity` or specify the container image in the rule. Make sure the container is available on both backends.

## Consistency between the two backends
- Rules, dependencies, status gates and checkpoint-resume logic are exactly the same on both backends; only the execution dispatch differs.
- Switching from local to HPC changes only the execution command / profile, not the pipeline definition - this ensures the same workflow produces consistent results in different environments, and makes it easy to distribute to people using different environments.

## Parameterized configuration
Put the subject list, resources and backend choice in `config/`, separate from the rules, so the same Snakefile can be reused across environments and batches.
