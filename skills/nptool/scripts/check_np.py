#!/usr/bin/env python3
"""Compare one NPBENCH record (stdin) with its REF record (argument) and apply the gate.

    check_np.py alpha NEV "REF ..."     hit fraction vs the analytic solid angle
    check_np.py dp NEV "REF ..."        hit fraction vs the kinematics quadrature
    check_np.py eloss 0 "REF ..."       residual energies vs the SRIM-table integration
    check_np.py --selftest              every gate must fire, alone, on a record built to break it
On success: exit 0, a summary on stderr and exactly "GATE PASS <mode>" on stdout (the verifier
requires the token). On failure: exit 1 with each failed gate's tag and reason. A missing,
repeated or extra field, a token that is not key=value, or a non-finite number is rejected.

Gates (tag: condition)
  alpha, dp   branch: the tree has the SSSD branch;  events: as many events as requested;
              hits: hits <= events;  frac: |f - ref| <= 4 sigma + 0.005 ref, with
              sigma = sqrt(ref (1 - ref) / NEV); the 0.5% covers what the reference leaves out
              (particles scattering in or out at the silicon edges, the 0.4 um aluminium).
              double: an SSSD writes each hit twice at the pinned commit, so entries / hits
              must be 2 within 0.01 (more would be strip sharing); a fix upstream fails the
              run so the trap list gets rechecked.
  alpha       deposit: mean energy per entry within 5% of the SRIM-table value (Geant4's
              stopping powers are not SRIM's; +2.7% measured).
  eloss       e45, e0: within 0.2% of the table integration at 45 and 0 degrees.
"""
import math
import sys

WANT = {"alpha": ["mode", "events", "hits", "branch", "entries", "esum"],
        "dp": ["mode", "events", "hits", "branch", "entries", "esum"],
        "eloss": ["mode", "e45", "e0"]}
REFWANT = {"alpha": ["mode", "d_mm", "frac", "frac_at_R", "dep_mev"], "dp": ["mode", "d_mm", "frac", "ncos", "nphi"],
           "eloss": ["mode", "e45", "e0", "table_points"]}


class Malformed(Exception):
    pass


def parse(mode, text, head, want):
    tok = text.split()
    if not tok or tok[0] != head:
        raise Malformed(f"record does not start with {head}")
    kv = {}
    for t in tok[1:]:
        k, eq, v = t.partition("=")
        if not eq or not k or not v:
            raise Malformed(f"token '{t}' is not key=value")
        if k in kv:
            raise Malformed(f"field {k} given twice")
        kv[k] = v
    if sorted(kv) != sorted(want):
        raise Malformed(f"{head} fields {sorted(kv)} != {sorted(want)}")
    if kv["mode"] != mode:
        raise Malformed(f"{head} mode {kv['mode']} != {mode}")
    return kv


def num(kv, k, integer=False):
    v = kv[k]
    if integer:
        if not v.isdigit():
            raise Malformed(f"{k}={v} is not a non-negative integer")
        return int(v)
    try:
        x = float(v)
    except ValueError:
        raise Malformed(f"{k}={v} is not a number")
    if not math.isfinite(x):
        raise Malformed(f"{k}={v} is not finite")
    return x


def gates(mode, nev, rec, rk):
    bad = []
    if mode in ("alpha", "dp"):
        n, h, r = num(rec, "events", True), num(rec, "hits", True), num(rk, "frac")
        if not 0 < r < 1:
            raise Malformed(f"reference fraction {r} outside (0, 1)")
        if rec["branch"] != "1":
            bad.append(("branch", "the output tree has no SSSD branch: npsimulation did not build the detector"))
        if n != nev:
            bad.append(("events", f"{n} events in the output tree, {nev} requested"))
        if h > n:
            bad.append(("hits", f"{h} hits in {n} events"))
        ent, es = num(rec, "entries", True), num(rec, "esum")
        if h and abs(ent / h - 2) >= 0.01:
            bad.append(("double", f"{ent / h:.4f} entries per hit; the SSSD wrote each hit twice at the pinned commit, recheck the trap list"))
        if mode == "alpha" and ent:
            dep, rdep = es / ent, num(rk, "dep_mev")
            if not abs(dep / rdep - 1) < 0.05:
                bad.append(("deposit", f"mean deposit {dep:.4f} MeV per entry vs SRIM {rdep:.4f} ({dep / rdep - 1:+.3f}, allowed 0.05)"))
        sig = math.sqrt(r * (1 - r) / nev)
        f = h / n if n else float("nan")
        allowed = 4 * sig + 0.005 * r
        if not abs(f - r) <= allowed:
            bad.append(("frac", f"hit fraction {f:.6f} vs reference {r:.6f} (diff {f - r:+.6f}, allowed {allowed:.6f})"))
        extra = ""
        if mode == "alpha":
            r0 = num(rk, "frac_at_R")
            extra = f"; at the nominal R it would be {r0:.6f} ({(f - r0) / sig:+.1f} sigma away)"
            if ent:
                extra += f"; deposit {es / ent:.4f} MeV per entry vs SRIM {num(rk, 'dep_mev'):.4f}"
        summary = (f"{mode} {f:.6f} ({h}/{n}) vs reference {r:.6f}: {(f - r) / sig:+.2f} sigma, "
                   f"{f / r - 1:+.4f} relative{extra}") if n else ""
        return bad, summary
    e45, e0, r45, r0 = num(rec, "e45"), num(rec, "e0"), num(rk, "e45"), num(rk, "e0")
    if min(r45, r0) <= 0:
        raise Malformed("reference energies must be positive")
    if not abs(e45 / r45 - 1) < 0.002:
        bad.append(("e45", f"45 deg: {e45:.5f} MeV vs table integration {r45:.5f} ({e45 / r45 - 1:+.4f}, allowed 0.002)"))
    if not abs(e0 / r0 - 1) < 0.002:
        bad.append(("e0", f"0 deg: {e0:.5f} MeV vs table integration {r0:.5f} ({e0 / r0 - 1:+.4f}, allowed 0.002)"))
    return bad, (f"eloss 45 deg {e45:.5f} vs {r45:.5f} ({e45 / r45 - 1:+.5f}); "
                 f"0 deg {e0:.5f} vs {r0:.5f} ({e0 / r0 - 1:+.5f})")


