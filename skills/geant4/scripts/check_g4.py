#!/usr/bin/env python3
"""The gates of verify_geant4.sh, on numbers already parsed by parse_bench.py.

    check_g4.py he3 NEV REACTED
    check_g4.py co60 R0 C0 T0 R1 C1 T1     default arm (decays, cascades, effective threshold
                                           in years), then the raised arm
    check_g4.py --selftest                 every gate must fire, alone, on input built to break it
On success: exit 0, a summary on stderr, exactly "GATE PASS <mode>" on stdout (the verifier
requires the token, so an emptied or crashed checker cannot pass). On failure: exit 1 with
each failed gate's tag and reason.

Gates (tag: condition)
  he3   events: NEV >= 200000 and 0 <= REACTED <= NEV;  frac: within 4 stat + 0.0015 of the
        straight-path absorption reference 1 - exp(-n sigma L) with the published thermal
        sigma = 5333 b (0.65633; not able to tell Geant4's own 5318.5 b apart, see SKILL.md).
  co60  default_level: the decay process reads back 1 y;  default_count: 0 decays, 0 cascades;
        raised_level: >= 1e59 y;  raised_count: 200 of 200 decays;  cascade: >= 194 of 200
        events with both 1173 and 1332 keV gammas (1997 of 2000 measured).
"""
import math
import sys


def he3(nev, r):
    bad = []
    if nev < 200000 or not 0 <= r <= nev:
        bad.append(("events", f"{r} reactions in {nev} events (at least 200000 events, 0 <= reactions <= events)"))
        return bad, ""
    f = r / nev
    e = math.sqrt(f * (1 - f) / nev)
    dens = 4 * 101325.0 / (1.380649e-23 * 293.15) * 1e-6           # atoms/cm3
    pred = lambda s: 1 - math.exp(-dens * s * 1e-24 * 2.0)
    pub, lib = pred(5333.0), pred(5318.5)
    if not abs(f - pub) <= 4 * e + 0.0015:
        bad.append(("frac", f"fraction {f:.5f} +- {e:.5f} vs reference {pub:.5f} (allowed {4 * e + 0.0015:.5f})"))
    return bad, (f"he3 {f:.5f} +- {e:.5f} ({r}/{nev}); reference {pub:.5f} (published sigma), "
                 f"{lib:.5f} with G4NDL 4.7.1's sigma (information only)")


def co60(r0, c0, t0, r1, c1, t1):
    bad = []
    if t0 != 1.0:
        bad.append(("default_level", f"the decay process uses {t0:g} y in the default arm, not the documented 1 y "
                    "(a changed Geant4 default, or something set it); trap 1 needs checking"))
    if r0 != 0 or c0 != 0:
        bad.append(("default_count", f"{r0}/200 decays and {c0} cascades at a 1 y threshold, expected 0 (the trap)"))
    if t1 < 1e59:
        bad.append(("raised_level", f"the decay process uses {t1:g} y in the raised arm: the setter did not take effect"))
    if r1 != 200:
        bad.append(("raised_count", f"{r1} of 200 produced 60Ni with the threshold raised (decay data broken?)"))
    if c1 < 194:
        bad.append(("cascade", f"only {c1} of 200 events had both 1173 and 1332 keV gammas (photon-evaporation data broken?)"))
    return bad, (f"co60 trap present: default threshold {t0:g} y, {r0}/200 decays; raised, "
                 f"{r1}/200 decays, {c1}/200 with both gammas")


def selftest():
    cases = [
        ("he3 clean", lambda: he3(1000000, 655308), set()),
        ("he3 too few events", lambda: he3(10, 7), {"events"}),
        ("he3 3 atm", lambda: he3(1000000, 550580), {"frac"}),
        ("he3 just outside", lambda: he3(1000000, 660000), {"frac"}),
        ("co60 clean", lambda: co60(0, 0, 1.0, 200, 200, 1e60), set()),
        ("co60 default raised too", lambda: co60(200, 200, 1e60, 200, 200, 1e60), {"default_level", "default_count"}),
        ("co60 default level only", lambda: co60(0, 0, 2.0, 200, 200, 1e60), {"default_level"}),
        ("co60 partial default", lambda: co60(17, 17, 1.0, 200, 200, 1e60), {"default_count"}),
        ("co60 setter ignored", lambda: co60(0, 0, 1.0, 200, 200, 1.0), {"raised_level"}),
        ("co60 decay data missing", lambda: co60(0, 0, 1.0, 0, 0, 1e60), {"raised_count", "cascade"}),
        ("co60 level data missing", lambda: co60(0, 0, 1.0, 200, 0, 1e60), {"cascade"}),
    ]
    bad = 0
    for name, fn, want in cases:
        got = {t for t, _ in fn()[0]}
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
    print(f"GATE SELFTEST {'OK' if not bad else 'FAILED'} {len(cases) - bad}/{len(cases)}")
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        sys.exit(selftest())
    try:
        if a and a[0] == "he3" and len(a) == 3:
            mode, (bad, summary) = "he3", he3(int(a[1]), int(a[2]))
        elif a and a[0] == "co60" and len(a) == 7:
            mode, (bad, summary) = "co60", co60(int(a[1]), int(a[2]), float(a[3]), int(a[4]), int(a[5]), float(a[6]))
        else:
            sys.exit(__doc__)
    except ValueError as e:
        sys.exit(f"check_g4: malformed number: {e}")
    if bad:
        sys.exit(f"check_g4 {mode}: " + "; ".join(f"[{t}] {r}" for t, r in bad))
    print(f"verify_geant4: {summary}", file=sys.stderr)
    print(f"GATE PASS {mode}")
