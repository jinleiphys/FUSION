---
name: geant4
description: >-
  Geant4 detector and transport simulation (C++ toolkit; Agostinelli et al., NIM A 506, 250
  (2003)): silicon telescopes, HPGe efficiency and summing, neutron detectors, radioactive
  sources, energy loss, any Monte Carlo of particles through matter. This skill is NOT an API
  manual: it installs Geant4 when it is missing, lists the errors that compile, run, exit 0
  and still give a wrong number (radioactive sources that never decay, reactions counted by
  the wrong process name, unit mixing), ships a static check for them, and a verified
  benchmark. Use for 跑Geant4, Geant4模拟, 探测器模拟, 探测效率, 全能峰效率, 符合相加, 60Co
  summing, HPGe efficiency, silicon telescope dE-E, 3He neutron detector, radioactive decay
  source, G4RadioactiveDecay, physics list, Geant4 application.
---

# Geant4: the traps, not the manual

Geant4 is the CERN-led C++ toolkit for the passage of particles through matter. Upstream:
`geant4.web.cern.ch`, source `gitlab.cern.ch/geant4/geant4` (Geant4 Software License,
open source). Papers of record: S. Agostinelli et al., NIM A 506, 250 (2003),
doi:10.1016/S0168-9002(03)01368-8; J. Allison et al., IEEE TNS 53, 270 (2006),
doi:10.1109/TNS.2006.869826; J. Allison et al., NIM A 835, 186 (2016),
doi:10.1016/j.nima.2016.06.125 (all checked on CrossRef, 2026-12-08).

**Why this skill is short.** Before it was written, a small offline model (DeepSeek V4.1
Flash, no documentation) did four Geant4 tasks three times each. It wrote working
applications on its own: geometry, physics lists, scoring and every compiler error were
handled without help. What cost results were a few errors Geant4 does not report, and its
own habits. Those are all this skill covers. For API details read the installed headers
(`$(geant4-config --prefix)/include/Geant4`) and the upstream examples for your version
(`gitlab.cern.ch/geant4/geant4`, tag `v11.4.3`, directory `examples/`; the conda build does
not install them), not this file.

**Status (2026-12-09):** Geant4 11.4.3. `verify_geant4.sh` passes on macOS (Apple Silicon,
conda-forge) and Linux x86-64. Evidence in `references/verification.md`.

## Setup

```bash
out="$(skills/geant4/scripts/install_geant4.sh)"     # finds Geant4 >= 11.2 on PATH, or installs 11.4.3
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_ENV=//p')"
[ -n "$ENVSH" ] && { set +u; . "$ENVSH"; }                     # data-set variables, HDF5_ROOT, PATH
skills/geant4/scripts/verify_geant4.sh               # VERIFY OK ... (about 30 s)
```

The installer builds nothing: it uses an existing Geant4 if there is one, otherwise it makes
a private conda-forge environment in `~/.cache/fusion/geant4` (about 3 GB with data sets).
Source `env.sh` in every new shell: the data paths (`G4NEUTRONHPDATA`, `G4LEDATA`, ...) live
there, and so does `HDF5_ROOT`, without which a Homebrew HDF5 makes cmake stop with a
"not built with support for thread safety" error.

Build an application the usual way: `cmake -S app -B app/build && cmake --build app/build`.

## The silent traps (each seen in the test; none prints a warning)

