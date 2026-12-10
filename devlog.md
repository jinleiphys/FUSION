# FUSION devlog

Append-only, reverse-chronological. Log direction changes and dead-ends, not every failed run.
Full-length versions of consolidated entries live in `devlog-archive.md` (not auto-imported).

**Keep this file under 100 lines.** CLAUDE.md imports it with `@devlog.md`, so
every line is loaded into every session in this project. When it grows past
that, move the oldest entries to `devlog-archive.md` in full, cutting at an
entry boundary, and consolidate what stays. `scripts/hooks/pre-commit` enforces
this; install it with `ln -sf ../../scripts/hooks/pre-commit .git/hooks/`.

## 2026-12-10: first incremental knowledge-base update; two scripts could not survive one

**63,057 paper pages (+1,998), 862,968 citation links, 250,609 typed
relations**, published to `kb`. The increment had never been run (TODO since
July), and it found what a from-scratch build hides. `digest_paper.py` joined
on an UNINDEXED full-text column, a scan of 5.8 GB per paper (now a rowid
lookup with the id checked). `kb_relations.py` searched the whole source with a
lazy sentence pattern per cited author: quadratic on text without full stops,
and under a thread pool one such paper holds the interpreter lock, so 1,950
papers finished none in 17 min (now a window around each surname hit).
`build_wiki_layers.py` discarded every Landscape section on regeneration, and
had never tagged the 17,570 old-style-id pages (stem vs id). The local
`kb-wiki/.gitignore` was missing, which would have published the INSPIRE table
and the logs. **Recipe that keeps old edges untouched:** append ids to the
paper list; classify; layers; `kb_citegraph --out tmp` and take only edges
touching new papers; INSPIRE backfill on the new ids, resolve records,
`--merge`; `inject_citations`; `kb_relations full`, then `--edges` (with a
header line) for old-to-new edges; recheck-contrasts, `--apply`, drop
`background` rows; inject; `publish_kb.sh`. Cost: 33M tokens in, 3.5M out.
Single-model run, no Codex pass.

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
