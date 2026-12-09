# geant4 skill: verification record

## Where the content comes from

The trap list is not drawn from the manual. It is what a model got wrong without help.
Test of 2026-12-01 to 12-08: DeepSeek V4.1 Flash, offline, no documentation, no skill, four
Geant4 11.4 tasks, three repetitions each, tolerances frozen before any run. Every log was
read and each error sorted into "Geant4 or the compiler reported it" and "silent".

| Task | Result | What cost it |
|---|---|---|
| alpha telescope, 60 + 1000 um Si at 45 deg | 3/3 | nothing silent that survived |
| HPGe full-energy-peak efficiency, 1332.5 keV | 3/3 | scorer not wired (efficiency 0, caught), unseeded MT runs repeating, both fixed |
| 3He(n,p) fraction, thermal beam | 1/3 | "nCapture" counted (2 runs), atmosphere fed to an SI formula (1 run, fixed); both failures had a passing number and never wrote it |
| 60Co summing, true coincidence | 0/3 | 1-year decay threshold (3/3, no warning); 2 of 3 then had a passing number and never wrote it |

Every error Geant4 or the compiler reported was recovered from. This record is a
single-model read (Claude), not cross-checked.

## Benchmark runs, 2026-12-08, Geant4 11.4.3 (after the Codex fixes)

| Machine | Build | he3 (10^6, seed 12345) | co60 default / raised | Result |
|---|---|---|---|---|
| Linux x86-64 (helium5), conda-forge qt build, Geant4 on PATH | system compiler | 0.655326 ± 0.00048 | 0/200, 200/200 | VERIFY OK, 27 s |
| macOS Apple Silicon, conda-forge noqt build (install_geant4.sh) | Apple clang | 0.655308 ± 0.00048 | 0/200, 200/200 | VERIFY OK, 24 s |

Predictions from 1 − exp(−nσL), n = P/kT = 1.00139e20 cm^-3, L = 2 cm:

- **0.65533** with σ = 5318.5 b, the value Geant4 itself uses for this gas at 293 K (G4NDL
  4.7.1 tabulates 5316 b at 0.0253 eV; queried from the initialised material by Codex).
  Both platforms agree with it within 0.05 standard errors. This is the tight check:
  geometry, density, transport and scoring, given Geant4's data.
- **0.65633** with σ = 5333 ± 7 b, the published thermal value (Mughabghab, *Atlas of Neutron
  Resonances*, as quoted in arXiv:1904.11893; the Atlas itself not checked against a
  database here). 3He(n,p) is a neutron cross-section standard (Carlson et al., *Evaluation
  of the Neutron Data Standards*, Nucl. Data Sheets 148, 143 (2018),
  doi:10.1016/j.nds.2018.02.002, checked on CrossRef). The 0.15% gap to the first prediction
  is Geant4's evaluated data, about 2 standard errors at 10^6 events, so the published check
  carries 0.0015 of fixed allowance.

Earlier runs (before the fixes, 2×10^5 events): 0.65780 on both platforms, seed 12345;
Linux 10^6 events, seeds 1 and 2: 0.65492, 0.65585. Pooled by event count,
0.655605 ± 0.000320 (Codex).

## Guards shown to fire

Each was broken on a copy and the suite run again (2026-12-08, macOS, final harness):

| Change | Expected | Seen |
|---|---|---|
| he3 cell at 3 atm instead of 4 | he3 fails | `he3 0.55058 ...` then `VERIFY FAIL: he3: fraction outside the window` |
| threshold call removed from the co60 "raised" run | co60 fails | `VERIFY FAIL: co60 with the threshold raised: 0 of 200 produced 60Ni` |
| 60Co decay file `z27.a60` removed | the scorer reads 0, the verifier refuses | `reacted=0`; `VERIFY FAIL: 60Co decay file missing` |
| `G4V_NEV_HE3=10` | refused | `VERIFY FAIL: G4V_NEV_HE3=10: at least 200000 events are needed` |
| five malformed records (wrong mode, missing field, extra field, wrong version, reacted > nev) | each rejected | each rejected with its reason |
| an `env.sh` the installer did not write | left intact | installer exits 1, file unchanged |
| `g4check.py --selftest` | each bad case raises only its own check, good cases nothing | 20/20 |

