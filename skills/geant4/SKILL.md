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
(`$(geant4-config --prefix)/include/Geant4`) and the shipped examples
(`share/Geant4/examples`), not this file.

**Status (2026-12-08):** Geant4 11.4.3. `verify_geant4.sh` passes on macOS (Apple Silicon,
conda-forge) and Linux x86-64. Evidence in `references/verification.md`.

## Setup

```bash
out="$(skills/geant4/scripts/install_geant4.sh)"     # finds Geant4 >= 11.2 on PATH, or installs 11.4.3
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_ENV=//p')"
[ -n "$ENVSH" ] && . "$ENVSH"                        # data-set variables, HDF5_ROOT, PATH
skills/geant4/scripts/verify_geant4.sh               # VERIFY OK ... (about 30 s)
```

The installer builds nothing: it uses an existing Geant4 if there is one, otherwise it makes
a private conda-forge environment in `~/.cache/fusion/geant4` (about 3 GB with data sets).
Source `env.sh` in every new shell: the data paths (`G4NEUTRONHPDATA`, `G4LEDATA`, ...) live
there, and so does `HDF5_ROOT`, without which a Homebrew HDF5 makes cmake stop with a
"not built with support for thread safety" error.

Build an application the usual way: `cmake -S app -B app/build && cmake --build app/build`.

## The silent traps (each seen in the test; none prints a warning)

1. **Long-lived radioactive sources do not decay.** Since Geant4 11.2 a nuclide whose
   half-life exceeds the "threshold for very long decay times", 1 year by default, is
   transported but never decayed. 60Co (5.27 y), 137Cs, 22Na, 133Ba, 152Eu, 241Am, 226Ra
   all fall above it: the run finishes, exits 0 and scores nothing. The test hit this in 3 of 3
   60Co runs. Raise it before the physics list is built:
   ```cpp
   G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year);
   ```
   or in a macro, before `/run/initialize`: `/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year`.
   Then **count decays** (steps of the primary ion ending in a process whose name contains
   `Radioactiv`; print the names once to see which)
   and check that every primary decayed. Also: create the ion with `GetIon(Z,A,E)` inside
   `GeneratePrimaries`, not in the generator's constructor, where GenericIon is not ready yet.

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
   registered, gives an efficiency of exactly 0. A multithreaded run that is not seeded
   reproduces the same events, so two "independent" runs agree perfectly. Set the seed
   from the command line (`G4Random::setTheSeed(seed)`) and treat identical counts from two
   runs as a bug.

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
  (binomial: `sqrt(p(1-p)/N)`), and quote the error with the number.

## Automatic check

```bash
python3 skills/geant4/scripts/g4check.py path/to/app      # G4CHECK OK 0, or one WARN line per finding
```

Static scan for traps 1 and 2: a radioactive-ion source with radioactive decay and no raised
threshold (`RDM_THRESHOLD`), and `"nCapture"` tested while 3He, 10B or 6Li is present
(`PROCESS_NAME`). Run it before the first production run. A finding is a reason to read
the named line, not a proof. Unit mixing (trap 3) is not scanned: literals scanned that way
flagged correct code as often as wrong code, so check it at run time with the print above.
On the twelve applications from the test it flagged exactly the two with these errors
left in them, and none of the other ten.

## Benchmark

`verify_geant4.sh` builds `examples/bench/g4bench.cc` in a fresh directory and runs:

| Case | What | Reference | Pass |
|---|---|---|---|
| he3 | 0.0253 eV neutrons through 2 cm of 3He at 4 atm, 293.15 K; fraction undergoing 3He(n,p) | 1 − exp(−nσL) = 0.65633 with σ = 5333 ± 7 b (thermal value), n = P/kT | within 4 stat + 0.0005 |
| co60 | 200 60Co ions at rest, default and raised decay threshold | 0/200 and 200/200 decays | exact |

The 3He anchor is a published number, not an earlier Geant4 run: the cross section is 1/v,
so the thermal motion of the gas does not change the rate, and elastic scattering (a few b)
is below the statistics. If a future Geant4 changes the 1-year default, the co60 line
reports it instead of failing.
