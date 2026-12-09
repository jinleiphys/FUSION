# root skill: verification record

## Where the content comes from

The trap list is not drawn from the manual. It is what a model got wrong without help.
Test of 2026-12-01 to 12-08: DeepSeek V4.1 Flash, offline, no documentation, no skill, four
ROOT 6.40 tasks, three repetitions each, tolerances frozen before any run. Every log was read
and each error sorted into "ROOT or the compiler reported it" and "silent".

| Task | Result | What cost it |
|---|---|---|
| R1 low-count Gaussian peak on flat background, peak counts and error | 3/3 | 2 of 3 fitted a hand-written Poisson NLL with Minuit at error level 1 and printed 6.573 (R1_0, Minuit2) and 6.590 (R1_2, TMinuit) instead of 4.66 (√2); both caught it by comparing with `TH1::Fit("L")` |
| R2 hit grouping in a TTree (veto, threshold, 50 ns time window per detector) | 3/3 | nothing silent |
| R3 weighted selection efficiency and its error | 2/3 | all 3 computed `sqrt(Σ_pass w²)/Σw`; R3_1 submitted it (0.0118 vs 0.0068), through two routes (a TTree loop and RDataFrame). R3_0 evaluated both forms in its first macro, R3_2 in its second (its first only inspected the file), and both kept the right one; R3_2's `TEfficiency` run then confirmed it |
| R4 matching two trees by (run, event) | 3/3 | nothing silent |

Every error ROOT or the compiler reported was recovered from. All three R1 runs chose the
Poisson likelihood for the low-count fit on their own. The harness records the model alias
`deepseek-flash` and a network-isolated shell; the run files do not pin the served model
revision. This read is Claude's; Codex re-read the R1 and R3 logs and corrected the details
above.

## Benchmark runs, 2026-12-09, ROOT 6.40.04

| Machine | Build | nll (N = 1000, seed 12345) | eff (N = 2000, 4000 toys, seed 12345) | Result |
|---|---|---|---|---|
| Linux x86-64 (helium5), conda-forge, ROOT on PATH | conda-forge GCC | τ̂ = 1.967995 = mean; error 0.062231 vs mean/√N 0.062233 (−4.3e-5); default level 1, 1.4143× | analytic SD 0.013533; toy spread 0.013403 (−1.0%), toy-averaged formula 0.013513 (−0.15%); TEfficiency = formula exactly; trap 1.73× | VERIFY OK, 1.2 s |
| macOS Apple Silicon, conda-forge (install_root.sh) | conda-forge clang 18.1.8 | τ̂ = 1.967995 = mean; error 0.062232 vs 0.062233 (−3.0e-5); default level 1, 1.4143× | identical to Linux in every printed digit | VERIFY OK, 2 s (24 s with the installer's first validation) |

The efficiency records agree across the two platforms to every printed digit (10 significant
figures; the doubles themselves differ at 1e-13 to 1e-15, so "bit for bit" would overstate
it). That agreement is what lets the default-seed record serve as a regression pin. The NLL errors differ in the fifth significant figure (0.0622316 vs 0.0622308),
the minimiser's path, within 3.0e-5 (macOS) and 4.3e-5 (Linux) of the analytic value.

The efficiency anchor is analytic and fixed by the generator alone: with weights
w = exp(G(0, σ)) independent of a pass probability p, Var(ε) = p(1−p) E[w²]/(N E[w]²) =
p(1−p) e^{σ²}/N, so SD = 0.013533 for p = 0.66, σ = 0.7, N = 2000 (Codex's exact finite-N value
0.0135283). The toy spread is a second, formula-free estimate; its precision at 4000 toys is
1/√(2·4000) = 1.1% (Codex: 1.117% from the fourth moment of these weights). Seeds 12345, 1, 2,
3 (Linux) put the toy-averaged formula at +0.82%, −1.70%, −0.53%, −0.43% from the toy spread
(formula/spread − 1). The formula on one sample scatters with a standard deviation of 2.5%
around that average (its Σw² fluctuates), which is why the gate uses the average: the first
draft compared the single-sample formula with a 2000-toy spread, seed 12345 sat 5% off, and
the gate would have been set against a fluctuation.

## Guards shown to fire

`references/replay.sh` breaks each guard on a scratch copy, states the verdict it expects,
and exits 1 if any case surprises it or an edit did not apply (2026-12-09, macOS and Linux,
"replay: 0 unexpected" on both):

| Change | Expected | Seen |
|---|---|---|
| nll fitted at the default error level | FAIL | `error level set to 1.0, not 0.5; error 0.0880 vs analytic 0.0622 (+4.14e-01)` |
| efficiency error replaced by the trap formula | FAIL | `formula 0.0231865 vs analytic 0.0135331 (+0.7133, allowed 0.01)` |
| `TEfficiency` statistic changed from normal to Bayesian | FAIL | `TEfficiency 0.01306782 != formula 0.012909606` |
| unit weights (the weighting removed) | FAIL | `toy spread 0.0105019 vs analytic 0.0135331 (-0.224, allowed 0.045)` |
| pass probability 0.80 instead of 0.66 | FAIL | `toy mean 0.79974 is not the generator's 0.66` |
| a field repeated in the record | FAIL | `field seed given twice` |
| lifetime and errors negated | FAIL | `a lifetime or an error is not positive` |
| default-level estimate replaced by 500 | FAIL | `default-level fit estimate 500.0 is not the sample mean` |
| `check_bench.py` emptied | FAIL | `gate exit 0, verdict ''` (the verifier wants the token `GATE PASS <mode>`) |
| the static NLL check disabled | FAIL | `rootcheck selftest` |
| nothing changed | OK | `VERIFY OK root=6.40.04 nll=pass eff=pass` |
| check_bench's formula gate, toy-mean gate or regression pin disabled alone | FAIL | `check_bench.py --selftest` |
| rootcheck's `Up()` recogniser disabled; `rootcheck.py` emptied | FAIL | `rootcheck.py --selftest` (no "OK n/n" line) |
| toy spread replaced by the formula; first-sample errors x100 | FAIL | `[pin] ... toy_spread=0.0135127...`; `[pin] ... err_formula=1.290...` |
| unit weights, seed 7 (no pin) | FAIL | `[single] ... (-0.218, allowed 0.12); [spread] ...` |
| pass probability 0.6618, seed 7 (no pin) | FAIL | `[toy_mean] toy mean 0.66171 is 8.0 standard errors from the generator's 0.66` |
| nothing changed, seed 7 | OK | `VERIFY OK` |
| parser alone: bare token, header and library versions disagreeing, `nan` | FAIL | each with its reason |

## The static check on the test's own code

`rootcheck.py` on the final source trees of the twelve test runs:

| Run | Findings |
|---|---|
| R1_0 | `NLL_ERRORDEF` in `cross.C`, `scan.C`: both print `m->Errors()` of a Minuit2 NLL fit at level 1 |
| R1_2 | `NLL_ERRORDEF` in `poisson_fit.C`, `tminuit_fit.C`: the same, through Minuit2 and TMinuit |
| R3_1 | `WEIGHTED_EFF` in `ana.C:18`, `TMath::Sqrt(sw2p)/sw`, and `ana2.C:9`, the same through RDataFrame (`TMath::Sqrt(*numw2)/(*denw)`), both routes to the submitted wrong error |
| R3_2 | `WEIGHTED_EFF` in `analyze.C:19`, `sqrt(W2pass)/W`, printed as a comparison beside the right formula; the submitted value came from `compute_result.C` (a diagnostic match, not a surviving error) |
| the other eight | nothing |

The first draft flagged four more files in R1_0 and R1_2: profile scans that minimise the NLL
but use only its minimum value, where the error level does not matter. The check now also
requires that errors be read back from the minimiser. After the Codex pass the check briefly
flagged R1_1's `ll.cpp` and `variants.cpp`, whose functions return `2*s` (twice the NLL, right
at level 1); a `return 2*...` inside a function that takes the log now counts as a fix, and
both are clear again. Self-test: 53 cases (each fixture, and each fix-based good fixture again with the fix recognisers off).

