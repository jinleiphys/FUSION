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

## Benchmark runs, 2026-12-09, Geant4 11.4.3 (after both Codex passes)

| Machine | Build | he3 (10^6, seed 12345) | co60 default / raised (cascades) | Result |
|---|---|---|---|---|
| Linux x86-64 (helium5), conda-forge qt build, Geant4 on PATH | conda-forge GCC 15.3 | 0.655326 ± 0.00048 | 0/200, 200/200 (200) | VERIFY OK, 28 s |
| macOS Apple Silicon, conda-forge noqt build (install_geant4.sh) | Apple clang | 0.655308 ± 0.00048 | 0/200, 200/200 (200) | VERIFY OK, 25 s |

The he3 counts are identical to those of 2026-12-08, before the second round of changes. The
co60 default arm reads back an effective threshold of 1 y, the raised arm 1e60 y. At 2000
events (seed 7) the raised arm gives 2000 decays and 1997 events with both cascade gammas,
consistent with the 99.88% beta branch through the 2506 keV level; at an 8 y threshold, 130 of
200 decay.

Predictions from 1 − exp(−nσL), n = P/kT = 1.00139e20 cm^-3, L = 2 cm:

- **0.65533** with σ = 5318.5 b, the value Geant4 itself uses for this gas at 293 K (G4NDL
  4.7.1 tabulates 5316 b at 0.0253 eV; queried from the initialised material by Codex).
  Both platforms agree with it within 0.05 standard errors (macOS 0.054, Linux 0.017). The
  verifier prints this prediction but does not gate on it (see below).
- **0.65633** with σ = 5333 ± 7 b, the published thermal value (Mughabghab, *Atlas of Neutron
  Resonances*, as quoted in arXiv:1904.11893; the Atlas itself not checked against a
  database here). 3He(n,p) is a neutron cross-section standard (Carlson et al., *Evaluation
  of the Neutron Data Standards*, Nucl. Data Sheets 148, 143 (2018),
  doi:10.1016/j.nds.2018.02.002, checked on CrossRef). The 0.15% gap to the first prediction
  is Geant4's evaluated data, 2.1 standard errors at 10^6 events, so the published check
  carries 0.0015 of fixed allowance.

Both are straight-path, absorption-only estimates (elastic scattering, which changes path and
energy, occurs in about 100 of 2×10^5 histories). The gate is the published prediction alone.
It does not tell the two cross sections apart: the published central value itself, 656333 of
10^6, passes. An earlier gate on the library value keyed on the data directory's name, which
an alias defeats; it was dropped rather than made to look like a discrimination it is not.

Earlier runs: 2×10^5 events, seed 12345, 0.657780 on both platforms (the same count is
reproduced by the replay suite below); Linux 10^6 events, seeds 1 and 2: 0.65492, 0.65585.
The three Linux 10^6 runs pooled: 0.655604 ± 0.000320 (Codex).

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
| `g4check.py --selftest` | each bad case raises only its own check, good cases nothing | 20/20 (35/35 after the second pass) |

Second round, 2026-12-09, macOS, each on a scratch copy (script kept outside the repo). Where
a data directory was swapped, the copy re-applied the swap after `env.sh`'s activation hooks,
which otherwise reset it silently, and asserted that edit took:

| Change | Expected | Seen |
|---|---|---|
| bench raises the threshold in the default arm too | co60 fails | `VERIFY FAIL: co60 default arm: the decay process uses a threshold of 1e+60 y, not the documented 1 y default` |
| PhotonEvaporation directory holding only a README | refused | `VERIFY FAIL: 60Ni level file missing` |
| 3He elastic cross section removed, rest of G4NDL intact | refused | `VERIFY FAIL: 3He Elastic cross section missing` |
| `z28.a60` removed, bench run directly (file check bypassed) | cascade gate sees it | `reacted=200 cascade=0` |
| record with `reacted` twice; record with a bare trailing token | rejected | `field reacted given twice`; `token 'junk' is not key=value` |
| `env.sh` replaced by a dangling symlink | left alone | installer exits 1, link kept |
| NDL activation hook broken, `G4NEUTRONHPDATA` exported by the caller | refused | `data sets missing ... after a clean activation: G4NEUTRONHPDATA`, `env.sh` unchanged |
| cache `bin` on PATH, `env.sh` not sourced | cache route, not the bare PATH route | `GEANT4_ENV=~/.cache/fusion/geant4/env.sh` |
| everything restored | VERIFY OK | `VERIFY OK ... he3_fraction=0.657780 co60_trap=present co60_cascade=200/200` (2×10^5 events) |

