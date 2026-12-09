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

## Benchmark runs, 2026-12-08, Geant4 11.4.3

| Machine | Build | he3 (200k, seed 12345) | co60 default / raised | Result |
|---|---|---|---|---|
| Linux x86-64 (helium5), conda-forge qt build | system cmake | 0.65780 ± 0.00106 | 0/200, 200/200 | VERIFY OK, 8 s |
| macOS Apple Silicon, conda-forge noqt build (install_geant4.sh) | Apple clang | 0.65778 ± 0.00106 | 0/200, 200/200 | VERIFY OK, 25 s |

Further he3 runs on Linux with 10^6 events: seed 1, 0.65492 ± 0.00047; seed 2,
0.65585 ± 0.00047. Mean of the three seeds about 0.6562 against the analytic 0.65633.

**Anchor.** The thermal 3He(n,p) cross section 5333 ± 7 b at 2200 m/s is the tabulated value
(Mughabghab, *Atlas of Neutron Resonances*), quoted with that uncertainty in arXiv:1904.11893;
the Atlas itself was not checked against a database here. The reaction is a neutron
cross-section standard from thermal to 50 keV (Carlson et al., *Evaluation of the Neutron Data
Standards*, Nucl. Data Sheets 148, 143 (2018), doi:10.1016/j.nds.2018.02.002, checked on
CrossRef). With n = P/kT = 1.00139e20 cm^-3 and L = 2 cm, 1 − exp(−nσL) = 0.65633, and the
±7 b moves it by ±0.0005, which is the fixed part of the pass window.

## Guards shown to fire

Each was disabled or broken on a copy and the suite run again (2026-12-08, macOS):

| Change | Expected | Seen |
|---|---|---|
| he3 cell at 3 atm instead of 4 | he3 fails | `VERIFY FAIL: he3: fraction 0.549745 ...` |
| threshold call removed from the co60 "raised" run | co60 fails | `VERIFY FAIL: co60 with the threshold raised: 0 of 200 decayed` |
| `g4check.py --selftest` | each bad case raises only its own check, good cases nothing | 10/10 |

`g4check.py` on the final source trees of the twelve test runs: `RDM_THRESHOLD` on G4_0 (the
one 60Co run that never found the threshold), `PROCESS_NAME` on G3_2 (still counting
"nCapture"), nothing on the other ten. Two earlier versions were discarded on that data: one
flagged `#include "G4RadioactiveDecayPhysics.hh"` and physics lists with radioactive decay but
no radioactive source (five false positives in G1/G2), and an SI-literal check flagged three
correct 3He density calculations for each wrong one.

## Install notes found on the way

- conda-forge on Apple Silicon resolves `hdf5 1.14.6` for geant4 11.4.3; it is thread-safe,
  but cmake found Homebrew's `/opt/homebrew/lib/cmake/hdf5` first through PATH, and Geant4's
  `G4HDF5Shim.cmake` stopped with "not built with support for thread safety". `env.sh` now sets
  `HDF5_ROOT` and `CMAKE_PREFIX_PATH` to the environment.
- The conda activation scripts reference unset variables; source `env.sh` with `set +u` in
  scripts that run under `set -u`.
- An x86 conda on Apple Silicon needs `CONDA_SUBDIR=osx-arm64`; the installer sets it.