1. **Long-lived radioactive sources do not decay.** Since Geant4 11.2 radioactive decay has
   a "threshold for very long decay times", 1 year by default, applied twice: a nuclide whose
   **mean life** (not half-life) exceeds it is not decayed at all, and a decay whose sampled
   global time exceeds it is dropped. 3H, 60Co (mean life 7.6 y), 137Cs, 22Na, 133Ba, 152Eu,
   241Am, 226Ra all fall above the default: the run finishes, exits 0 and scores nothing. The
   test hit this in 3 of 3 60Co runs. A threshold T loses about exp(−T/τ) of the decays of a
   nuclide with mean life τ, so a value just above the mean life is not enough (at 8 y, a
   third of 60Co decays are still dropped; at 1000 y, all of 226Ra and a quarter of 241Am).
   Set a huge value, in C++ **before** the run manager is initialised:
   ```cpp
   G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year);
   ```
   or in a macro **after** `/run/initialize` and before `/run/beamOn` (before initialization
   the command does not exist yet, is rejected, and nothing changes):
   ```
   /run/initialize
   /process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year
   /run/beamOn 100000
   ```
   Then **count decays by their products** (the daughter nucleus among the secondaries of the
   primary's last step), not by the process name: with the nuclide's decay file missing the
   decay process still fires and produces nothing. Also: create the ion with `GetIon(Z,A,E)`
   inside `GeneratePrimaries`, not in the generator's constructor, where GenericIon is not
   ready yet. Reference lists with `_HP`, `_AllHP`, `_HPT` in their name (also with an EM
   suffix, `FTFP_BERT_HP_EMZ`), and `Shielding`, `LBE`, include radioactive decay, so the
   threshold matters for them too.

2. **Reactions are not where their name suggests.** With the HP neutron models, 3He(n,p)3H,
   10B(n,alpha)7Li and 6Li(n,t)4He are filed under the process `neutronInelastic`;
   `nCapture` is radiative capture only, so a counter keyed on it reads about zero. Identify
   a reaction by its products (a triton, an alpha), never by a process-name guess, and never
   by a substring: `find("elastic")` also matches `neutronInelastic`. If you must use a
   name, print the process names that actually occur first.

3. **Geant4 units and SI do not mix.** Everything is in internal units (MeV, mm, ns): a
   volume is mm³, so a number density printed as `rho/molarMass*Avogadro` is per mm³, 1000
   times smaller than per cm³. Geant4's `4*atmosphere` is not 405300. Build materials with
   Geant4's own constants (`k_Boltzmann`, `Avogadro`, `atmosphere`, `kelvin`), then **print
   what Geant4 built and compare with a hand estimate** before trusting any result:
   ```cpp
   G4cout << mat->GetDensity()/(g/cm3) << " g/cm3, "
          << mat->GetTotNbOfAtomsPerVolume()*cm3 << " atoms/cm3" << G4endl;
   ```

4. **A scorer that is not wired up reads zero, and a seed that is not set repeats.** A
   logical-volume pointer taken before `Construct()` ran, or a user action created but not
   registered, gives an efficiency of exactly 0. A run that is not seeded explicitly
   reproduces the same events in every fresh process, so two "independent" runs are one run
   counted twice. Set the seed from the command line (`G4Random::setTheSeed(seed)`) and print it;
   equal totals alone prove nothing (two seeds can give the same count), the seed is the
   evidence.

## How to work (the habits that cost most results)

- **Write the answer as soon as you have one within the requested uncertainty, then check
  it.** In the test, 4 of 5 failed Geant4 runs held a passing number and ran out of steps
  cross-checking it. Save first; refine after.
- **Do not chase a discrepancy smaller than the statistics or the stated tolerance.** Two
  runs spent about 20 steps each on a 0.3% gap between Geant4's evaluated cross section and a
  hand-entered one.
- **A pipe hides the exit code.** `./app | tee log` returns tee's status: a crash reads as
  success. Use `set -o pipefail` or check the log.
- **Statistical error first.** Decide the event count from the requested relative error
  (binomial: absolute error `sqrt(p(1-p)/N)`, relative error that divided by `p`), and quote
  the error with the number.

## Automatic check

```bash
python3 skills/geant4/scripts/g4check.py path/to/app      # G4CHECK OK 0, or one WARN line per finding
```

Static scan for traps 1 and 2. `RDM_THRESHOLD`: an ion source that is not a stable light
nucleus (`GetIon`, `/gun/ion`, `/gps/ion`; tritium counts) with radioactive decay in the
physics (explicitly, or through an `_HP`/`Shielding`/`LBE` reference list), and no effective
threshold. Every setting is checked, since the last one executed wins: below 10^6 y (10^12 y
if 238U, 235U, 232Th, 40K or 87Rb is a source), without a unit (a bare C++ number is in ns),
a C++ call after `Initialize()`/`BeamOn()` in the same file, or a macro command before
`/run/initialize` or after the last `/run/beamOn`. `PROCESS_NAME`: `"nCapture"` tested
while 3He, boron or lithium is present (by name, NIST material, isotope or Z). Run it before
the first production run. A finding is a reason to read the named line, not a proof; the
scan cannot see whether a macro is executed, nor the run-time order of C++ calls spread over
several files. Unit mixing (trap 3) is not scanned: literals scanned
that way flagged correct code as often as wrong code, so check it at run time with the print
above. On the final code of the twelve test runs it warns on two: the one 60Co run that
never raised the threshold, and one 3He run that still counted `"nCapture"` as a diagnostic
next to a correct product tally.

## Benchmark

`verify_geant4.sh` checks that the data files each case reads exist (the 3He inelastic,
elastic and capture cross sections, the 60Co decay file, the 60Ni level file, the ENSDF state
table), builds `examples/bench/g4bench.cc` in a fresh directory against exactly the Geant4
the installer reported (the executable's compiled-in version must match), and runs:

| Case | What | Reference | Pass |
|---|---|---|---|
| he3 | 10^6 neutrons of 0.0253 eV through 2 cm of 3He at 4 atm, 293.15 K; fraction undergoing 3He(n,p) | 1 − exp(−nσL), n = P/kT, published σ = 5333 ± 7 b: 0.65633 | within 4 stat + 0.0015 |
| co60 | 200 60Co ions at rest, default and raised threshold; a decay is counted when 60Ni is produced, a cascade when both 1173 and 1332 keV gammas appear | default: threshold read back as 1 y, 0 decays; raised: threshold read back ≥ 10^59 y, 200 decays, cascades in 99.9% (1997 of 2000 measured) | exact, cascades ≥ 194 |

The he3 reference is a straight-path, absorption-only estimate: the 1/v cross section makes
the absorption rate independent of the gas's thermal motion, and elastic scattering, which
does change path and energy, happens in about 100 of 2×10^5 histories. With Geant4's own
σ = 5318.5 b (G4NDL 4.7.1 at 293 K) the same formula gives 0.65533, which both platforms
reproduce within 0.05 standard errors; the verifier prints it for information only. The two
predictions are 2.1 standard errors apart at 10^6 events, so this case checks geometry,
density, transport, scoring and data presence at the 0.2% level; it does not discriminate
between the two cross sections. The verifier needs at least 2×10^5 events and accepts exactly
one complete result record per run, recomputing the fraction from the integer counts. The co60
default arm reads back the threshold the decay process actually uses, so a control that got
the wrong value fails, and a future Geant4 that changes the 1-year default fails loudly too
(the trap then needs rechecking for that version). Before the runs, two self-tests must each report all cases passed:
the static check on its fixtures, and the gates on inputs built to trip each one alone; the
gates must then print their own pass token. `references/replay.sh` breaks each guard on a copy
and asserts that it fires.
