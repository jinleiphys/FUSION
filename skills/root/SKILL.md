---
name: root
description: >-
  CERN ROOT data analysis (C++ and PyROOT; Brun and Rademakers, NIM A 389, 81 (1997)): TTree
  and RDataFrame analysis, histogram and unbinned fits with Minuit, efficiencies with weights,
  RooFit. This skill is NOT an API manual: it installs ROOT when it is missing, lists the two
  errors that compile, run, exit 0 and still give a wrong uncertainty (a hand-written
  likelihood fitted at Minuit's chi-square error level; a weighted efficiency error without
  the pass/fail correlation), ships a static check for them, and a verified benchmark. Use for
  ROOT分析, 用ROOT拟合, 似然拟合, 最大似然, 误差棒, 加权效率, 效率误差, TTree, RDataFrame, TEfficiency,
  Minuit, Minuit2, TMinuit, RooFit, unbinned likelihood fit, weighted efficiency uncertainty,
  fit error too large, ROOT macro.
---

# ROOT: the traps, not the manual

ROOT is CERN's C++ data analysis framework (LGPL-2.1). Upstream: `root.cern`, source
`github.com/root-project/root`. Papers of record: R. Brun and F. Rademakers, NIM A 389, 81
(1997), doi:10.1016/S0168-9002(97)00048-X; I. Antcheva et al., Comput. Phys. Commun. 180,
2499 (2009), doi:10.1016/j.cpc.2009.08.005. Its minimiser descends from MINUIT: F. James and
M. Roos, Comput. Phys. Commun. 10, 343 (1975), doi:10.1016/0010-4655(75)90039-9 (all checked
on CrossRef, 2026-12-09).

**Why this skill is short.** Before it was written, a small offline model (DeepSeek V4.1
Flash, no documentation) did four ROOT tasks three times each: a low-count peak fit, hit
grouping in a TTree, a weighted efficiency, and matching events across two files. It passed
11 of 12 and handled the API, the tree reading and every compiler error alone. What it got
wrong were two uncertainties, both silent. Those are all this skill covers. For the API read
the installed headers (`$(root-config --incdir)`) and the tutorials of your version
(`github.com/root-project/root`, tag `v6-40-04`, `tutorials/`), not this file.

**Status (2026-12-09):** ROOT 6.40.04. `verify_root.sh` passes on macOS (Apple Silicon,
conda-forge) and Linux x86-64. Evidence in `references/verification.md`.

## Setup

```bash
out="$(skills/root/scripts/install_root.sh)"         # finds ROOT >= 6.30 on PATH, or installs 6.40.04
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^ROOT_ENV=//p')"
[ -n "$ENVSH" ] && { set +u; . "$ENVSH"; }   # conda hooks read unset variables
skills/root/scripts/verify_root.sh                   # VERIFY OK ... (a few seconds)
```

The installer builds nothing: it uses an existing ROOT if there is one, otherwise it makes a
private conda-forge environment in `~/.cache/fusion/root` (about 2 GB) and writes `env.sh`
there; source it in every new shell. Compile a standalone program with
`$(root-config --cxx) $(root-config --cflags) app.cc $(root-config --libs) -lMinuit2`, or run
a macro with `root -l -b -q 'macro.C+'`.

## The silent traps (both seen in the test; neither prints a warning)

1. **A hand-written likelihood fitted at the chi-square error level.** Minuit reports the
   error where the function rises by its error level `UP` above the minimum. The default is
   1, right for a chi-square; for a negative log-likelihood the 1-sigma level is 0.5. Feed an
   NLL to `ROOT::Math::Minimizer`, `TMinuit`, `TVirtualFitter`, `ROOT::Fit::Fitter::FitFCN`
   or a `RooMinimizer` built on your own function without changing it, and the parabolic
   (Hesse) errors of a parameter without limits come out sqrt(2) too large, with no message.
   MINOS intervals change by other, asymmetric factors, and a parameter with limits by another
   factor again (Minuit's internal transformation: 2.02 seen for a bounded quadratic). Two of the three low-count fits in the test did this (6.57 and 6.59
   instead of 4.66 counts) and caught it only by comparing with `TH1::Fit("L")`. Set it
   **before** minimising (in ROOT's C++ interfaces a level changed after the fit does not
   rescale the errors already computed):
   ```cpp
   minimizer->SetErrorDef(0.5);                               // ROOT::Math::Minimizer
   fitter.Config().MinimizerOptions().SetErrorDef(0.5);      // ROOT::Fit::Fitter::FitFCN
   gMinuit->SetErrorDef(0.5);                                 // TMinuit ("SET ERR 0.5")
   rooMinimizer.setErrorLevel(0.5);                           // RooMinimizer on a custom function
   ```
   ```python
   m.errordef = Minuit.LIKELIHOOD        # iminuit, before migrad()
   ```
   A native Minuit2 `FCNBase` has no default: you write `Up()`, and it must return 0.5 for an
   NLL. Or minimise 2·NLL, which belongs at level 1. `TH1::Fit` with `"L"` or `"WL"` sets 0.5
   itself, but follows a global `ROOT::Math::MinimizerOptions::SetDefaultErrorDef` if one was
   changed; RooFit's `fitTo` and `createNLL` keep 0.5 regardless.
   For counts as low as a few per bin, fit the histogram with the Poisson likelihood (`"L"`),
   not the default chi-square, which drops empty bins and biases a peak area; all three runs
   did this correctly.

