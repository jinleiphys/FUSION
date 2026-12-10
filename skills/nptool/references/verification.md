# nptool skill: verification record

## Where the content comes from

Test of 2026-12-01 to 12-08: DeepSeek V4.1 Flash (harness alias `deepseek-flash`, network
isolated; the served model revision is not recorded), offline, no documentation, no skill,
four NPTool tasks (NPTool at the pinned commit, built with ROOT 6.32 and Geant4 11.2), three
repetitions each, tolerances frozen before any run.

| Task | Result | What cost it |
|---|---|---|
| P1 Ex reconstruction from 132Sn(d,p) protons with NPTool's reaction classes | 3/3 | nothing |
| P2 residual energy of a 12 MeV proton through 300 um Si at 45 deg (NPL::EnergyLoss) | 3/3 | nothing |
| P3 hit fraction of an isotropic alpha source on one SSSD, with npsimulation | 1/3 | the runs spent their steps finding the input format, the output location (the shared `$NPTOOL/Outputs`), the Qt abort without a display, and the tree layout; P3_2 copied NPTool's example detector file without its comment lines and lost its SSSD; one failed run had already computed 18440 hits per million and never wrote it |
| P4 the same for 132Sn(d,p) on CD2 with an SSSD at 130 deg | 0/3 | the same exploration; P4_1 read source for all 40 steps |

The lesson drawn: NPTool needs a working recipe more than a trap list. Read by Claude, re-read
by Codex (scores reproduce).

## Eligibility

GPL-2.0, public at `gitlab.in2p3.fr/np/nptool` (the GitHub copy stopped in 2019), paper
J. Phys. G 43, 045113 (2016), doi:10.1088/0954-3899/43/4/045113 (CrossRef and Codex, 2026-12-09).
Builds on Apple Silicon with ROOT 6.32.16 and Geant4 11.2.2 from conda-forge (osx-arm64), with no
source change (below).

## The case collision, and two wrong turns on the way

The pinned commit holds `EventGeneratorAlphaPileUp.{cc,hh}` (built by CMake, working) and
`EventGeneratorAlphaPileup.{cc,hh}` (an unbuilt draft with two compile errors). On macOS's
case-insensitive filesystem the checkout keeps one file per name and left the draft where the
build expects the working file. Seeing that file fail to compile, a first installer renamed the
references to the draft, and a second left the generator out of the build, reasoning that
upstream had never compiled it. Codex found the two distinct blobs with `git ls-tree`; the
working generator turned a forward pile-up deck from 0/10 to 10/10 hit events. The installer
now changes no source: it writes the working blobs back on a case-insensitive filesystem and
checks their hashes; on Linux there is nothing to do. The 2026-11-30 note that HEAD "does not
build as cloned" was this collision, not a defect of the code.

## The references (no NPTool involved)

- alpha: a point source on the axis of a square of half side a at distance d hits it with
  probability atan(a²/(d√(d²+2a²)))/π. SSSD geometry from `SSSD.hh`/`SSSD.cc`: silicon 50 × 50 mm,
  20 µm thick, centred in its frame, the frame at R plus the unit axis vector (1 mm). Front face
  at 100.99 mm: 0.0183901 (Codex, independent face integration: 0.01839012958); at the nominal
  100 mm: 0.0187349. Mean deposit through 0.4 µm Al and 20 µm Si, from NPTool's `He4_Al.SRIM`
  and `He4_Si.SRIM`, averaged over the face with the solid-angle weight: 3.46452 MeV (Codex:
  3.464575).
- dp: relativistic two-body kinematics of 132Sn(d,p)133Sn(g.s.) at 1320 MeV (AME2020 masses),
  isotropic in the CM, integrated over the CM sphere on a 4000 × 720 midpoint grid: 0.0093896
  (8000 × 1440: 0.0093920; an independent 8×10^6-event Monte Carlo 0.0093655 ± 0.0000341; Codex's
  lab-face integral 0.00939215). Closure: for each of 50000 simulated protons, the missing-mass
  Ex of 133Sn from the recorded beam energy at the reaction and the proton's lab energy and angle.