`g4check.py` on the final source trees of the twelve test runs: `RDM_THRESHOLD` on G4_0 (the
one 60Co run that never found the threshold) and `PROCESS_NAME` on G3_2, nothing on the
other ten. G3_2 is a diagnostic match, not a surviving scoring error: its final code counted
the reaction correctly by products (0.65512) and kept a `"nCapture"` counter beside it that
read 0. Two earlier checker versions were discarded on this data: one flagged
`#include "G4RadioactiveDecayPhysics.hh"` and physics lists with radioactive decay but no
radioactive source (five false positives in G1/G2), and an SI-literal check flagged three
correct 3He density calculations for each wrong one.

## Codex adversarial pass, 2026-12-08

Four blockers and seven further defects, all fixed and each attack replayed (table above):

1. co60 counted a process invocation as a decay: with `z27.a60` missing it printed VERIFY OK
   with 200/200 "decays" and zero daughters. Now a decay is counted only when 60Ni is among
   the secondaries, and the verifier checks the file.
2. The UI threshold command before `/run/initialize` is rejected (command not found) and
   nothing changes; SKILL.md had said "before". Now: after `/run/initialize`; g4check flags
   the wrong order.
3. Malformed records passed (zero fraction with infinite error, a missing field, wrong mode
   or event count, a partial 17/200 default count). Now exactly one record, every field equal
   to the request, integers only, fraction recomputed; a partial default count fails.
4. The installer overwrote an `env.sh` it had not written. Now a header line marks its own
   file, anything else is left alone, and the new file is validated before it replaces the old.
5. The threshold applies to the mean life and to the sampled decay time, not to the
   half-life (7 y: no 60Co decays; 8 y: about a third still dropped). SKILL.md corrected;
   g4check flags values below 1000 y.
6. The he3 window could not tell Geant4's data from the published value, and 10 events
   "certified" a 2 atm cell. Now two predictions, at least 2×10^5 events, default 10^6.
7. A PATH `geant4-config` reporting 11.3.0 gave `VERIFY OK geant4=11.3.0` while cmake built
   against 11.4.3; empty data directories passed. Now the build is bound to the reported
   prefix, the executable prints its compiled-in version, and the exact data files are checked.
8. g4check missed `QGSP_BIC_HP` and `FTFP_BERT_HP` (both register radioactive decay), block
   comments, natural boron and lithium, and flagged stable `/gps/ion 2 4`. Fixed, with fixtures.
9. This record overstated the G3_2 finding; corrected above.
10. Failure output was swallowed by command substitution. Runs are now called directly, each
    with its own log; failures go to stderr.
11. Nits: seed advice (equal totals prove nothing), absolute vs relative binomial error, the
    examples are not in the conda build. Reworded.

Checked and found correct by Codex: the 3He formula for this geometry (101 elastic
scatterings in 2×10^5 histories; the triton tag agrees event by event with an independent
count over 131,556 reactions); HP filing of 3He(n,p), 10B(n,alpha), 6Li(n,t) as
`neutronInelastic` (1,065 10B and 344 6Li reactions observed); the mm^3 number density; the
1-year default since 11.2; the C++ setter before initialization. Limit stated in the skill:
g4check cannot tell whether a macro is executed, so a fix anywhere in the tree clears it.

## Install notes found on the way

- conda-forge on Apple Silicon resolves `hdf5 1.14.6` for geant4 11.4.3; it is thread-safe,
  but cmake found Homebrew's `/opt/homebrew/lib/cmake/hdf5` first through PATH, and Geant4's
  `G4HDF5Shim.cmake` stopped with "not built with support for thread safety". `env.sh` now sets
  `HDF5_ROOT` and `CMAKE_PREFIX_PATH` to the environment.
- The conda activation scripts reference unset variables; source `env.sh` with `set +u` in
  scripts that run under `set -u`.
- An x86 conda on Apple Silicon needs `CONDA_SUBDIR=osx-arm64`; the installer sets it.
