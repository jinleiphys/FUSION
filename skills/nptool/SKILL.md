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
skills/nptool/scripts/verify_nptool.sh                     # VERIFY OK ... (about 6 min)
```

Everything goes under `~/.cache/fusion/nptool`: a conda-forge environment (ROOT 6.32,
Geant4 11.2: NPTool's dictionaries do not build with ROOT 6.40), and the NPTool tree at the
pinned commit, built in place. It needs conda, mamba or micromamba; prefer mamba or micromamba
(Miniforge ships mamba): an old conda with the classic solver took over 40 minutes on this
environment without finishing, micromamba solved it in 48 seconds. Only the detectors in
`NPTOOL_DETLIST` are built (default `SSSD`); for others, for example
`NPTOOL_DETLIST="SSSD MUST2 AnnularS1" install_nptool.sh --rebuild`.

The one source patch: at the pinned commit the alpha pile-up event generator does not
compile. Its build entry names a file that does not exist (`...AlphaPileUp.cc`; the file is
`...AlphaPileup.cc`), and the file itself has two compile errors (a `GetDouble` call without
its unit argument, and `theta` defined twice, once in degrees and once in radians), so upstream
has never compiled it. Fixing it would mean guessing its physics, so the installer leaves that
one generator out of the build (its build entry, its `#include`, its block in
`PrimaryGeneratorAction.cc`) and changes nothing else; an `AlphaPileUp` block in an event file
is therefore ignored.

## The recipe

Work in a directory of your own, with these files (`examples/bench/` has complete ones):

1. **`project.config`**, so the output lands here and not in the shared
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
   in column 0, every key line is indented, `%` starts a comment.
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
   grep "Adding Detector" run1.log          # every detector you defined must appear here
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
   is what saves it; one test run copied it without the comment and its SSSD vanished. An
   unindented key line (`A= ...`) is read as a block start the same way (NPTool's own
   `e611.detector` has four). Check that `Adding Detector <name>` appears in the log for each
   detector, or run `npcheck.py`.
2. **Every run is the same run unless seeded.** Without `--random-seed`, npsimulation uses the
   same default seed: two runs of 200000 alphas gave 3658 hits each (seed 2 gave 3640).
   Pooling unseeded runs counts one run several times. Give each run its own seed.
3. **Outputs go to a shared directory, and a partial `project.config` loses paths.** See
   recipe step 1. Without `project.config` every output goes to `$NPTOOL/Outputs/Simulation`,
   overwriting runs of the same name; with one that lacks `EnergyLoss`, energy-loss tables are
   not found.
4. **An SSSD sits 1 mm beyond R.** `SSSD.cc` places the detector at R plus the unit axis vector
   (1 mm in Geant4 units): the silicon's front face is at R + 0.99 mm. For a 50 mm square at
   100 mm that changes the solid angle by 1.8%, 2.6 standard errors at the benchmark's 10^6
   events (0.0183504 measured at 5×10^6, against 0.0183901 at 100.99 mm and 0.0187349 at 100).
   Other detectors have their own conventions: read their `.cc` before computing an acceptance.
5. **A detector signal is a digitised hit, not a crossing.** SSSD keeps a strip only above
   100 keV deposited and smears it by 150 keV FWHM (`SSSD.hh`). A particle depositing less is
   invisible; compare acceptances only where deposits are well above the threshold.
6. **The program aborts without a display, and a pipe hides it.** npsimulation links Geant4's
   Qt viewer; with no display it aborts unless `QT_QPA_PLATFORM=offscreen` (env.sh sets it).
   `npsimulation ... | tee log` then returns tee's status, so the abort reads as success:
   redirect to a file and check `$?`, or `set -o pipefail`.
7. **An SSSD writes every hit twice.** Its strip scorer stores each deposit once per strip
   side, including the "W side" of a detector that has none, and the readout writes both: a
   single alpha gives two entries in the same strip, each with its own smearing. Count events
   with `GetEnergyMult() > 0`, never entries, and never sum energies over the entries of an
   event (that doubles them). Seen in every hit of the benchmark (entries per hit: 2.000).
   Other detectors built on the same scorer may do the same: check the multiplicity first.
8. **The beam is transported too.** In a reaction run the beam particle travels through the
   world; a detector on the beam axis is hit every event.
9. **An `AlphaPileUp` block does nothing** in this build (the generator is left out, see Setup).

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

Scans NPTool input files, shell scripts and ROOT macros. `STACKED_HEADER`: two unindented
lines in a row in an input file (trap 1). `NO_SEED`: `npsimulation` without `--random-seed`.
`TEE_MASK`: `npsimulation` piped without `pipefail`. `PROJECT_PATHS`: a `project.config`
missing one of the output and energy-loss paths. On the final files of the six test runs that
used npsimulation it finds nothing (those runs typed their commands rather than scripting
them, and the one stacked block had been rewritten by the end); on NPTool's own `Inputs/` it
finds the four unindented key lines of `e611.detector`.

## Benchmark

`verify_nptool.sh` builds or finds the pinned NPTool, then in a fresh directory with its own
`project.config` and an explicit seed:

| Case | What | Reference | Pass |
|---|---|---|---|
| alpha | 10^6 alphas of 5.486 MeV, isotropic, from the origin; SSSD at THETA 0, R 100 mm | solid angle of the 50×50 mm silicon with its front face at 100.99 mm: 0.0183901; mean deposit through 0.4 µm Al and 20 µm Si from NPTool's He4 SRIM tables: 3.4645 MeV | fraction within 4σ + 0.5%; deposit per entry within 5%; 2 entries per hit (trap 7) |
| dp | 10^6 132Sn(d,p)133Sn(g.s.) at 1320 MeV on 0.1 µm CD2, protons isotropic in the CM; SSSD at 130°, R 60 mm | relativistic two-body kinematics integrated over the CM sphere (no NPTool): 0.0093896 | within 4σ + 0.5% |
| eloss | `NPL::EnergyLoss`, 12 MeV proton, 300 µm Si at 45° and 0° | step integration of the same SRIM table: 8.6539, 9.7251 MeV | within 0.2% |
| trap | the alpha case with `SSSDArray` directly above `SSSD` | the SSSD is not built | no SSSD branch, exit 0 |

The deposit comes out 2.7% above the SRIM value (Geant4's stopping powers are not SRIM's); it
is what catches a wrong particle or energy, which the hit fraction alone cannot. The 0.5%
allowance covers what the references leave out (particles scattering in or out at the
silicon edges, the 0.4 µm aluminium layer). The references come from `scripts/reference.py`,
which uses only the Python standard library; the kinematics quadrature agrees with an
independent 8×10^6-event Monte Carlo within 0.7σ. These cases check the build, the geometry,
the event generators and the energy-loss tables; they say nothing about the physics of an
experiment.