- eloss: RK2 integration in path length of NPTool's `proton_Si.SRIM` (electronic plus nuclear
  stopping, keV/µm, log-log interpolation): 8.65390 MeV at 45 deg, 9.72511 at 0 (Codex:
  8.65390020, 9.72511171). This checks NPTool's calculation against the table it reads, not the
  table: scaling both stopping columns by 1.25 moves both together.

## Benchmark runs, 2026-12-09 (final harness, seed 12345)

| Machine | alpha, 5×10^6 | dp, 10^6 | eloss 45° / 0° | trap | Result |
|---|---|---|---|---|---|
| macOS Apple Silicon, micromamba, conda-forge clang | 92086 (0.018417, +0.45σ; −5.3σ from 100 mm); deposit 3.5604 MeV (+2.8%) | 9512 (+1.27σ); beam 1317.56 to 1320.00 MeV; Ex −0.121 keV (max 0.121) | 8.65861 (+0.054%) / 9.72707 (+0.020%) | no SSSD branch; control 3690 hits | VERIFY OK, 7.5 min |
| Linux x86-64 (helium5), conda 25.9 with libmamba, built from a bare copy of the pinned commit | 92088 (+0.46σ; −5.3σ); deposit 3.5604 MeV | 9512, identical | identical | identical | VERIFY OK, 5.6 min |

The two platforms give the same (d,p) count and closure, and alpha counts two events apart out
of 5×10^6. Earlier runs with the test's build of the same commit (seed 1: alpha 0.018171,
−1.6σ, dp 0.009170, −2.3σ; seed 2: dp 0.009472, +0.85σ; 5×10^6 alphas seed 11: 0.0183504) put
the lows down to chance (the "seed 1" dp run was in fact unseeded; seed 1 gives 9371). Before
smearing, the strip deposits of the reaction protons span 18 to 688 keV; 3 of 9515 fall below
the 100 keV threshold (Codex).

Edge allowances (Codex, matching generated rays to digitised hits event by event): one alpha
ray of 92087 hit the silicon 0.04 µm inside its edge and gave no signal; for (d,p) 9 move out
and 11 in, about 0.2%. With the 4σ term, a true face at 100.00 mm would still pass with about 8%
probability at 5×10^6 events (and almost always at 2×10^5): the alpha case resolves the offset,
it does not exclude it with certainty.

## The traps, each checked

| Trap | Evidence |
|---|---|
| a block name directly above another swallows it | `NPInputParser.cxx` `ReadFile` adds the line after a block header unchecked. `SSSDArray` over `SSSD`: no "Adding Detector SSSD", exit 0, no SSSD branch, while the control with a comment line between gives 3690 hits (verifier, both platforms). Over `Target`: "No target found". NPTool's example has the comment line and is fine; P3_2 copied it without. |
| key lines lost | `GetLevel` counts spaces only; `IsNotComment` drops any line holding `%`. Two keys of the shipped `e611.detector` start blocks of their own (Codex's parser trace and `npcheck.py`). |
| repeated runs | two unseeded runs of 200000 alphas: 3658 and 3658; seed 1: 3658, seed 2: 3640. For the reaction generator the unseeded runs repeat each other but differ from seed 1 (Codex). |
| outputs | `NPOptionManager.cxx`: without `project.config` every path is `$NPTOOL/...`; with it, each path only from the file. A missing output directory: npsimulation runs, exits 0, writes nothing (Codex). |
| SSSD 1 mm beyond R | `SSSD.cc`: `Det_pos = Det_w + CT` after `Det_w = Det_w.unit()`; the benchmark at 5×10^6 alphas: +0.45σ at 100.99 mm, −5.3σ at 100 mm |
| threshold and smearing | `SSSD.hh`: 100 keV threshold on the deposit, then a Gaussian of `ResoEnergy` = 0.043 MeV sigma (101 keV FWHM; the header comment says 150). Recorded proton entries 79.6 to 777 keV (Codex). |
| every strip hit written twice | `SiliconScorers.cc` stores a deposit under the length strip and again under the "W side"; `SSSD.cc` writes every map entry. 2.000 entries per hit in the benchmark; a particle crossing two strips gives three, one per strip plus the shared W-side sum (Codex, 4193 of 10000 alphas aimed at a strip boundary). |
| Qt abort, masked by a pipe | P3_1's transcript (Linux); macOS batch runs also succeeded without the variable (Codex). `env.sh` sets `QT_QPA_PLATFORM=offscreen`. |

Withdrawn after Codex: "the beam is transported, so a detector on the beam axis fires every
event" (from the test notes). The primary ends at the reaction vertex: 39 of 10000 events hit a
downstream on-axis SSSD.

## The static check

`npcheck.py --selftest`: 31 cases. It now reads input files with NPTool's own rules (whole-line
`%` comments, spaces-only indentation, the unchecked line after a header); the first version
used its own rules and both missed cases and flagged a valid first key line. On the final files
of the six npsimulation test runs it finds nothing; on NPTool's own `Inputs/` it finds the two
key lines of `e611.detector`. It caught a stray, `%`-less comment fragment in this skill's own
trap deck, which had been swallowing that deck's Target block.

