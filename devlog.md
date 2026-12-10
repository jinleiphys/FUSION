# FUSION devlog

Append-only, reverse-chronological. Log direction changes and dead-ends, not every failed run.
Full-length versions of consolidated entries live in `devlog-archive.md` (not auto-imported).

**Keep this file under 100 lines.** CLAUDE.md imports it with `@devlog.md`, so
every line is loaded into every session in this project. When it grows past
that, move the oldest entries to `devlog-archive.md` in full, cutting at an
entry boundary, and consolidate what stays. `scripts/hooks/pre-commit` enforces
this; install it with `ln -sf ../../scripts/hooks/pre-commit .git/hooks/`.

## 2026-12-09: NPTool skill shipped; a replay goes stale when the code it breaks is fixed

**`skills/nptool/`, tier 2, plugin 0.7.0**, pinned at 867807d with ROOT 6.32.16
and Geant4 11.2.2 (conda-forge), no source change on macOS/ARM or Linux/x86-64.
It leads with a working recipe (the model test: npsimulation tasks 1/6, library
tasks 6/6), then the traps and `npcheck.py`. Anchors: alpha hit fraction vs an
analytic solid angle (0.018418 vs 0.018390 at 5e6 events, which resolves the
1 mm SSSD offset), (d,p) acceptance vs a kinematics quadrature plus missing-mass
closure, energy loss vs the SRIM table, the stacked-block trap with a control.
Two Codex passes (2+10, 1+9). **The final replay then showed 2 unexpected on
both platforms, both in the replay itself:** the second-pass fix changed a gate
line (`hits == 0` to `< 1000`) that the replay disabled by exact text, and
added a particle-name gate that now fires before the closure gate the replay
expected. The exact-once edit and the asserted reason are what caught it; a
replay accepting any failure would have stayed green. **After fixing a gate,
rerun the replay before reading it as evidence;** an end-to-end case names the
first gate to fire, and isolation of the later ones belongs to the self-test.

## 2026-12-09: ROOT skill shipped; two Codex passes on a harness that must prove its guards

**`skills/root/`, tier 2, plugin 0.6.0.** Two traps only (NLL at Minuit's
default level, weighted efficiency without the pass/fail correlation),
`rootcheck.py`, installer. Anchors: lifetime fit vs mean/sqrt(N) (4.3e-5),
efficiency vs the generator's analytic SD and 4000 toys. **Both Codex passes
found blockers in the harness, not the physics:** pass 1, the efficiency gate
compared two numbers from one program (unit weights passed); pass 2, the
replay said "0 unexpected" with single gates disabled, because no case
depended on one guard alone. **Rule now in both scripts: every gate gets a
self-test case that trips it alone, every fix-based good fixture must flip
when fix recognition is off, and the verifier needs each self-test's own
"OK n/n" line** (an emptied checker exits 0 too). A default-seed record
identical on both platforms serves as a 1e-9 regression pin.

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
