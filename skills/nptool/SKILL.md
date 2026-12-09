---
name: nptool
description: >-
  NPTool, the simulation and analysis framework for low-energy nuclear physics experiments
  built on Geant4 and ROOT (Matta et al., J. Phys. G 43, 045113 (2016)): npsimulation with
  detector, source and reaction files, silicon arrays (SSSD, MUST2, AnnularS1, ...), two-body
  reactions in inverse kinematics, NPL::Reaction kinematics, NPL::EnergyLoss with SRIM tables.
  It builds NPTool from a pinned commit (with the one patch it needs), gives a run recipe that
  works, lists the traps that run, exit 0 and still give a wrong number (a detector block that
  silently vanishes, every run repeating the same events, outputs in a shared directory, an SSSD
  placed 1 mm beyond R), ships a static check, and a benchmark against analytic and
  kinematic references. Use for NPTool, npsimulation, npanalysis, 探测器模拟, 硅探测器阵列,
  逆运动学, (d,p) 模拟, 立体角效率, detector file, reaction file, SSSD, MUST2, energy loss SRIM.
---

# NPTool: a recipe that runs, and its traps

NPTool is a Geant4 and ROOT framework for low-energy nuclear-physics experiments: detector
geometries and their data classes, event generators (sources, beams, two-body reactions),
and ROOT libraries for kinematics and energy loss. Upstream: `gitlab.in2p3.fr/np/nptool`
(GPL-2.0; the GitHub copy `adrien-matta/nptool` stopped in 2019). Paper of record: A. Matta,
P. Morfouace, N. de Séréville, F. Flavigny, M. Labiche and R. Shearman, J. Phys. G 43, 045113
(2016), doi:10.1088/0954-3899/43/4/045113 (checked on CrossRef, 2026-12-09).

**Why this skill looks like this.** Before it was written, a small offline model (DeepSeek
V4.1 Flash, no documentation) did four NPTool tasks three times each. Using NPTool's library
classes (reaction kinematics, energy loss) it passed 6 of 6. Running `npsimulation` end to
end it passed 1 of 6: five runs spent all their steps finding out how to write the input
files, where the output went, why the program aborted, and how to read the tree. So this skill
starts with a working recipe, then lists the silent traps. For anything else read the source:
`$NPTOOL/NPSimulation/Detectors/<name>/` for a detector's input keys and geometry,
`$NPTOOL/NPLib/Detectors/<name>/T<name>Data.h` for its data class, `$NPTOOL/Inputs/` for
example files.

**Status (2026-12-09):** commit 867807d (branch NPTool.2.dev, 2026-11-30), ROOT 6.32.16,
Geant4 11.2.2. `verify_nptool.sh` passes on macOS (Apple Silicon) and Linux x86-64. Evidence
in `references/verification.md`.

## Setup

```bash
out="$(skills/nptool/scripts/install_nptool.sh)"          # first run: download and build, 20 to 60 min
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^NPTOOL_ENV=//p')"
set +u; . "$ENVSH"; set -u                                 # conda hooks read unset variables
skills/nptool/scripts/verify_nptool.sh                     # VERIFY OK ... (about 10 min)
```