## Guards shown to fire

`references/replay.sh` breaks each guard on a scratch copy, states the expected verdict AND a
fragment of the reason, and exits 1 if a case fails for another reason or an edit did not apply.
macOS and Linux, 2026-12-09: "replay: 0 unexpected".

| Change | Reason seen |
|---|---|
| alpha reference for a 48 mm square | `[frac]` 0.018450 vs 0.017024 |
| alpha source at 3.55 MeV (Codex: passed before) | `[source]` alpha of 3.55 MeV |
| alpha source emits protons | `[source]`, `[deposit]` 0.2627 MeV per entry |
| dp detector at 120 deg | `[frac]` 0.012745 vs 0.009390 |
| dp beam at 1200 MeV (Codex: passed before) | `[beam]` 1198.14 to 1200 MeV |
| dp residual excited to 0.2 MeV (Codex: passed before) | `[products]` Sn133[200.000] among the generated particles (the name check fires before the closure is computed; the closure gate, which caught this as Ex 199.88 keV before the name check existed, keeps its own self-test case) |
| count loop reading half the events twice (Codex: passed before) | `[hits]` 3612 by the loop, 3690 by the selection |
| trap deck repaired, or its detector misspelled (Codex: credited to the trap before) | the deck no longer has the stacked names; with stacked names, `[control]` would tell another cause apart |
| project.config without EnergyLoss | eloss.C failed |
| reference prints, then exits 19 (Codex: passed before) | reference.py alpha failed |
| fraction, double-entry or trap-control gate disabled alone (Codex: the double-entry one passed before) | check_np.py --selftest |
| check_np.py or npcheck.py emptied | no "OK n/n" line |
| reference without the 1 mm offset, 5×10^6 alphas | `[frac]` 0.018418 vs 0.018735 |
| nothing changed | VERIFY OK |

## Codex adversarial pass, 2026-12-09 (on commit 872f04beae)

Two blockers and ten further defects, all addressed:

1. Blocker: the installer removed a working generator (the case collision above). No source
   change now.
2. Blocker: the recipe did not create the output directory, without which npsimulation exits 0
   and writes nothing. Added to the recipe and the trap list.
3. The deposit gate could not identify the source energy (3.55 MeV alphas stop in the silicon
   with nearly the same mean deposit). The generated particles are now read back from the tree.
4. A wrong geometry, a wrong reaction and a detector missing for another reason all passed
   (acceptance windows of ±3.4% and ±4.6%). Now 5×10^6 alphas with a 0.1% edge allowance (the
   1 mm offset fails), the beam energy and an event-by-event missing-mass closure for (d,p), and
   a control deck for the trap.
5. Wrong claims: the smearing (43 keV sigma, after the threshold), the beam transport
   (withdrawn), "every hit twice" (four for two strips), `THETA` in rad. Corrected.
6. The flat cross section is only nearly isotropic; default-seed equivalence depends on the
   generator. Stated.