`g4check.py` on the final source trees of the twelve test runs: `RDM_THRESHOLD` on G4_0 (the
one 60Co run that never found the threshold) and `PROCESS_NAME` on G3_2, nothing on the
other ten. G3_2 is a diagnostic match, not a surviving scoring error: its final code counted
the reaction correctly by products (0.65512) and kept a `"nCapture"` counter beside it that
read 0. Two earlier checker versions were discarded on this data: one flagged
`#include "G4RadioactiveDecayPhysics.hh"` and physics lists with radioactive decay but no
radioactive source (seven false warning sites in three trees, five of them in G2_0), and an
SI-literal check flagged three correct 3He density calculations for each wrong one. After the
second pass the same two trees, and only they, are flagged. A first draft of the second-pass
checker demanded 10^30 y and flagged G4_1 (10^6 y) and G4_2 (10^9 y), both correct for 60Co;
the bar became 10^6 y (≥ 20 mean lives of every laboratory source, 239Pu being the longest at
3.5×10^4 y), 10^12 y when a primordial nuclide is the source.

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

## Codex adversarial pass 2, 2026-12-09 (on commit 0162cf7b63)

The original eleven attacks were replayed and stayed fixed; Codex confirmed the baseline
counts, the decay physics, the HP filing and the citations independently. New findings, all
fixed and replayed in the second table above:

1. Blocker: the co60 default arm could pass broken. With the threshold raised in both arms,
   200/200 was reported as "default changed in this release". The bench now reads back the
   threshold the decay process uses; the default arm must show 1 y and 0 decays, otherwise it
   fails.
2. Blocker: incomplete data passed (a README-only PhotonEvaporation; the 3He elastic file
   missing, 130692 vs 131556 reactions at 2×10^5). Now the exact files are checked, and the
   co60 case counts the 1173 + 1332 keV cascade, so level data is exercised, not only present.
3. The record parser accepted duplicate keys and bare tokens. Now rejected.
4. The installer replaced a dangling symlinked `env.sh`, and validated with inherited `G4*`
   variables. Now it refuses symlinks and validates in `env -i`.
5. The cache's `bin` on PATH bypassed activation; `GEANT4_DATA_DIR` was ignored. Both handled.
6. The two he3 gates could not tell the two cross sections apart; one was keyed on a
   directory name. The library gate was dropped and the limit stated (above).
7. g4check accepted ineffective settings: after `beamOn`, overwritten by a lower value, a bare
   C++ number (ns), an invalid UI unit; it used 365.25-day years (CLHEP: 365). Fixed with
   fixtures.
8. A 1000 y bar loses 226Ra (0/200) and 241Am (154/200); tritium was exempt. Bar now 10^6 y,
   10^12 y for primordial sources; only fixed stable light ions are exempt.
9. g4check missed `FTFP_BERT_HP_EMZ`, `QGSP_BIC_AllHPT`, numeric `FindOrBuildElement(5)`, and
   comment delimiters inside string literals. Fixed with fixtures.
10. SKILL.md called the 3He formula exact; it is a straight-path, absorption-only reference.
11. Nits: the historical numbers above (0.657780, 0.655604 ± 0.000320, 0.054 σ, GCC 15.3, the
    false-warning count), diagnostics on malformed output, "every fresh process" for the
    seed advice, "sampled global time". All applied.

Not done: a third Codex pass on these fixes. The replays above are Claude's.

## Harness back-port from the ROOT reviews, 2026-12-09

The two Codex passes on the ROOT skill found that a harness can look tested while no case
depends on a single guard. The same structure now holds here: the gates moved from inline
shell into `check_g4.py`, each with a tag; `check_g4.py --selftest` (11 cases) trips each gate
alone; the verifier requires `GATE PASS <mode>` from every gate call and an "OK n/n" line from
both self-tests (an emptied script exits 0 too). The installer tries PATH before creating
anything, checks every refusal before deleting anything, finds conda before `--force` deletes,
keeps its ownership marker beside the environment (written before conda starts), and its
`env.sh` fails on the first failed activation hook. `references/replay.sh` asserts each
verdict: default arm raised, 3 atm cell, README-only level data, the fraction gate and the
cascade gate each disabled alone, `check_g4.py` and `g4check.py` emptied, and the restored suite;
"replay: 0 unexpected" on macOS and Linux, with the benchmark numbers unchanged (655308 and
655326 of 10^6). Not reviewed by Codex; Claude's replays only.

## Install notes found on the way

- conda-forge on Apple Silicon resolves `hdf5 1.14.6` for geant4 11.4.3; it is thread-safe,
  but cmake found Homebrew's `/opt/homebrew/lib/cmake/hdf5` first through PATH, and Geant4's
  `G4HDF5Shim.cmake` stopped with "not built with support for thread safety". `env.sh` now sets
  `HDF5_ROOT` and `CMAKE_PREFIX_PATH` to the environment.
- The conda activation scripts reference unset variables; source `env.sh` with `set +u` in
  scripts that run under `set -u`.
- An x86 conda on Apple Silicon needs `CONDA_SUBDIR=osx-arm64`; the installer sets it.