Everything goes under `~/.cache/fusion/nptool`: a conda-forge environment (ROOT 6.32,
Geant4 11.2: NPTool's dictionaries do not build with ROOT 6.40), and the NPTool tree at the
pinned commit, built in place. It needs conda, mamba or micromamba; prefer mamba or micromamba
(Miniforge ships mamba): an old conda with the classic solver took over 40 minutes on this
environment without finishing, micromamba solved it in 48 seconds. Only the detectors in
`NPTOOL_DETLIST` are built (default `SSSD`); for others, for example
`NPTOOL_DETLIST="SSSD MUST2 AnnularS1" install_nptool.sh --rebuild`.

No source is changed. One thing is repaired on macOS: the pinned commit holds two event
generators whose file names differ only in case (`EventGeneratorAlphaPileUp`, built and
working, and `EventGeneratorAlphaPileup`, an unbuilt draft that does not compile). A
case-insensitive filesystem keeps one file per name, and the checkout can leave the draft
where the build expects the working one; the installer writes the working files back from git
and checks their hashes. On Linux the checkout is already right. If your network cannot reach
`gitlab.in2p3.fr`, set `NPTOOL_REPO` to another copy holding the pinned commit.

## The recipe

Work in a directory of your own, with these files (`examples/bench/` has complete ones):

0. `mkdir -p out` first: if the output directory is missing, npsimulation runs every event,
   prints a full summary, exits 0, and writes nothing (ROOT only logs "not writable").
1. **`project.config`**, so the output lands in `./out` and not in the shared
   `$NPTOOL/Outputs/Simulation` (where every run of every user collides). Give **every** path:
   with this file present NPTool takes all paths from it and leaves the missing ones empty.
   ```
   Project
    AnalysisOutput= ./out/
    SimulationOutput= ./out/
    CalibrationOutput= ./out/
    EfficiencyOutput= ./out/
    EnergyLoss= /full/path/to/nptool/Inputs/EnergyLoss/
   ```
2. **A detector file** (`-D`): a `Target` block, then one block per detector. Block names start
   in column 0, every key line is indented with spaces (not a tab), angles carry `deg`
   (`THETA= 2 rad` is silently read as another angle), and a line containing `%` anywhere is a
   comment as a whole, so never put a comment after a key.
   ```
   Target
    Thickness= 0.1 micrometer
    Radius= 30 mm
    Material= CD2
    Angle= 0 deg
    X= 0 mm
    Y= 0 mm
    Z= 0 mm
   SSSD
    THETA= 130 deg
    PHI= 0 deg
    R= 60 mm
    BETA= 0 0 0 deg
   ```
3. **An event file** (`-E`): a source (`Isotropic`, see `alpha.source`) or a beam plus a
   reaction (`Beam` and `TwoBodyReaction`, see `dp.reaction`; `CrossSectionPath= flat.txt CSR`
   takes the file from `$NPTOOL/Inputs/CrossSection`).
4. **A macro** (`-B`): `/run/beamOn 1000000`.
5. Run, with a seed, the output redirected to a file, and the exit status checked:
   ```bash
   npsimulation -D my.detector -E my.reaction -O run1 -B run.mac --random-seed 1 > run1.log 2>&1 \
     || { tail -30 run1.log; exit 1; }
   grep -E "Adding Detector|detectors found" run1.log   # every detector you defined, and the count
   ```
   `-O run1` writes `./out/run1.root`. An absolute path after `-O` does not work (the output
   path is always put in front).
6. Read the tree `SimulatedTree`; each detector is a branch of its data class:
   ```cpp
   // root -l -b -q 'count.C("out/run1.root", "run1")'      (ROOT_INCLUDE_PATH is set by env.sh)
   R__LOAD_LIBRARY(libNPSSSD)
   #include "TSSSDData.h"
   ...  t->SetBranchAddress("SSSD", &d);  ...  if (d->GetEnergyMult() > 0) ++hit;
   ```
   A missing branch means the detector was never built (trap 1).

Library use needs no simulation: `gSystem->Load("libNPPhysics")`, then for example
`NPL::EnergyLoss a("proton_Si.SRIM", "SRIM", 100); a.Slow(12., 300*NPUNITS::micrometer, 45*NPUNITS::deg)`
(see `eloss.C`), or `NPL::Reaction` for two-body kinematics.

## The silent traps (each runs, exits 0, and gives a plausible number)

1. **A block name directly above another block swallows it.** The parser starts a block at an
   unindented line and adds the next line to it without checking it, so two block names on
   consecutive lines merge and the second detector (or the target) is never built. NPTool's
   example `SSSD.detector` has `SSSDArray` over `SSSD` with a comment line between them, which
   is what saves it; one test run copied it without the comment and its SSSD vanished. A stray
   line of text without `%` does the same to the block below it. Related: a key line at
   column 0 (or indented with a tab) starts a block of its own and never reaches its block
   (NPTool's own `e611.detector` loses two keys this way), and a key line with a `%` after it
   is dropped whole. Check the log's `detectors found` count, or run `npcheck.py`.
2. **Repeated runs are the same run unless seeded differently.** Without `--random-seed` every
   run repeats the same events (two unseeded runs of 200000 alphas: 3658 hits each); give each
   run its own seed. (The unseeded run equals seed 1 for the isotropic source but not for the
   reaction generator, so do not rely on that either.)
3. **Outputs go to a shared directory, or nowhere.** See recipe steps 0 and 1: without
   `project.config` every output goes to `$NPTOOL/Outputs/Simulation`, overwriting runs of the
   same name; with one, every path comes from it (a missing `EnergyLoss` leaves the energy-loss
   tables unfound; `$NPTOOL` in it is not expanded); a missing output directory loses the run.
4. **An SSSD sits 1 mm beyond R.** `SSSD.cc` places the detector at R plus the unit axis vector
   (1 mm in Geant4 units): the silicon's front face is at R + 0.99 mm. For a 50 mm square at
   100 mm that changes the solid angle by 1.8%; the benchmark resolves it (5×10^6 alphas,
   about 6 standard errors). Other detectors have their own conventions: read their `.cc`
   before computing an acceptance.
5. **A detector signal is a digitised strip, not a crossing.** SSSD keeps a strip only if the
   energy deposited in it exceeds 100 keV, then smears it with a Gaussian of 43 keV sigma (101
   keV FWHM; the header comment's "150 keV" is wrong), so recorded energies can fall below
   100 keV. A particle depositing less is invisible.
6. **An SSSD writes every strip hit twice.** Its strip scorer stores each deposit once per strip
   side, including the "W side" of a detector that has none, and the readout writes both: a
   single alpha gives two entries in the same strip, each with its own smearing, and a particle
   crossing two strips gives three (one per strip, plus the shared "W side" sum). Count events with `GetEnergyMult() > 0`, never entries, and
   never sum energies over the entries of an event. Other detectors built on the same scorer may
   do the same: check the multiplicity first.
7. **The program aborts without a display, and a pipe hides it.** npsimulation links Geant4's
   Qt viewer; on Linux without a display it aborts unless `QT_QPA_PLATFORM=offscreen` (env.sh
   sets it). `npsimulation ... | tee log` then returns tee's status, so the abort reads as
   success: redirect to a file and check `$?`, or `set -o pipefail`.

Not traps, but worth knowing: the beam primary ends at the reaction vertex (a detector on the
downstream axis sees the products, not the beam), and `flat.txt` is only nearly isotropic (its
last bin reaches past 180 degrees).

## How to work

- Use the recipe and the files in `examples/bench/` as the starting point; change one thing at
  a time and check the log (`Adding Detector`, `Number of entries`) after each run.
- **Write the answer as soon as you have one within the requested uncertainty, then check it.**
  In the test, the runs that failed spent their steps exploring, not computing.
- Decide the event count from the requested statistical error first (binomial:
  `sqrt(p(1-p)/N)`), and quote the error with the number.

## Automatic check

```bash
python3 skills/nptool/scripts/npcheck.py path/to/work    # NPCHECK OK 0, or one WARN line per finding
```

Reads input files the way NPTool's parser does (a `%` anywhere makes the line a comment;
indentation is leading spaces; the line after a block name is taken unchecked) and flags what
that loses: `SWALLOWED_BLOCK` (a block name read as a line of the block above), `KEY_AS_BLOCK`
(a key line that starts a block of its own), `INLINE_COMMENT` (a key line with `%` after it).
`CRLF`: Windows line endings, from which NPTool builds no block at all.
In scripts: `NO_SEED` (no `--random-seed`, seed 0, one literal seed reused, or a literal seed
inside a loop), `TEE_MASK`
(`npsimulation` piped while pipefail is off). `PROJECT_PATHS`: a `project.config` missing a
path, or writing `$NPTOOL` in one. On the final files of the six test runs that used
npsimulation it finds nothing (commands were typed, not scripted, and the one swallowed block
had been rewritten by the end); on NPTool's own `Inputs/` it finds the two key lines of
`e611.detector` that start blocks of their own.

## Benchmark

`verify_nptool.sh` builds or finds the pinned NPTool, then in a fresh directory with its own
`project.config` and an explicit seed:

| Case | What | Reference | Pass |
|---|---|---|---|
| alpha | 5×10^6 alphas of 5.486 MeV, isotropic, from the origin; SSSD at THETA 0, R 100 mm | solid angle of the 50×50 mm silicon with its front face at 100.99 mm: 0.0183901 (the nominal 100 mm fails); mean deposit through 0.4 µm Al and 20 µm Si from NPTool's He4 SRIM tables: 3.4645 MeV; the generated particles read back from the tree | fraction within 4σ + 0.1%; every generated particle an alpha of 5.486 MeV; deposit per entry within 5%; 2 entries per hit (trap 6) |
| dp | 10^6 132Sn(d,p)133Sn(g.s.) at 1320 MeV on 0.1 µm CD2, protons isotropic in the CM; SSSD at 130°, R 60 mm | relativistic two-body kinematics integrated over the CM sphere (no NPTool): 0.0093896; and, for 50000 protons, the missing-mass excitation of 133Sn from the beam energy at the reaction and the proton's energy and angle | fraction within 4σ + 0.5%; beam at the reaction in [1310, 1320] MeV; missing-mass Ex within 5 keV of 0 on average, 20 keV at most |
| eloss | `NPL::EnergyLoss`, 12 MeV proton, 300 µm Si at 45° and 0° | step integration of the same SRIM table: 8.6539, 9.7251 MeV | within 0.2% |
| trap | 200000 alphas with `SSSDArray` directly above `SSSD`, and a control with a comment line between | the SSSD is not built in the first and is in the control | no SSSD branch; the control has hits |

The deposit comes out 2.8% above the SRIM value (Geant4's stopping powers are not SRIM's).
The hit count is taken twice, by a loop and by a tree selection, and the output file must be
newer than the run. The benchmark's own input files are pinned by their SHA-256 hashes and
NPTool's `Inputs/` must match the pinned commit: a source moved 4 mm, a beam of 1315 MeV, a
graphite foil or a detector one degree off each shift a result by less than the statistics
resolve, so the inputs are checked directly rather than through the result. The edge allowances come from matching generated rays to hits event by
event: one alpha ray of 92087 lands 0.04 µm inside the silicon edge without a hit; for (d,p),
9 of about 9500 move out and 11 in.
The references come from `scripts/reference.py`, standard library only; the kinematics
quadrature agrees with an independent 8×10^6-event Monte Carlo within 0.7σ and with an
independent face integral to 3e-5. The energy-loss case checks the calculation against the
table NPTool reads, not the table itself. These cases check the build, the geometry,
the event generators and the energy-loss tables; they say nothing about the physics of an
experiment.
