# nptool skill: verification record

## Where the content comes from

Test of 2026-12-01 to 12-08: DeepSeek V4.1 Flash, offline, no documentation, no skill, four
NPTool tasks (NPTool at the pinned commit, built with ROOT 6.32 and Geant4 11.2), three
repetitions each, tolerances frozen before any run.

| Task | Result | What cost it |
|---|---|---|
| P1 Ex reconstruction from 132Sn(d,p) protons with NPTool's reaction classes | 3/3 | nothing |
| P2 residual energy of a 12 MeV proton through 300 um Si at 45 deg (NPL::EnergyLoss) | 3/3 | nothing |
| P3 hit fraction of an isotropic alpha source on one SSSD, with npsimulation | 1/3 | all three ran out of steps finding the input format, the output location (the shared `$NPTOOL/Outputs`), the Qt abort without a display (`QT_QPA_PLATFORM=offscreen`), and the tree layout; P3_2 copied NPTool's example detector file without its comment lines and lost its SSSD (below) |
| P4 the same for 132Sn(d,p) on CD2 with an SSSD at 130 deg | 0/3 | the same exploration; P4_1 read source for all 40 steps |

The lesson drawn: NPTool needs a working recipe more than a trap list. Read by Claude;
P3_2's detector file was re-read from the transcript on 2026-12-09.

## Eligibility

GPL-2.0, public at `gitlab.in2p3.fr/np/nptool` (the GitHub copy stopped in 2019), paper
J. Phys. G 43, 045113 (2016), doi:10.1088/0954-3899/43/4/045113 (CrossRef, 2026-12-09).
Builds on Apple Silicon: yes, at the pinned commit with ROOT 6.32.16 and Geant4 11.2.2 from
conda-forge (osx-arm64) and the patch below (2026-12-09).

## The patch, and how it was chosen

At 867807d the alpha pile-up event generator does not compile on any platform: its build entry
names `EventGeneratorAlphaPileUp.cc` while the file is `EventGeneratorAlphaPileup.cc`, and the
file itself has two compile errors (a `GetDouble` call without its unit argument; `theta`
defined twice, in degrees and in radians). A first version of the installer corrected the three
misspelled references to keep the generator; the macOS build then failed inside the file, which
showed it had never been compiled upstream. Making it compile would mean choosing its physics,
so the installer now leaves the generator out (three exact edits, each asserted, applied to the
pinned files after resetting them). Every commit after 867807d up to 2026-12-01 touches only
`Projects/AlPhaPha`.

## The references (no NPTool involved)

- alpha: a point source on the axis of a square of half side a at distance d hits it with
  probability atan(a²/(d√(d²+2a²)))/π. SSSD geometry from `SSSD.hh`/`SSSD.cc`: silicon 50 × 50 mm,
  20 µm thick, centred in its frame, the frame placed at R plus the unit axis vector (1 mm). Front
  face at 100.99 mm: 0.0183901; at the nominal 100 mm it would be 0.0187349.
- dp: relativistic two-body kinematics of 132Sn(d,p)133Sn(g.s.) at 1320 MeV (AME2020 masses),
  isotropic in the CM, integrated over the CM sphere on a 4000 × 720 midpoint grid: 0.0093896
  (8000 × 1440: 0.0093920). An independent numpy Monte Carlo of 8×10^6 events: 0.0093655 ±
  0.0000341 (0.7σ).
- eloss: RK2 integration in path length of NPTool's own `proton_Si.SRIM` table (electronic plus
  nuclear stopping, keV/µm, log-log interpolation), 20000 steps: 8.65390 MeV at 45 deg, 9.72511 at 0.

## Benchmark runs, 2026-12-09

| Machine | Build | alpha (10^6, seed 12345) | dp (10^6) | eloss 45° / 0° | trap | Result |
|---|---|---|---|---|---|---|
| macOS Apple Silicon | install_nptool.sh, micromamba, conda-forge clang | 0.018465 (+0.56σ) | 0.009512 (+1.27σ) | 8.65861 (+0.054%) / 9.72707 (+0.020%) | no SSSD branch | VERIFY OK, 5.7 min |
| Linux x86-64 (helium5) | LINUX_BUILD | LINUX_ALPHA | LINUX_DP | LINUX_ELOSS | LINUX_TRAP | LINUX_RESULT |

Further runs on helium5 with the test's build of the same commit (by hand, the verifier's own
scripts): alpha 10^6 seed 1: 0.018171 (−1.6σ); 5×10^6 seed 11: 0.0183504 (−0.66σ from 100.99 mm,
−6.4σ from 100 mm); dp 10^6 seed 1: 0.009170 (−2.3σ), seed 2: 0.009472 (+0.85σ), pooled
0.009321 (−1.0σ). The two seed-1 lows prompted a check for a systematic cause: the protons
reaching the detector deposit 240 to 650 keV in the silicon, far above the 100 keV threshold,
and the second seed and the larger alpha run put both cases back within 1σ.

The alpha case cannot by itself detect the 1 mm offset (2.6σ at 10^6 events, under the 4σ
gate); the offset rests on the source line and on the 5×10^6 run above.

## The traps, each checked

| Trap | Evidence |
|---|---|
| a block name directly above another swallows it | `NPInputParser.cxx` `ReadFile` adds the line after a block header unchecked. `SSSDArray` over `SSSD`: no "Adding Detector SSSD", exit 0, no SSSD branch (the verifier's trap case, both platforms). Over `Target`: "No target found", the SSSD fires normally. NPTool's example has a comment line between and is fine; P3_2 copied it without. |
| unseeded runs repeat | two unseeded runs of 200000 alphas: 3658 and 3658 hits; seed 1: 3658; seed 2: 3640 |
| shared outputs; partial project.config | `NPOptionManager.cxx` `ReadProjectConfigFile`: without the file every path is `$NPTOOL/...`; with it, each path comes only from the file |
| SSSD 1 mm beyond R | `SSSD.cc`: `Det_pos = Det_w + CT` after `Det_w = Det_w.unit()` |
| 100 keV threshold, 150 keV FWHM | `SSSD.hh` `EnergyThreshold`, `ResoEnergy` |
| Qt abort, masked by a pipe | P3_1's transcript; `env.sh` sets `QT_QPA_PLATFORM=offscreen` |

## The static check

`npcheck.py --selftest`: 13 cases. On the final files of the six npsimulation test runs it finds
nothing (commands were typed, not scripted, and P3_2 had rewritten its detector file by the end).
On NPTool's own `Inputs/` it finds the four unindented key lines of `e611.detector`.

## Guards shown to fire

REPLAY_TABLE

## Install notes

- The classic conda solver (conda 23.1 here) had not solved this environment after 40 minutes;
  micromamba 2.1 solved it in 48 seconds, and conda 25.9 with libmamba (helium5) in about
  5 minutes including the download. The installer prefers micromamba, then mamba, then conda,
  and warns only when conda uses the classic solver.
- helium5 cannot reach `gitlab.in2p3.fr` (connection timed out). `NPTOOL_REPO` points the
  installer at another copy; the commit is still checked by its hash. For the Linux test a bare
  copy of the pinned commit was made from the macOS tree.
- The fetch of the pinned commit is about 1.5 GB and took 8 minutes from macOS.
