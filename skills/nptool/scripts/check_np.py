#!/usr/bin/env python3
"""Compare one NPBENCH record (stdin) with its REF record(s) and apply the gates.

    check_np.py alpha NEV "REF alpha ..."
    check_np.py dp NEV "REF dp ..." "REF closure ..."
    check_np.py eloss 0 "REF eloss ..."
    check_np.py trap 0 "" "NPBENCH control record"     (the trap record on stdin)
    check_np.py --selftest        every gate must fire, alone, on input built to break it
On success: exit 0, a summary on stderr and exactly "GATE PASS <mode>" on stdout (the verifier
requires the token). On failure: exit 1 with each failed gate's tag and reason. A missing,
repeated or extra field, a token that is not key=value, or a value of the wrong kind is
rejected, in the simulation records and in the references alike.

Gates (tag: condition)
  alpha, dp   branch: the tree has the SSSD branch;  events: as many as requested;
              hits: hits <= events, and the loop and the TTree selection agree;
              frac: |f - ref| <= 4 sigma + allowance, sigma = sqrt(ref (1 - ref) / NEV); the
              allowance covers particles scattering in or out at the silicon edges: 0.1% for
              alpha (none migrate, checked event by event), 0.5% for dp (9 out, 11 in, of ~9500);
              double: entries / hits = 2 within 0.01 (an SSSD writes each strip hit twice at the
              pinned commit; a fix upstream fails the run so the trap list gets rechecked).
  alpha       source: every generated particle an alpha of 5.486 MeV (1e-6);
              deposit: mean energy per entry within 5% of the SRIM-table value (Geant4 is not
              SRIM; +2.8% measured).
  dp          products: the reaction made protons;  beam: the beam energy at the reaction in
              [1310, 1320] MeV (1320 MeV less the loss before the vertex; 1317.6 to 1320
              seen); the generated particles exactly 132Sn (beam), 133Sn and protons;  closure: missing-mass
              Ex of 133Sn, from at least 10000 protons sampled evenly over the run, within 5 keV
              of 0 on average and 20 keV at most (AME2020 against NPTool's mass table: -0.12 keV).
  eloss       e45, e0: within 0.2% of the table integration at 45 and 0 degrees (agreement with
              the table NPTool reads, not a test of the table).
  trap        trap_events: 200000 events in each deck;  dropped: the trap deck has no SSSD
              branch;  control: the same deck with one comment line between the two block names
              has the SSSD branch and at least 1000 hits (3690 expected), so the stacked names,
              and nothing else, removed it.
"""
import math
import sys

SIMF = ["mode", "events", "hits", "hits_formula", "branch", "entries", "esum", "gen_name", "gen_tmin",
        "gen_tmax", "beam_min", "beam_max"]
WANT = {"alpha": SIMF, "dp": SIMF, "trap": SIMF, "eloss": ["mode", "e45", "e0"]}
REFWANT = {"alpha": ["mode", "d_mm", "frac", "frac_at_R", "dep_mev"],
           "dp": ["mode", "d_mm", "frac", "ncos", "nphi"],
           "closure": ["mode", "n", "ex_mean_kev", "ex_rms_kev", "ex_maxabs_kev"],
           "eloss": ["mode", "e45", "e0", "table_points"]}
INTS = {"events", "hits", "hits_formula", "branch", "entries", "ncos", "nphi", "n", "table_points"}
STRS = {"mode", "gen_name"}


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
    out = {}
    for k, v in kv.items():
        if k in STRS:
            out[k] = v
        elif k in INTS:
            if not v.isdigit():
                raise Malformed(f"{k}={v} is not a non-negative integer")
            out[k] = int(v)
        else:
            try:
                out[k] = float(v)
            except ValueError:
                raise Malformed(f"{k}={v} is not a number")
            if not math.isfinite(out[k]):
                raise Malformed(f"{k}={v} is not finite")
    return out


