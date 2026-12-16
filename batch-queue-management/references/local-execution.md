# Robustness of local execution (pitfalls hit in long batch runs)

When running a whole batch locally (whether with Snakemake `--cores N` or a lightweight concurrent queue you wrote yourself), there is a class of pitfalls that "have nothing to do with the processing algorithms and are purely about execution orchestration" which can silently stall the whole batch or cause misjudgments. They are recorded below by category, to be followed when orchestrating on the local backend.

## Judging whether a job is "alive or stalled": look at CPU time, not wall-clock time

Long tasks (eddy, tractography, recon-all, fMRIPrep) vary enormously in runtime, so **wall-clock duration cannot be used as a stall criterion**:

- The same step can differ several-fold in runtime across subjects (differences in data difficulty and convergence speed). A single multi-shell eddy run taking 5-8 hours on CPU is normal, not a stall.
- The criterion should be **whether the process's CPU time is increasing** (observe with `ps -o time,command`, or check for new log lines, growing temporary outputs, growing output files), not "how long it has been running". Only stagnant CPU time indicates a suspected stall.
- When a step has well-defined "progress watermark" files, use them to judge (e.g. eddy's `*.eddy_post_eddy_shell_PE_translation_parameters` indicates it has entered the final phase, and `*_post_eddy.nii.gz` indicates it is nearly done).

## Concurrency: concurrency x threads per task <= physical cores; err on the low side

Excessive concurrency is not only no faster, it **amplifies** each job's runtime and masquerades as a stall: multiple I/O-heavy / memory-heavy jobs (e.g. several multi-shell eddy or tractography runs concurrently) compete for disk and memory bandwidth, stretching single-job runtime several-fold, which easily gets misjudged as "stuck" and wrongly killed. First get it working at low concurrency (e.g. 2), observe the real single-job runtime and resource usage, then decide the degree of concurrency. For the core trade-off see `hardware.md`.

## macOS specifics

- **Detect processes by parsing `ps -Ao command`, not with `pgrep -a`**: macOS `pgrep` has no `-a` option (list the full command line), so `pgrep -af <pat>` in a script behaves differently / fails on macOS, making "is this job running" always return no, which in turn **restarts the same job endlessly** and causes thrash. Use a portable form like `ps -Ao command | grep <runner> <sub>`.
- **Prevent system sleep from interrupting the whole batch**: laptops/workstations idle-sleep by default, so an overnight batch gets suspended (symptom: "more than ten hours of wall-clock time passed but only a few completed"). Use `caffeinate -i -w <queue PID>` (or `-s`, effective only on AC power) bound to the queue process, so it is released automatically when the queue ends. To tell whether sleep occurred: a job's CPU time << wall-clock duration is a sign it was suspended.

## When writing your own concurrent queue (not Snakemake)

Snakemake already handles most of the issues below; a hand-written lightweight queue must implement them itself:

- **Launch each job only once (launch-once)**: maintain an "attempted" set and never restart a job just because one check did not see it - otherwise, combined with the `pgrep` pitfall above, it will restart endlessly.
- **Be conservative in failure detection, using a triple condition**: declare a job failed only when it **was once detected as alive -> then disappeared from the alive set -> and has no completion output** (record it only once, and do not retry automatically). Declaring failure based only on "not currently running" causes false kills: in the window right after a job starts, before `ps` reflects it, it would be misjudged as failed.
- **Do not retry automatically** (unless explicitly requested): record failures in `*_status.tsv` / the failure list for manual handling, consistent with the "failure isolation + QC gate" principles. Slow jobs that were wrongly killed often complete normally when retried on an idle machine - first rule out contention/sleep factors, then decide whether it is really a data problem.

## Do not let diagnostic commands self-match the process scan

When using `grep`/`ps` to investigate "which jobs are running", if your diagnostic command line itself contains the regex/script name the queue uses to match jobs, it will be picked up by the `ps` scan, creating **phantom jobs** (a nonexistent "live" entry or a subsequently mis-recorded "failed" entry). When writing detection regexes, exclude the command itself (e.g. the bracket trick `grep "[r]unner"`, or `grep -v grep`), and watch for such fake entries when checking the failure list.

## Background launches must truly detach from the session

Background processes started with `nohup ... &` or a bare `&` in an interactive agent/shell may be killed when that shell exits, leading to "thought it was running in the background, but it wasn't". Launch in a way that truly detaches from the session (`setsid`/`start_new_session`, a dedicated background-run mechanism, or hand it off to Snakemake/the scheduler), and after launching **verify that the process is actually alive** before walking away.