2. **A weighted efficiency error without the pass/fail correlation.** For
   ε = Σ_pass w / Σ_all w the 1-sigma error is
   ```
   σ_ε = sqrt( (1−ε)² Σ_pass w² + ε² Σ_fail w² ) / Σ_all w
   ```
   for independent events with positive weights (the numerator and the denominator share the
   passing events). It is a large-sample (delta-method) estimate: for a handful of events it
   can fail badly (one unweighted event gives zero). Writing `sqrt(Σ_pass w²)/Σ_all w`, the error of the numerator alone, is
   wrong; how wrong depends on the weights, not on ε alone. With weights independent of
   passing it tends to 1/sqrt(1−ε) times the right value, 1.7 at ε = 0.66. All three runs in
   the test computed it; one submitted it (0.0118 against 0.0068). Compute the formula
   directly. As a cross-check, `TEfficiency` (`SetUseWeightedEvents(true)`,
   `SetStatisticOption(TEfficiency::kFNormal)`, `FillWeighted(pass, w, x)`) gives the same
   number through `GetEfficiencyErrorLow` and `GetEfficiencyErrorUp` at its default 68.3%
   confidence level while the interval stays inside [0, 1]; at another level it is scaled
   (1.96 at 95%), and near the edges one side is clipped, so do not average them there. With
   negative weights neither route is meaningful as written: the denominator must be |Σw| and
   well away from zero. Without weights, `sqrt(ε(1−ε)/N)`, or a Clopper-Pearson interval near
   0 or 1.

## How to work

- **Cross-check every uncertainty with a second, independent route** before reporting it:
  a library call against the hand formula (`TEfficiency`, `TH1::Fit("L")`, RooFit's Hesse), a
  likelihood scan, or toy experiments. That is how the test runs caught trap 1; the one run
  that skipped it submitted trap 2.
- **Write the answer as soon as you have one within the requested uncertainty, then check
  it.** Do not chase differences smaller than the statistics or the stated tolerance.
- **A pipe hides the exit code.** `root -b -q macro.C | tee log` returns tee's status; use
  `set -o pipefail`, and run macros with `-b -q` so a script cannot hang in the event loop.

## Automatic check

```bash
python3 skills/root/scripts/rootcheck.py path/to/analysis    # ROOTCHECK OK 0, or one WARN line per finding
```

Static scan of `*.C *.cc *.cpp *.cxx *.h *.hh *.hpp *.py`, file by file. `NLL_ERRORDEF`: a file
that minimises a log-likelihood itself (Minimizer, Minuit2, TMinuit, TFitter, `FitFCN`,
iminuit) and reads errors back from the minimiser, without `SetErrorDef(0.5)`, `SetUp(0.5)`,
`SET ERR 0.5` (also through `ExecuteCommand`), `errordef = Minuit.LIKELIHOOD`, `Up()` returning
0.5, `setErrorLevel(0.5)`, or a function that takes the log and returns twice the result.
The setting must be code, not text in a string (a command string such as
`Command("SET ERR 0.5")` counts), a level held in a variable counts only if its last value
before the call is 0.5, a function returning twice its log-likelihood counts only if it is the
one handed to the minimiser, and the setting must come before the first minimisation (one made
after `Migrad`/`migrad` is flagged). A profile scan that only uses the minimum is not flagged. `WEIGHTED_EFF`: `sqrt(<passing w² sum>)/<weight sum>`. Variables are
recognised by name (w2, sumw2, sw2 with pass, p, num, sel, acc, over a weight-sum name such as
sumw, sw, w, den, tot, all), including RDataFrame results dereferenced with `*`; an unusual
name escapes. Not recognised: a Gaussian NLL written as a quadratic without a log call, a
RooFit NLL built from your own formula, and a chi-square on log residuals (flagged wrongly). A
finding is a reason to read the line, not a proof. On the final code of the twelve test runs
it warns on the four files that printed default-level errors in the two runs that hit trap
1, on both places where the run that submitted trap 2 computed it, and on one run that
printed the wrong form beside the right one as a comparison; nothing in the other eight runs.

## Benchmark

`verify_root.sh` compiles `examples/bench/rootbench.cc` in a fresh directory with the
`root-config` of exactly the ROOT the installer reported (the executable's compiled-in
version must match) and runs:

| Case | What | Reference | Pass |
|---|---|---|---|
| nll | unbinned lifetime fit of 1000 exponential decay times through `ROOT::Math::Minimizer` (Minuit2) | analytic: estimate = sample mean, error = mean/√N | estimate to 1e-5, error to 1e-3 with `SetErrorDef(0.5)`; the default level must read back as 1 and give √2 times the error |
| eff | weighted efficiency, 2000 events, weights exp(G(0, 0.7)) independent of a pass probability 0.66 | analytic SD = sqrt(p(1−p) e^{σ²}/N) = 0.013533, fixed by the generator alone; and the spread of ε over 4000 toy experiments | toy spread within 4/√(2·4000) = 4.5% of the analytic SD, the formula (averaged over the toys) within 0.5%, the first sample's within 12%; toy mean within 5 standard errors of 0.66; `TEfficiency` equal to the formula to 1e-6; the trap formula at least 1.3 times too large; at the default seed every value equal to the recorded run to 1e-9 |

Measured: the NLL error agrees with mean/√N to 4.3e-5 and the default level gives 1.4143
times it; the toy spread is 0.96% below the analytic SD and the toy-averaged formula 0.15%
below it; `TEfficiency` reproduces the formula to every printed digit; the trap formula is
1.73 times too large. The bench also reports the ROOT version of the library it loaded,
which must match the headers it was compiled against. Before any of this the verifier runs
two self-tests that must each report all cases passed: one perturbs a real record once per
gate and requires exactly that gate to fire; the other runs the static check on its fixtures,
once more with its fix recognisers switched off. The verifier accepts
exactly one complete record per run and recomputes every ratio itself. These cases test the
two traps and the build; they say nothing about the physics of an analysis.