7. A failing reference, corrupted tables and malformed reference records passed. Reference
   exit status and one-line output are checked, reference records are parsed as strictly as the
   simulation records; the table limit is stated.
8. A broken counting loop and replayed files passed. Hits are counted twice by different
   routes; the output must be newer than the run; npsimulation must be a compiled executable.
9. The double-entry gate had no self-test case of its own; the replay accepted any failure.
   Each gate now has one (20 cases), and the replay asserts the reason.
10. npcheck used its own reading of the input format. It now follows the parser's.
11. Installer: readiness accepted a failing simulator, a missing plugin, a failed hook and a
    core library as a detector name; a partial create blocked the retry; a failed validation
    left a success stamp; a symlinked marker let `--force` delete; staged edits survived the
    reset. All fixed: every validation by exit status, detector names checked against both
    source halves, markers beside the directories as regular files written first, the stamp
    written last, the reset by file hash.
12. The record's placeholders and the deposit excess (2.80%). Filled and corrected above.

## Codex adversarial pass 2, 2026-12-09 (on commit 87557456be)

Both first-pass blockers confirmed fixed (the working generator builds on macOS: 10/10 hits on a
forward pile-up deck; without `out/` npsimulation exits 0 and writes nothing). Codex reproduced
the default counts and every reference independently. One blocker and nine further defects:

1. Blocker: a source moved 4 mm, a 1315 MeV beam, a graphite foil (NPTool takes the reaction
   partner from the reaction file, so a deuteron reaction still closes in carbon), a detector at
   129 deg: each passed. Statistics cannot resolve them, so the benchmark's input files are now
   pinned by SHA-256 and NPTool's `Inputs/` must equal the pinned commit (which also covers the
   scaled-SRIM attack).
2. The closure used the first 50000 protons; a run whose later events had another excitation
   passed. Protons are now sampled evenly over the run; particles come from both condition
   branches and the reaction run must produce exactly 132Sn, 133Sn and protons.
3. Two strips give three entries, not four. Corrected.
4. The recipe's two-argument `count.C` call failed. The dump argument now has a default.
5. A zero-byte plugin passed; a failed validation kept the success stamp; an edit to another
   source file was compiled in. The plugin must be non-empty, a failed validation removes the
   stamp, and every tracked file must equal the pinned commit (only the draft's two colliding
   paths are exempt); a tampered `EventGeneratorIsotropic.cc` was reset and rebuilt.
6. A 100-event trap run passed on one control hit; 16 of 33 single conditions had no self-test
   case; the replay accepted a reason from the wrong case. Both decks need 200000 events and
   the control 1000 hits; 9 more self-test cases (29); replay reasons carry the mode.
7. npcheck missed CRLF files (NPTool builds no block from them), a two-word swallowed header,
   empty project paths, quoted and in-loop literal seeds, and flagged lowercase keys NPTool
   accepts. Fixed with fixtures (31).
8. The executable and freshness checks establish limited provenance (a linked parent directory,
   a fresh copy of old bytes). Stated, not fixed.
9. Edge, seed and threshold statements: corrected above.
10. Nits: micromamba 2.10.0, and the 48 s was a dry solve; "1.5 GB" is the checkout (the pack
    is 481 MB); `ex_rms_kev` is a centred standard deviation. Corrected below.

Not done: a third Codex pass. These fixes are Claude's, replayed on both platforms.

## Install notes

- The classic conda solver (conda 23.1 here) had not solved this environment after 40 minutes;
  a micromamba 2.10.0 dry solve took 48 seconds, conda 25.9 with libmamba (helium5) in about 5 minutes
  including the download. The installer prefers micromamba, then mamba, then conda, and warns
  only when conda uses the classic solver.
- helium5 cannot reach `gitlab.in2p3.fr` (connection timed out). `NPTOOL_REPO` points the
  installer at another copy; the commit is still checked by its hash.
- The fetch of the pinned commit took 8 minutes from macOS; the checkout is about 1.5 GB on
  disk, its git pack 481 MB.