def selftest():
    ra = "REF mode=alpha d_mm=100.990 frac=0.01839013 frac_at_R=0.01873493 dep_mev=3.46452"
    rd = "REF mode=dp d_mm=60.990 frac=0.00938958 ncos=4000 nphi=720"
    re_ = "REF mode=eloss e45=8.653900 e0=9.725112 table_points=123"
    cases = [
        ("alpha clean", "alpha", 1000000, "NPBENCH mode=alpha events=1000000 hits=18390 branch=1 entries=36780 esum=130569.0", ra, set()),
        ("alpha no branch", "alpha", 1000000, "NPBENCH mode=alpha events=1000000 hits=18390 branch=0 entries=36780 esum=130569.0", ra, {"branch"}),
        ("alpha short run", "alpha", 1000000, "NPBENCH mode=alpha events=999999 hits=18390 branch=1 entries=36780 esum=130569.0", ra, {"events"}),
        ("alpha off by 5 sigma", "alpha", 1000000, "NPBENCH mode=alpha events=1000000 hits=19160 branch=1 entries=38320 esum=136036.0", ra, {"frac"}),
        ("alpha at the nominal R", "alpha", 5000000, "NPBENCH mode=alpha events=5000000 hits=93675 branch=1 entries=187350 esum=665092.5", ra, {"frac"}),
        ("alpha single entries", "alpha", 1000000, "NPBENCH mode=alpha events=1000000 hits=18390 branch=1 entries=18390 esum=65284.5", ra, {"double"}),
        ("alpha proton-like deposit", "alpha", 1000000, "NPBENCH mode=alpha events=1000000 hits=18390 branch=1 entries=36780 esum=14712.0", ra, {"deposit"}),
        ("dp clean", "dp", 1000000, "NPBENCH mode=dp events=1000000 hits=9390 branch=1 entries=18780 esum=66669.0", rd, set()),
        ("dp hits > events", "dp", 1000000, "NPBENCH mode=dp events=1000000 hits=1000001 branch=1 entries=2000002 esum=7100007.1", rd, {"hits", "frac"}),
        ("dp off", "dp", 1000000, "NPBENCH mode=dp events=1000000 hits=8900 branch=1 entries=17800 esum=63190.0", rd, {"frac"}),
        ("eloss clean", "eloss", 0, "NPBENCH mode=eloss e45=8.658614 e0=9.727071", re_, set()),
        ("eloss 45 off", "eloss", 0, "NPBENCH mode=eloss e45=8.70 e0=9.727071", re_, {"e45"}),
        ("eloss 0 off", "eloss", 0, "NPBENCH mode=eloss e45=8.658614 e0=9.70", re_, {"e0"}),
    ]
    bad = 0
    for name, mode, nev, rec, ref, want in cases:
        got = {t for t, _ in gates(mode, nev, parse(mode, rec, "NPBENCH", WANT[mode]),
                                    parse(mode, ref, "REF", REFWANT[mode]))[0]}
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
    print(f"GATE SELFTEST {'OK' if not bad else 'FAILED'} {len(cases) - bad}/{len(cases)}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if len(sys.argv) != 4 or sys.argv[1] not in WANT or not sys.argv[2].isdigit():
        sys.exit(__doc__)
    mode, nev, ref = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    try:
        bad, summary = gates(mode, nev, parse(mode, sys.stdin.read(), "NPBENCH", WANT[mode]),
                             parse(mode, ref, "REF", REFWANT[mode]))
    except Malformed as e:
        sys.exit(f"check_np {mode}: {e}")
    if bad:
        sys.exit(f"check_np {mode}: " + "; ".join(f"[{t}] {r}" for t, r in bad))
    print(f"verify_nptool: {summary}", file=sys.stderr)
    print(f"GATE PASS {mode}")
