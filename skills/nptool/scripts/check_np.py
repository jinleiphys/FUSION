#!/usr/bin/env python3
"""Compare one NPBENCH record (stdin) with its REF record (argument) and apply the gate.

    check_np.py alpha NEV "REF ..."     hit fraction vs the analytic solid angle
    check_np.py dp NEV "REF ..."        hit fraction vs the kinematics quadrature
    check_np.py eloss 0 "REF ..."       residual energies vs the SRIM-table integration
Exit 0, a summary on stderr and exactly "GATE PASS <mode>" on stdout if the gate passes;
otherwise exit 1 with the reason. A missing, repeated or extra field, a token that is not
key=value, or a non-finite number is rejected.

Gates. Simulation cases: |f - ref| <= 4 sigma + 0.005 ref, sigma = sqrt(ref (1 - ref) / NEV);
the 0.5% allowance covers what the reference leaves out (alphas or protons scattering in or
out at the silicon edges, the 0.4 um aluminium layer). eloss: within 0.2% at both angles.
"""
import math
import sys

mode, nev, ref = sys.argv[1], int(sys.argv[2]), sys.argv[3]
WANT = {"alpha": ["mode", "events", "hits", "branch"], "dp": ["mode", "events", "hits", "branch"],
        "eloss": ["mode", "e45", "e0"]}[mode]


def die(msg):
    sys.exit(f"check_np {mode}: {msg}")


def parse(text, head, want):
    tok = text.split()
    if not tok or tok[0] != head:
        die(f"record does not start with {head}")
    kv = {}
    for t in tok[1:]:
        k, eq, v = t.partition("=")
        if not eq or not k or not v:
            die(f"token '{t}' is not key=value")
        if k in kv:
            die(f"field {k} given twice")
        kv[k] = v
    if want is not None and sorted(kv) != sorted(want):
        die(f"fields {sorted(kv)} != {sorted(want)}")
    if kv.get("mode") != mode:
        die(f"mode {kv.get('mode')} != {mode}")
    return kv


def num(kv, k, integer=False):
    v = kv[k]
    if integer:
        if not v.isdigit():
            die(f"{k}={v} is not a non-negative integer")
        return int(v)
    try:
        x = float(v)
    except ValueError:
        die(f"{k}={v} is not a number")
    if not math.isfinite(x):
        die(f"{k}={v} is not finite")
    return x


rec = parse(sys.stdin.read(), "NPBENCH", WANT)
rk = parse(ref, "REF", None)
bad = []
if mode in ("alpha", "dp"):
    n, h = num(rec, "events", True), num(rec, "hits", True)
    r = num(rk, "frac")
    if rec["branch"] != "1":
        bad.append("the output tree has no SSSD branch: npsimulation did not build the detector")
    if n != nev:
        bad.append(f"{n} events in the output tree, {nev} requested")
    if h > n:
        bad.append(f"{h} hits in {n} events")
    f = h / n if n else float("nan")
    sig = math.sqrt(r * (1 - r) / nev)
    allowed = 4 * sig + 0.005 * r
    if not abs(f - r) <= allowed:
        bad.append(f"hit fraction {f:.6f} vs reference {r:.6f} (diff {f - r:+.6f}, allowed {allowed:.6f})")
    extra = ""
    if mode == "alpha":
        r0 = num(rk, "frac_at_R")
        extra = f"; at the nominal R it would be {r0:.6f} ({(f - r0) / sig:+.1f} sigma away)"
    summary = (f"{mode} {f:.6f} ({h}/{n}) vs reference {r:.6f}: {(f - r) / sig:+.2f} sigma, "
               f"{f / r - 1:+.4f} relative{extra}")
else:
    e45, e0 = num(rec, "e45"), num(rec, "e0")
    r45, r0 = num(rk, "e45"), num(rk, "e0")
    for name, x, y in (("45 deg", e45, r45), ("0 deg", e0, r0)):
        if not abs(x / y - 1) < 0.002:
            bad.append(f"{name}: {x:.5f} MeV vs table integration {y:.5f} ({x / y - 1:+.4f}, allowed 0.002)")
    summary = (f"eloss 45 deg {e45:.5f} vs {r45:.5f} ({e45 / r45 - 1:+.5f}); "
               f"0 deg {e0:.5f} vs {r0:.5f} ({e0 / r0 - 1:+.5f})")
if bad:
    die("; ".join(bad))
print(f"verify_nptool: {summary}", file=sys.stderr)
print(f"GATE PASS {mode}")
