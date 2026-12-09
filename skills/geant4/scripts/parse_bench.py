#!/usr/bin/env python3
"""Parse one G4BENCH record from stdin and check it against the request.

    parse_bench.py MODE NEV SEED THRESHOLD G4VERSION_NUMBER   -> prints "nev reacted", exit 0
Any missing, extra or mismatched field exits non-zero with the reason on stderr.
"""
import sys

mode, nev, seed, thr, want = sys.argv[1:6]
kv = dict(t.split("=", 1) for t in sys.stdin.read().split()[1:] if "=" in t)
need = {"mode", "g4version", "nev", "seed", "threshold_years", "reacted"}
if set(kv) != need:
    sys.exit(f"fields {sorted(kv)} != {sorted(need)}")
got_mode, got_ver, got_thr, r = kv["mode"], kv["g4version"], kv["threshold_years"], kv["reacted"]
if got_mode != mode:
    sys.exit(f"mode {got_mode} != {mode}")
if got_ver != want:
    sys.exit(f"executable built against Geant4 {got_ver}, expected {want}")
for k, v in (("nev", nev), ("seed", seed)):
    if not kv[k].isdigit() or int(kv[k]) != int(v):
        sys.exit(f"{k}={kv[k]}, asked {v}")
try:
    if float(got_thr) != float(thr):
        sys.exit(f"threshold {got_thr} != {thr}")
except ValueError:
    sys.exit(f"threshold {got_thr} is not a number")
if not r.isdigit() or int(r) > int(nev):
    sys.exit(f"reacted={r} is not an integer in [0, nev]")
print(int(nev), int(r))
