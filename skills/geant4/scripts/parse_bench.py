#!/usr/bin/env python3
"""Parse one G4BENCH record from stdin and check it against the request.

    parse_bench.py MODE NEV SEED THRESHOLD G4VERSION_NUMBER
        -> prints "nev reacted cascade effective_threshold_years", exit 0
Any missing, repeated, extra or mismatched field, or any token that is not key=value,
exits non-zero with the reason on stderr.
"""
import sys

mode, nev, seed, thr, want = sys.argv[1:6]
tok = sys.stdin.read().split()
if not tok or tok[0] != "G4BENCH":
    sys.exit("record does not start with G4BENCH")
need = ["mode", "g4version", "nev", "seed", "threshold_years", "effective_threshold_years",
        "reacted", "cascade"]
kv = {}
for t in tok[1:]:
    k, eq, v = t.partition("=")
    if not eq or not k or not v:
        sys.exit(f"token '{t}' is not key=value")
    if k in kv:
        sys.exit(f"field {k} given twice")
    kv[k] = v
if sorted(kv) != sorted(need):
    sys.exit(f"fields {sorted(kv)} != {sorted(need)}")
if kv["mode"] != mode:
    sys.exit(f"mode {kv['mode']} != {mode}")
if kv["g4version"] != want:
    sys.exit(f"executable built against Geant4 {kv['g4version']}, expected {want}")
for k, v in (("nev", nev), ("seed", seed)):
    if not kv[k].isdigit() or int(kv[k]) != int(v):
        sys.exit(f"{k}={kv[k]}, asked {v}")
try:
    if float(kv["threshold_years"]) != float(thr):
        sys.exit(f"threshold {kv['threshold_years']} != {thr}")
    eff = float(kv["effective_threshold_years"])
except ValueError:
    sys.exit("threshold fields are not numbers")
for k in ("reacted", "cascade"):
    if not kv[k].isdigit() or int(kv[k]) > int(nev):
        sys.exit(f"{k}={kv[k]} is not an integer in [0, nev]")
print(int(nev), int(kv["reacted"]), int(kv["cascade"]), repr(eff))
