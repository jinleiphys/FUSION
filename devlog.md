# FUSION devlog

Append-only, reverse-chronological. Log direction changes and dead-ends, not every failed run.
Full-length versions of consolidated entries live in `devlog-archive.md` (not auto-imported).

**Keep this file under 100 lines.** CLAUDE.md imports it with `@devlog.md`, so
every line is loaded into every session in this project. When it grows past
that, move the oldest entries to `devlog-archive.md` in full, cutting at an
entry boundary, and consolidate what stays. `scripts/hooks/pre-commit` enforces
this; install it with `ln -sf ../../scripts/hooks/pre-commit .git/hooks/`.

## 2026-12-09: Geant4 skill shipped: traps, a static check, an analytic anchor

**`skills/geant4/`, tier 2, plugin 0.5.0.** Built in the minimal form the
experimental test supported: no API text, the four silent traps it hit, working
habits, `g4check.py` (static scan for the decay threshold and nCapture
traps), an installer (PATH >= 11.2, else private conda-forge 11.4.3). Anchor:
thermal 3He(n,p) fraction against 1 - exp(-n sigma L) with the published 5333 b
(0.65531 macOS, 0.65533 Linux vs 0.65633); 60Co with the threshold read back
from the process (1 y: 0/200; raised: 200/200 with the 1173+1332 cascade).
**Two Codex passes, 11 + 10 defects.** The second found the first's fixes
still false-green twice (a broken co60 control reported as "default changed";
README-only level data passed). **Calibrate a checker on real code, not
fixtures alone:** a 1e30 y bar passed every fixture and flagged two correct
test runs (1e6 and 1e9 y for 60Co); the bar is now 1e6 y, 1e12 y for primordial
sources. **A data-swap replay must survive activation:** conda hooks reset
`G4*DATA`, so an override exported before `env.sh` silently tests nothing.

## 2026-12-08: experimental-side test read: the failures are process, the silent traps are few

36 runs (DeepSeek V4.1-Flash, offline, no skill, tolerances frozen first):
ROOT 11/12, Geant4 7/12, NPTool 7/12. **Only one wrong number was submitted**
(R3_1: weighted-efficiency error as sqrt(sum_pass w^2)/sum w, 0.0118 vs
0.0068, dropping the pass/total correlation). **Of the 10 runs that failed at
the 40-call limit, 5 already held a passing number** (G3_1, G3_2, G4_1, G4_2,
P3_2) and never wrote result.json: they kept cross-checking gaps inside
tolerance. P4 0/3 is exploring, not traps (P4_1 read source for 40 calls).
Compiler and runtime errors were always recovered. **Silent classes that
cost or nearly cost results:** Geant4, Co60 sits undecayed below the default
1 y long-decay threshold (3/3, no warning), 3He(n,p) is HP inelastic not
nCapture (2/3), G4 internal units fed to SI formulas; ROOT, the weighted
efficiency error (3/3 wrote it down), Minuit error level 1 for an NLL;
NPTool, the SSSDArray drop (1/3, caught), and plumbing (Qt needs
QT_QPA_PLATFORM=offscreen, `| tee` masks the abort, ROOT_INCLUDE_PATH for
TSSSDData, outputs go to the shared $NPTOOL/Outputs). **Decision rule
outcome: the middle branch for all three**, a short trap list plus automatic
checks for those classes only, no full handbook. Single-model read (Claude).

## 2026-10-29: the Studio's working tree was two months stale under a current HEAD

HEAD had been mixed-reset to origin/main, but Nextcloud never delivered the
files: 22 tracked files matched old committed blobs, 32 were missing, and the
YAHFC session read the OLD CLAUDE.md unnoticed. Four files held real local
work. Fix: `git hash-object` each modified file against `git rev-list --all
--objects` (found = stale, restore from HEAD; not found = local, merge by hand).
**After `reset origin/main`, check that the files moved too.**

## 2026-10-28: YAHFC feasibility; why -Ofast and -O0 disagree; a patch tested and declined

**Eligible, builds, no shipped reference output (tier 2 unless an anchor is found).**
User ruling: technical report LLNL-TR-824700 (DOE CODE DOI 10.11578/dc.20211209.1)
counts as the paper; MIT in README prose. YAHFC and Frescox (LLNL fork, GPL-2.0,
run as bare `frescox` from PATH, no version or exit check) build unpatched on
Apple Silicon. `ran_seed N` makes runs bit-reproducible (default: clock). Existing
`.tcoef` in the run dir are silently reused. `Data/Trans-coeff/CC-DWBA/` ships 25
FRESCO `.tcoef` usable to check Frescox.

**-Ofast vs -O0 (45 of 87 files) has three causes, none physics.** (i)
`Exit_Channel%num_particles` is never zeroed (`decay-chain.f90:503`, heap from
`allocate` at :287); it toggles one header line in 6 (n,g) files at -O2, and
`-finit-integer` cannot see an allocated component. (ii) Fast-math, up to 15
printed units, enters via `KE_com = sqrt(M**2+2*mT*E) - M` (`YAHFC-Master.f90:5947`),
which cancels catastrophically (M ~ 85 GeV; rel error 7e-7 on the grid, stable
form 3e-16); forcing the O0 grid removes it. (iii) FMA: object-swap bisection
puts all 21 numeric O2 files in `print_channels.o`, `print_elastic.o` (exact
zeros become 2^-54 ~ 1e-17) and `eig_eis.o` (Gauss nodes one ulp, 6e-12 abs).
An `fmadd` in KE_com moves the grid but does not reach the library.

**Patch tested, then NOT adopted** (user: 1e-7 is invisible in nuclear physics;
see Key decisions 2026-10-28). Zeroing `num_particles`, stable KE_com/KE_lab
and `cc_file` 132 to 256 made -O2 = -Ofast byte for byte and lifted the path
limit, moving 31 files by <= 2e-7 with events and sigma unchanged. The skill
ships upstream source; an install guard handles the path limit instead.
**Physics anchor found:** LLNL's tuned `YAHFC-Examples/U235` deck gives
235U(n,f) within 4% of EXFOR 10950/14016 at 0.46, 0.97, 4.95, 14.0 MeV
(numbers in `skills/yahfc/references/verification.md`). **Trap:** stdout
carries NUL bytes, so a plain grep treats it as binary; always `grep -a`.