def gates(mode, nev, rec, refs):
    bad, extra = [], ""
    if mode == "trap":
        ctl = refs["control"]
        if rec["events"] != 200000 or ctl["events"] != 200000:
            bad.append(("trap_events", f"trap and control ran {rec['events']} and {ctl['events']} events, 200000 each expected"))
        if rec["branch"] != 0:
            bad.append(("dropped", f"the trap deck built the SSSD ({rec['hits']} hits): the parser no longer swallows a stacked block, recheck the trap list"))
        if ctl["branch"] != 1 or ctl["hits"] < 1000:
            bad.append(("control", "the control deck (a comment line between the block names) has no SSSD signal either: something else removed the detector"))
        return bad, f"trap present: stacked block names drop the SSSD (control with a comment line: {ctl['hits']} hits)"
    if mode == "eloss":
        r = refs["eloss"]
        if r["table_points"] < 10 or min(r["e45"], r["e0"]) <= 0:
            raise Malformed("eloss reference implausible (table points or energies)")
        for tag, x, y in (("e45", rec["e45"], r["e45"]), ("e0", rec["e0"], r["e0"])):
            if not abs(x / y - 1) < 0.002:
                bad.append((tag, f"{tag}: {x:.5f} MeV vs table integration {y:.5f} ({x / y - 1:+.4f}, allowed 0.002)"))
        return bad, (f"eloss 45 deg {rec['e45']:.5f} vs {r['e45']:.5f} ({rec['e45'] / r['e45'] - 1:+.5f}); "
                     f"0 deg {rec['e0']:.5f} vs {r['e0']:.5f} ({rec['e0'] / r['e0'] - 1:+.5f})")
    ref = refs[mode]
    r = ref["frac"]
    if not 0 < r < 1:
        raise Malformed(f"reference fraction {r} outside (0, 1)")
    if mode == "dp" and (ref["ncos"] < 100 or ref["nphi"] < 100):
        raise Malformed("dp reference grid too coarse")
    n, h = rec["events"], rec["hits"]
    if rec["branch"] != 1:
        bad.append(("branch", "the output tree has no SSSD branch: npsimulation did not build the detector"))
    if n != nev:
        bad.append(("events", f"{n} events in the output tree, {nev} requested"))
    if h > n or rec["hits_formula"] != h:
        bad.append(("hits", f"{h} hits by the loop, {rec['hits_formula']} by the tree selection, in {n} events"))
    if h and abs(rec["entries"] / h - 2) >= 0.01:
        bad.append(("double", f"{rec['entries'] / h:.4f} entries per hit; the SSSD wrote each hit twice at the pinned commit, recheck the trap list"))
    sig = math.sqrt(r * (1 - r) / nev)
    allow = (0.001 if mode == "alpha" else 0.005) * r
    f = h / n if n else float("nan")
    if not abs(f - r) <= 4 * sig + allow:
        bad.append(("frac", f"hit fraction {f:.6f} vs reference {r:.6f} (diff {f - r:+.6f}, allowed {4 * sig + allow:.6f})"))
    if mode == "alpha":
        if rec["gen_name"] != "alpha" or abs(rec["gen_tmin"] - 5.486) > 1e-6 or abs(rec["gen_tmax"] - 5.486) > 1e-6:
            bad.append(("source", f"the generator made {rec['gen_name']} of {rec['gen_tmin']:g} to {rec['gen_tmax']:g} MeV, not alphas of 5.486 MeV"))
        if rec["entries"]:
            dep = rec["esum"] / rec["entries"]
            if not abs(dep / ref["dep_mev"] - 1) < 0.05:
                bad.append(("deposit", f"mean deposit {dep:.4f} MeV per entry vs SRIM {ref['dep_mev']:.4f} ({dep / ref['dep_mev'] - 1:+.3f}, allowed 0.05)"))
            extra = f"; deposit {dep:.4f} MeV per entry vs SRIM {ref['dep_mev']:.4f} ({dep / ref['dep_mev'] - 1:+.3f})"
        extra = f"; at the nominal R it would be {ref['frac_at_R']:.6f} ({(f - ref['frac_at_R']) / sig:+.1f} sigma away)" + extra
    else:
        c = refs["closure"]
        if rec["gen_name"] != "Sn132,Sn133,proton":
            bad.append(("products", f"the generators made {rec['gen_name']}, not exactly the 132Sn beam, 133Sn and protons"))
        if not (1310.0 <= rec["beam_min"] <= rec["beam_max"] <= 1320.0):
            bad.append(("beam", f"beam energy at the reaction {rec['beam_min']:g} to {rec['beam_max']:g} MeV, not within [1310, 1320]"))
        if c["n"] < 10000 or abs(c["ex_mean_kev"]) > 5 or c["ex_maxabs_kev"] > 20:
            bad.append(("closure", f"missing-mass Ex over {c['n']} protons: mean {c['ex_mean_kev']:.2f} keV, max |Ex| {c['ex_maxabs_kev']:.2f} keV (allowed 5 and 20)"))
        extra = (f"; beam at the reaction {rec['beam_min']:.2f} to {rec['beam_max']:.2f} MeV; missing-mass Ex "
                 f"{c['ex_mean_kev']:+.3f} keV (max {c['ex_maxabs_kev']:.3f}) over {c['n']} protons")
    summary = (f"{mode} {f:.6f} ({h}/{n}) vs reference {r:.6f}: {(f - r) / sig:+.2f} sigma, "
               f"{f / r - 1:+.4f} relative{extra}") if n else ""
    return bad, summary