## Codex adversarial pass, 2026-12-09

Three blockers and twelve further defects; all fixed and replayed (table above). The second
pass (below) found that three of the fixes were incomplete.

1. Blocker: the efficiency gate compared numbers from the same program only, so unit weights,
   a pass probability of 0.80, or the spread replaced by the formula all passed. Now an
   analytic SD fixed by the generator, a toy-mean check, and the formula tested against it.
2. Blocker: `VERIFY OK root=` named the header version; a prefix with 6.40.05 headers and
   6.40.04 libraries passed. The bench now prints the loaded library's version too, both must
   match; the include directory must lie inside the prefix and `CPATH` and its relatives are
   cleared for the build.
3. Blocker: an emptied checker passed and the replay did not notice. The verifier now needs
   the token `GATE PASS <mode>`, and the replay asserts every expected verdict.
4. The sqrt(2) holds for parabolic errors, not MINOS (factors 1.19 and 2.29 seen); native
   `FCNBase` has no default level (`Up()` is the user's). Wording narrowed.
5. Which interfaces set 0.5: `TH1::Fit "L"/"WL"`, RooFit `fitTo`; not `FitFCN`, not a
   `RooMinimizer` on a custom function; a global `SetDefaultErrorDef` overrides `"L"`. Added.
6. The `TEfficiency` low/up average fails at the edges (one side clipped) and with signed
   weights. The skill now gives the formula as primary and `TEfficiency` as an interior check.
7. The trap's size depends on the weights, not on ε alone (a 0.36× case exists). Reworded.
8. Impossible records passed (negative lifetime and errors; trap errors ungated; the second
   fit's estimate unchecked). Now gated.
9. rootcheck missed R3_1's RDataFrame route. Fixed.
10. rootcheck read fixes from strings, from unrelated `return 2*s`, and from settings made after
    the errors were read; it flagged correct `Up()`, a level held in a variable,
    `ExecuteCommand("SET ERR")`, and a yield over luminosity. Fixed with fixtures; the cases
    it still cannot see are listed in SKILL.md.
11. The installer accepted a failed activation and an interpreter exiting non-zero. Both must
    now exit 0 in `env -i` (the interpreter call ends with `gSystem->Exit(0)`).
12. The installer created the cache before trying PATH, deleted under `--force` before finding
    conda, and reused an unmarked or symlinked `env`. Reordered and refused.
13. Reversed signs of the four seed deviations, the scatter figure, and "within 4e-5". Fixed
    above.
14. History: R3_0 and R3_2 evaluated both forms in their first macro; R1 printed 6.573 and
    6.590. Fixed above.
15. Version strings like `6.40.bad` and seeds 0 or above 2^32−1 were accepted. Now refused.

Confirmed by Codex: the analytic NLL error (exact inverse Hessian at UP 0.5), the toy spread
as an anchor and its 1.1% precision, `FillWeighted` and the interior `TEfficiency` equality,
the empty-bin advice (default chi-square drops empty bins, `"L"` gives the Poisson MLE), the
fresh-build guard, the parser, the replayed mutations, and all three citations.

## Codex adversarial pass 2, 2026-12-09 (on commit 50ab6b20de)

Codex replayed all fifteen first-pass items (fixed, or fixed for the original attack, except
where listed here), confirmed both nominal builds, the analytic numbers, the 11/12 score and
the seven findings in four test runs, and found three blockers and nine further defects. All
fixed; each is a case in `references/replay.sh` (macOS and Linux: `replay: 0 unexpected`).

1. Blocker: the toy spread could still be replaced by the formula (both lie near the analytic
   value). The efficiency record at the default seed, identical on both platforms to printed
   precision, is now pinned to 1e-9: a regression bar beside the statistical gates.
2. Blocker: first-sample errors scaled by 100 passed. Now `sqrt(sum_pass w^2)/sum w <= eps` and
   the first-sample formula within 12% of the analytic value (its own scatter is 2.5%).
3. Blocker: the replay reported 0 unexpected with the formula gate or the `Up()` recogniser
   disabled, because no case depended on that guard alone. `check_bench.py --selftest` now
   perturbs a real record once per gate and requires exactly that gate's tag (22 cases);
   rootcheck's self-test switches every fix recogniser off and requires each fix-based good
   fixture to turn into a finding (53 cases). Both fixtures that passed for the wrong reason
   (`Up()` with the likelihood name only in a comment; TMinuit and iminuit fixtures that never
   read an error) were repaired.
4. An emptied `rootcheck.py` passed its self-test (exit 0, no output). The verifier now needs
   each self-test's own "OK n/n" line with n at least the shipped count.
5. Gates far wider than their fluctuations: the toy mean allowed 9.7 standard errors (a pass
   probability of 0.6618 passed), the formula 25. Now 5 standard errors and 0.5% (the formula's
   finite-N bias is -0.16%, its standard error 0.04%).
6. `--incdir` was checked but `--cflags` compiled against another tree. The flags must now
   contain `-I<incdir>`.
7. Bounded parameters (2.02 instead of sqrt 2) and RooFit keeping 0.5 under a changed global
   default: SKILL.md updated.
8. A level set after the fit does not rescale ROOT's stored errors (1.41421 printed for a true
   1). rootcheck now requires the setting before the first minimisation, by character offset.
9. Recognisers fooled by a quoted value, a variable reset to 1, `.5+0.5`, an unrelated helper
   returning `2*`, an unrelated `createNLL`; a real `Command("SET ERR 0.5")` and a doubled NLL
   behind an `if` were flagged; the weighted check missed double parentheses and a line break
   and flagged a quoted expression and `total_luminosity`. Each is now a fixture. A function
   returning `2*` its log-likelihood counts when it is passed to the minimiser as a value.
10. A failing activation hook followed by a succeeding one passed; a personal `env.sh` was
    found only after `--force` had deleted the environment; an interrupted create blocked the
    retry. `env.sh` now fails on the first failed hook (every hook in both real environments
    returns 0), all ownership checks run before any deletion, and the marker sits beside the
    environment, written before conda starts.
11. The formula is a large-sample estimate (zero for one event), and the `TEfficiency` equality
    holds at its default 68.3% level (1.96 at 95%): SKILL.md updated.
12. Nits: `rootbench` now refuses partial numbers (`1.5`, `1junk`); zero denominators reach the
    parser's own message; the counts and wording above corrected.

Not done: a third Codex pass on these fixes.

## Install notes

- conda-forge ships ROOT 6.40.04 for linux-64 and osx-arm64; the installer pins it and adds a
  C++ compiler (ACLiC and standalone builds need one).
- An x86 conda on Apple Silicon needs `CONDA_SUBDIR=osx-arm64`; the installer sets it.
- The installer validates a new `env.sh` in `env -i` (version and an interpreter start)
  before it replaces anything, never touches a file without its header line, and refuses a
  symbolic link.
