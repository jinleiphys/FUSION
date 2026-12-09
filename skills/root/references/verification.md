# root skill: verification record

## Where the content comes from

The trap list is not drawn from the manual. It is what a model got wrong without help.
Test of 2026-12-01 to 12-08: DeepSeek V4.1 Flash, offline, no documentation, no skill, four
ROOT 6.40 tasks, three repetitions each, tolerances frozen before any run. Every log was read
and each error sorted into "ROOT or the compiler reported it" and "silent".

| Task | Result | What cost it |
|---|---|---|
| R1 low-count Gaussian peak on flat background, peak counts and error | 3/3 | 2 of 3 fitted a hand-written Poisson NLL with Minuit at error level 1 and printed 6.59 instead of 4.66 (√2); both caught it by comparing with `TH1::Fit("L")` |
| R2 hit grouping in a TTree (veto, threshold, 50 ns time window per detector) | 3/3 | nothing silent |
| R3 weighted selection efficiency and its error | 2/3 | all 3 wrote `sqrt(Σ_pass w²)/Σw` first; R3_1 submitted it (0.0118 vs 0.0068), the others replaced it after a `TEfficiency` cross-check |
| R4 matching two trees by (run, event) | 3/3 | nothing silent |

Every error ROOT or the compiler reported was recovered from. All three R1 runs chose the
Poisson likelihood for the low-count fit on their own. This record is a single-model read
(Claude), not cross-checked.

## Benchmark runs, 2026-12-09, ROOT 6.40.04

| Machine | Build | nll (N = 1000, seed 12345) | eff (N = 2000, 4000 toys, seed 12345) | Result |
|---|---|---|---|---|
| Linux x86-64 (helium5), conda-forge, ROOT on PATH | conda-forge GCC | τ̂ = 1.967995 = mean; error 0.062231 vs mean/√N 0.062233 (−4.3e-5); default level 1, 1.4143× | spread 0.013403, formula 0.013513 (+0.8%), TEfficiency = formula exactly, trap 1.73× | VERIFY OK, 1.2 s |
| macOS Apple Silicon, conda-forge (install_root.sh) | conda-forge clang 18.1.8 | τ̂ = 1.967995 = mean; error 0.062232 vs 0.062233 (−3.0e-5); default level 1, 1.4143× | identical to Linux in every printed digit | VERIFY OK, 2 s (24 s with the installer's first validation) |

The efficiency records agree bit for bit across the two platforms (same TRandom3 stream, no
minimiser). The NLL errors differ in the fifth significant figure (0.0622316 vs 0.0622308),
the minimiser's path, both within 4e-5 of the analytic value.

The efficiency anchor is the spread of ε over toy experiments, so it does not depend on any
error formula. Its own precision is 1/√(2·4000) = 1.1%. Seeds 12345, 1, 2, 3 (Linux) put the
formula averaged over the toys at −0.8%, +1.7%, +0.5%, +0.4% from the spread. The formula on
one sample scatters by about ±3.5% around that average (its Σw² fluctuates with log-normal
weights), which is why the gate uses the average: on the first draft, which compared the
single-sample formula with a 2000-toy spread, seed 12345 sat 5% off and the gate would have
been set against a fluctuation.

## Guards shown to fire

Each broken on a scratch copy by `references/replay.sh`, which asserts that every edit applied
(2026-12-09, Linux and macOS, identical outcomes):

| Change | Seen |
|---|---|
| nll fitted at the default error level | `VERIFY FAIL: check_bench nll: error level set to 1.0, not 0.5; error 0.08801 vs analytic 0.06223 (+4.14e-01) ...` |
| efficiency error replaced by the trap formula | `VERIFY FAIL: check_bench eff: formula 0.0231865 vs toy spread 0.0134031 (+0.730, allowed 0.045); TEfficiency ... != formula` |
| `TEfficiency` statistic changed from normal to Bayesian | `VERIFY FAIL: check_bench eff: TEfficiency 0.01306782 != formula 0.012909606` |
| a field repeated in the result record | `VERIFY FAIL: check_bench nll: field seed given twice` |
| the static NLL check disabled | `VERIFY FAIL: rootcheck selftest` |
| bare token, wrong compiled-in version, `nan` error (parser alone) | each rejected with its reason |
| everything restored | `VERIFY OK root=6.40.04 nll=pass eff=pass` |

## The static check on the test's own code

`rootcheck.py` on the final source trees of the twelve test runs:

| Run | Findings |
|---|---|
| R1_0 | `NLL_ERRORDEF` in `cross.C`, `scan.C`: both print `m->Errors()` of a Minuit2 NLL fit at level 1 |
| R1_2 | `NLL_ERRORDEF` in `poisson_fit.C`, `tminuit_fit.C`: the same, through Minuit2 and TMinuit |
| R3_1 | `WEIGHTED_EFF` in `ana.C:18`, `TMath::Sqrt(sw2p)/sw`, the submitted wrong error |
| R3_2 | `WEIGHTED_EFF` in `analyze.C:19`, `sqrt(W2pass)/W`, printed as a comparison beside the right formula; the submitted value came from `compute_result.C` (a diagnostic match, not a surviving error) |
| the other eight | nothing |

The first draft flagged four more files in R1_0 and R1_2: profile scans that minimise the NLL
but use only its minimum value, where the error level does not matter. The check now also
requires that errors be read back from the minimiser. Self-test: 18 fixtures, each bad case
raising only its own check.

## Install notes

- conda-forge ships ROOT 6.40.04 for linux-64 and osx-arm64; the installer pins it and adds a
  C++ compiler (ACLiC and standalone builds need one).
- An x86 conda on Apple Silicon needs `CONDA_SUBDIR=osx-arm64`; the installer sets it.
- The installer validates a new `env.sh` in `env -i` (version and an interpreter start)
  before it replaces anything, never touches a file without its header line, and refuses a
  symbolic link.