def selftest():
    ra = parse("alpha", "REF mode=alpha d_mm=100.990 frac=0.01839013 frac_at_R=0.01873493 dep_mev=3.46452", "REF", REFWANT["alpha"])
    rd = parse("dp", "REF mode=dp d_mm=60.990 frac=0.00938958 ncos=4000 nphi=720", "REF", REFWANT["dp"])
    rc = parse("closure", "REF mode=closure n=50000 ex_mean_kev=-0.1212 ex_rms_kev=0.0001 ex_maxabs_kev=0.1214", "REF", REFWANT["closure"])
    re_ = parse("eloss", "REF mode=eloss e45=8.653900 e0=9.725112 table_points=123", "REF", REFWANT["eloss"])

    def sim(mode, **kw):
        base = {"alpha": dict(events=5000000, hits=91950, hits_formula=91950, branch=1, entries=183900, esum=654978.0,
                              gen_name="alpha", gen_tmin=5.486, gen_tmax=5.486, beam_min=0, beam_max=0),
                "dp": dict(events=1000000, hits=9390, hits_formula=9390, branch=1, entries=18780, esum=7000.0,
                           gen_name="Sn132,Sn133,proton", gen_tmin=1.7, gen_tmax=1318.4, beam_min=1319.8, beam_max=1319.9),
                "trap": dict(events=200000, hits=0, hits_formula=0, branch=0, entries=0, esum=0,
                             gen_name="alpha", gen_tmin=5.486, gen_tmax=5.486, beam_min=0, beam_max=0)}[mode]
        base.update(kw)
        return parse(mode, f"NPBENCH mode={mode} " + " ".join(f"{k}={v}" for k, v in base.items()), "NPBENCH", WANT[mode])
    ctl = sim("trap", hits=3690, hits_formula=3690, branch=1, entries=7380, esum=26000.0)
    cases = [
        ("alpha clean", "alpha", 5000000, sim("alpha"), {"alpha": ra}, set()),
        ("alpha no branch", "alpha", 5000000, sim("alpha", branch=0), {"alpha": ra}, {"branch"}),
        ("alpha short run", "alpha", 4999999, sim("alpha"), {"alpha": ra}, {"events"}),
        ("alpha loop and selection disagree", "alpha", 5000000, sim("alpha", hits_formula=91000), {"alpha": ra}, {"hits"}),
        ("alpha single entries", "alpha", 5000000, sim("alpha", entries=91950, esum=327489.0), {"alpha": ra}, {"double"}),
        ("alpha at the nominal R", "alpha", 5000000, sim("alpha", hits=93675, hits_formula=93675, entries=187350, esum=667327.0), {"alpha": ra}, {"frac"}),
        ("alpha 3.55 MeV source", "alpha", 5000000, sim("alpha", gen_tmin=3.55, gen_tmax=3.55), {"alpha": ra}, {"source"}),
        ("alpha proton deposit", "alpha", 5000000, sim("alpha", esum=48276.0), {"alpha": ra}, {"deposit"}),
        ("dp clean", "dp", 1000000, sim("dp"), {"dp": rd, "closure": rc}, set()),
        ("dp single entries", "dp", 1000000, sim("dp", entries=9390), {"dp": rd, "closure": rc}, {"double"}),
        ("dp off", "dp", 1000000, sim("dp", hits=8900, hits_formula=8900, entries=17800), {"dp": rd, "closure": rc}, {"frac"}),
        ("dp no protons", "dp", 1000000, sim("dp", gen_name="Sn132,Sn133,deuteron"), {"dp": rd, "closure": rc}, {"products"}),
        ("dp extra source", "dp", 1000000, sim("dp", gen_name="Sn132,Sn133,alpha,proton"), {"dp": rd, "closure": rc}, {"products"}),
        ("dp beam too low only", "dp", 1000000, sim("dp", beam_min=1305.0), {"dp": rd, "closure": rc}, {"beam"}),
        ("dp beam too high only", "dp", 1000000, sim("dp", beam_max=1325.0), {"dp": rd, "closure": rc}, {"beam"}),
        ("dp closure too few", "dp", 1000000, sim("dp"), {"dp": rd, "closure": parse("closure", "REF mode=closure n=1000 ex_mean_kev=-0.12 ex_rms_kev=0.0001 ex_maxabs_kev=0.12", "REF", REFWANT["closure"])}, {"closure"}),
        ("dp closure tail only", "dp", 1000000, sim("dp"), {"dp": rd, "closure": parse("closure", "REF mode=closure n=50000 ex_mean_kev=1.0 ex_rms_kev=5 ex_maxabs_kev=200.0", "REF", REFWANT["closure"])}, {"closure"}),
        ("alpha source max only", "alpha", 5000000, sim("alpha", gen_tmax=5.5), {"alpha": ra}, {"source"}),
        ("alpha source name only", "alpha", 5000000, sim("alpha", gen_name="alpha,proton"), {"alpha": ra}, {"source"}),
        ("dp 1200 MeV beam", "dp", 1000000, sim("dp", beam_min=1199.8, beam_max=1199.9), {"dp": rd, "closure": rc}, {"beam"}),
        ("dp Ex 0.2 MeV", "dp", 1000000, sim("dp"), {"dp": rd, "closure": parse("closure", "REF mode=closure n=50000 ex_mean_kev=199.9 ex_rms_kev=0.01 ex_maxabs_kev=200.0", "REF", REFWANT["closure"])}, {"closure"}),
        ("eloss clean", "eloss", 0, parse("eloss", "NPBENCH mode=eloss e45=8.658614 e0=9.727071", "NPBENCH", WANT["eloss"]), {"eloss": re_}, set()),
        ("eloss 45 off", "eloss", 0, parse("eloss", "NPBENCH mode=eloss e45=8.70 e0=9.727071", "NPBENCH", WANT["eloss"]), {"eloss": re_}, {"e45"}),
        ("eloss 0 off", "eloss", 0, parse("eloss", "NPBENCH mode=eloss e45=8.658614 e0=9.70", "NPBENCH", WANT["eloss"]), {"eloss": re_}, {"e0"}),
        ("trap clean", "trap", 0, sim("trap"), {"control": ctl}, set()),
        ("trap gone", "trap", 0, sim("trap", hits=3690, hits_formula=3690, branch=1, entries=7380, esum=26000.0), {"control": ctl}, {"dropped"}),
        ("trap other cause", "trap", 0, sim("trap"), {"control": sim("trap")}, {"control"}),
        ("trap short run", "trap", 0, sim("trap", events=100), {"control": ctl}, {"trap_events"}),
        ("trap control with one hit", "trap", 0, sim("trap"), {"control": sim("trap", hits=1, hits_formula=1, branch=1, entries=2, esum=7.0)}, {"control"}),
    ]
    bad = 0
    for name, mode, nev, rec, refs, want in cases:
        got = {t for t, _ in gates(mode, nev, rec, refs)[0]}
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
    print(f"GATE SELFTEST {'OK' if not bad else 'FAILED'} {len(cases) - bad}/{len(cases)}")
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        sys.exit(selftest())
    if len(a) < 3 or a[0] not in WANT or not a[1].isdigit():
        sys.exit(__doc__)
    mode, nev = a[0], int(a[1])
    try:
        rec = parse(mode, sys.stdin.read(), "NPBENCH", WANT[mode])
        if mode == "trap":
            refs = {"control": parse("trap", a[3] if len(a) > 3 else "", "NPBENCH", WANT["trap"])}
        elif mode == "dp":
            refs = {"dp": parse("dp", a[2], "REF", REFWANT["dp"]),
                    "closure": parse("closure", a[3] if len(a) > 3 else "", "REF", REFWANT["closure"])}
        else:
            refs = {mode: parse(mode, a[2], "REF", REFWANT[mode])}
        bad, summary = gates(mode, nev, rec, refs)
    except Malformed as e:
        sys.exit(f"check_np {mode}: {e}")
    if bad:
        sys.exit(f"check_np {mode}: " + "; ".join(f"[{t}] {r}" for t, r in bad))
    print(f"verify_nptool: {summary}", file=sys.stderr)
    print(f"GATE PASS {mode}")
