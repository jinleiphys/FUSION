#!/usr/bin/env python3
"""Parse one ROOTBENCH record from stdin, check it against the request, apply the gates.

    check_bench.py nll SEED N 0 ROOT_VERSION_CODE
    check_bench.py eff SEED N NTOY ROOT_VERSION_CODE
    check_bench.py --selftest       every gate must fire, alone, on a record built to break it
On success: exit 0, a summary on stderr, and exactly "GATE PASS <mode>" on stdout (the
verifier requires the token, so an emptied or crashed checker cannot pass). On failure: exit 1,
with each failed gate's tag and reason. Rejected as malformed: a missing, repeated or extra
field, a token that is not key=value, a non-finite number, a field that disagrees with the
request.

Gates (tag: condition)
  nll   positive: lifetime and errors > 0;  est: tau_hat = sample mean to 1e-5;
        est_default: the default-level fit's estimate too;  level_set: 0.5;  level_default: 1;
        err: error = mean/sqrt(N) to 1e-3;  ratio: default/0.5 error = sqrt(2) to 1e-3;
        pin: at the default request (seed 12345, N 1000) the sample mean is 1.967995916 to 1e-9.
  eff   positive;  eps: 0 < eps < 1;  trap_bound: sqrt(sum_pass w^2)/sum w <= eps;
        single: the first sample's formula within 12% of the analytic SD (its own scatter is
        2.5%);  teff: TEfficiency = formula to 1e-6;  toy_mean: within 5 standard errors of 0.66;
        spread: toy spread within 4/sqrt(2 NTOY) of the analytic SD;  formula: the toy-averaged
        formula within 0.5% of it (finite-N bias -0.16%, standard error 0.04%);
        trap: trap / right >= 1.3 for the sample and for the toy average;
        pin: at the default request (seed 12345, N 2000, NTOY 4000) every value equals the
        record measured identically on macOS and Linux, to 1e-9 (a regression bar: it catches
        a bench that quietly computes something else, such as the formula in place of the
        measured spread).
"""
import math
import sys

FIELDS = {
    "nll": ["mode", "root", "runtime", "seed", "n", "mean", "tau_hat", "tau_hat_default", "err_half",
            "err_default", "errordef_default", "errordef_set"],
    "eff": ["mode", "root", "runtime", "seed", "n", "ntoy", "eps", "err_formula", "err_trap", "err_teff",
            "err_formula_mean", "err_trap_mean", "toy_mean", "toy_spread"],
}
PIN = {
    ("nll", "12345", "1000", "0"): {"mean": 1.967995916},
    ("eff", "12345", "2000", "4000"): {
        "eps": 0.671693194, "err_formula": 0.01290960643, "err_trap": 0.02309573912,
        "err_teff": 0.01290960643, "err_formula_mean": 0.01351276739, "err_trap_mean": 0.02318645865,
        "toy_mean": 0.6597100222, "toy_spread": 0.01340314769},
}
P, SIG = 0.66, 0.7


class Malformed(Exception):
    pass


def parse(mode, seed, n, ntoy, want, text):
    tok = text.split()
    if not tok or tok[0] != "ROOTBENCH":
        raise Malformed("record does not start with ROOTBENCH")
    kv = {}
    for t in tok[1:]:
        k, eq, v = t.partition("=")
        if not eq or not k or not v:
            raise Malformed(f"token '{t}' is not key=value")
        if k in kv:
            raise Malformed(f"field {k} given twice")
        kv[k] = v
    if sorted(kv) != sorted(FIELDS[mode]):
        raise Malformed(f"fields {sorted(kv)} != {sorted(FIELDS[mode])}")
    if kv["mode"] != mode:
        raise Malformed(f"mode {kv['mode']} != {mode}")
    if kv["root"] != want:
        raise Malformed(f"executable built against ROOT headers {kv['root']}, expected {want}")
    if kv["runtime"] != want:
        raise Malformed(f"executable loaded ROOT library {kv['runtime']}, expected {want}")
    for k, v in (("seed", seed), ("n", n)) + ((("ntoy", ntoy),) if mode == "eff" else ()):
        if not kv[k].isdigit() or int(kv[k]) != int(v) or int(v) <= 0:
            raise Malformed(f"{k}={kv[k]}, asked {v}")
    x = {}
    for k in FIELDS[mode][5:] if mode == "nll" else FIELDS[mode][6:]:
        try:
            x[k] = float(kv[k])
        except ValueError:
            raise Malformed(f"{k}={kv[k]} is not a number")
        if not math.isfinite(x[k]):
            raise Malformed(f"{k}={kv[k]} is not finite")
    return x


def gates(mode, seed, n, ntoy, x):
    """List of (tag, reason) for every failed gate, and a summary line."""
    bad = []
    pin = PIN.get((mode, seed, n, ntoy))
    if pin:
        off = [k for k, v in pin.items() if abs(x[k] / v - 1) > 1e-9]
        if off:
            bad.append(("pin", "at the default request these differ from the recorded run: "
                        + ", ".join(f"{k}={x[k]:.10g} (recorded {pin[k]:.10g})" for k in off)))
    if mode == "nll":
        N = int(n)
        if min(x["mean"], x["tau_hat"], x["err_half"], x["err_default"]) <= 0:
            bad.append(("positive", "a lifetime or an error is not positive"))
            return bad, ""
        analytic = x["mean"] / math.sqrt(N)
        r_est = x["tau_hat"] / x["mean"] - 1
        r_err = x["err_half"] / analytic - 1
        ratio = x["err_default"] / x["err_half"]
        if abs(r_est) >= 1e-5: bad.append(("est", f"tau_hat {x['tau_hat']} is not the sample mean {x['mean']}"))
        if abs(x["tau_hat_default"] / x["mean"] - 1) >= 1e-5:
            bad.append(("est_default", f"default-level fit estimate {x['tau_hat_default']} is not the sample mean"))
        if x["errordef_set"] != 0.5: bad.append(("level_set", f"error level set to {x['errordef_set']}, not 0.5"))
        if x["errordef_default"] != 1: bad.append(("level_default", f"default error level {x['errordef_default']}, documented 1"))
        if abs(r_err) >= 1e-3: bad.append(("err", f"error {x['err_half']} vs analytic {analytic:.6g} ({r_err:+.2e})"))
        if abs(ratio / math.sqrt(2) - 1) >= 1e-3: bad.append(("ratio", f"default/0.5 error ratio {ratio:.5f}, not sqrt(2)"))
        return bad, (f"nll tau_hat={x['tau_hat']:.7f} (mean {x['mean']:.7f}), error {x['err_half']:.6f} vs "
                     f"mean/sqrt(N) {analytic:.6f} ({r_err:+.1e}); default error level 1 gives {ratio:.4f}x")
    T, N = int(ntoy), int(n)
    errs = ("err_formula", "err_trap", "err_teff", "err_formula_mean", "err_trap_mean", "toy_spread")
    if min(x[k] for k in errs) <= 0:
        bad.append(("positive", "an error is not positive"))
        return bad, ""
    anchor = math.sqrt(P * (1 - P) * math.exp(SIG ** 2) / N)      # large-N analytic SD
    tol = 4 / math.sqrt(2 * T)
    r_sa = x["toy_spread"] / anchor - 1
    r_fa = x["err_formula_mean"] / anchor - 1
    r_te = x["err_teff"] / x["err_formula"] - 1
    r_tr = x["err_trap_mean"] / x["toy_spread"]
    se_mean = anchor / math.sqrt(T)
    if not 0 < x["eps"] < 1: bad.append(("eps", f"eps {x['eps']} outside (0, 1)"))
    if x["err_trap"] > x["eps"]: bad.append(("trap_bound", f"sqrt(sum_pass w2)/sum w = {x['err_trap']:.4g} exceeds eps {x['eps']:.4g}"))
    if abs(x["err_formula"] / anchor - 1) >= 0.12:
        bad.append(("single", f"first-sample formula {x['err_formula']:.6g} vs analytic {anchor:.6g} ({x['err_formula'] / anchor - 1:+.3f}, allowed 0.12)"))
    if abs(r_te) >= 1e-6: bad.append(("teff", f"TEfficiency {x['err_teff']:.8g} != formula {x['err_formula']:.8g}"))
    if abs(x["toy_mean"] - P) >= 5 * se_mean:
        bad.append(("toy_mean", f"toy mean {x['toy_mean']:.5f} is {abs(x['toy_mean'] - P) / se_mean:.1f} standard errors from the generator's {P}"))
    if abs(r_sa) >= tol: bad.append(("spread", f"toy spread {x['toy_spread']:.6g} vs analytic {anchor:.6g} ({r_sa:+.3f}, allowed {tol:.3f})"))
    if abs(r_fa) >= 0.005: bad.append(("formula", f"toy-averaged formula {x['err_formula_mean']:.6g} vs analytic {anchor:.6g} ({r_fa:+.4f}, allowed 0.005)"))
    if r_tr < 1.3 or x["err_trap"] / x["err_formula"] < 1.3:
        bad.append(("trap", f"trap only {min(r_tr, x['err_trap'] / x['err_formula']):.3f}x the right error; the trap no longer shows"))
    return bad, (f"eff eps={x['eps']:.5f}; analytic SD {anchor:.6f}: toy spread {x['toy_spread']:.6f} ({r_sa:+.4f}, "
                 f"allowed {tol:.3f}), toy-averaged formula {x['err_formula_mean']:.6f} ({r_fa:+.4f}, allowed 0.005); "
                 f"TEfficiency = formula ({r_te:+.0e}); trap {r_tr:.2f}x too large")


def selftest():
    """Each case perturbs a real record so that exactly the listed gates must fail."""
    base = {
        "nll": "ROOTBENCH mode=nll root=403460 runtime=403460 seed={seed} n=1000 mean=1.967995916 tau_hat=1.967995449 "
               "tau_hat_default=1.967995446 err_half=0.06223081828 err_default=0.08801032401 errordef_default=1 errordef_set=0.5",
        "eff": "ROOTBENCH mode=eff root=403460 runtime=403460 seed={seed} n=2000 ntoy=4000 eps=0.671693194 "
               "err_formula=0.01290960643 err_trap=0.02309573912 err_teff=0.01290960643 err_formula_mean=0.01351276739 "
               "err_trap_mean=0.02318645865 toy_mean=0.6597100222 toy_spread=0.01340314769",
    }

    def mut(rec, **kw):
        for k, v in kw.items():
            old = next(t for t in rec.split() if t.startswith(k + "="))
            rec = rec.replace(" " + old, f" {k}={v}")
        return rec
    n0, e0 = base["nll"].format(seed=7), base["eff"].format(seed=7)
    cases = [
        ("nll clean (other seed)", "nll", "7", n0, set()),
        ("nll clean (default seed)", "nll", "12345", base["nll"].format(seed=12345), set()),
        ("nll pin", "nll", "12345", mut(base["nll"].format(seed=12345), mean="1.96799592", tau_hat="1.96799545",
                                       tau_hat_default="1.96799545"), {"pin"}),
        ("nll estimate", "nll", "7", mut(n0, tau_hat="1.968035"), {"est"}),
        ("nll default estimate", "nll", "7", mut(n0, tau_hat_default="1.968035"), {"est_default"}),
        ("nll level set", "nll", "7", mut(n0, errordef_set="1"), {"level_set"}),
        ("nll level default", "nll", "7", mut(n0, errordef_default="0.5"), {"level_default"}),
        ("nll error", "nll", "7", mut(n0, err_half="0.0623", err_default="0.08810559"), {"err"}),
        ("nll ratio", "nll", "7", mut(n0, err_default="0.0890"), {"ratio"}),
        ("nll positive", "nll", "7", mut(n0, err_half="-0.06223081828"), {"positive"}),
        ("eff clean (other seed)", "eff", "7", e0, set()),
        ("eff clean (default seed)", "eff", "12345", base["eff"].format(seed=12345), set()),
        ("eff pin (spread := formula)", "eff", "12345", mut(base["eff"].format(seed=12345), toy_spread="0.01351276739"), {"pin"}),
        ("eff eps", "eff", "7", mut(e0, eps="1.2"), {"eps"}),
        ("eff trap bound", "eff", "7", mut(e0, err_trap="0.8"), {"trap_bound"}),
        ("eff single sample", "eff", "7", mut(e0, err_formula="0.0155", err_teff="0.0155"), {"single"}),
        ("eff TEfficiency", "eff", "7", mut(e0, err_teff="0.0129097"), {"teff"}),
        ("eff toy mean", "eff", "7", mut(e0, toy_mean="0.6612"), {"toy_mean"}),
        ("eff spread", "eff", "7", mut(e0, toy_spread="0.0143"), {"spread"}),
        ("eff formula mean", "eff", "7", mut(e0, err_formula_mean="0.01361"), {"formula"}),
        ("eff trap", "eff", "7", mut(e0, err_trap_mean="0.0160"), {"trap"}),
        ("eff positive", "eff", "7", mut(e0, err_trap_mean="-0.02318645865"), {"positive"}),
    ]
    bad = 0
    for name, mode, seed, rec, want in cases:
        n, ntoy = ("1000", "0") if mode == "nll" else ("2000", "4000")
        got = {t for t, _ in gates(mode, seed, n, ntoy, parse(mode, seed, n, ntoy, "403460", rec))[0]}
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
    print(f"GATE SELFTEST {'OK' if not bad else 'FAILED'} {len(cases) - bad}/{len(cases)}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    mode, seed, n, ntoy, want = sys.argv[1:6]
    if mode not in FIELDS:
        sys.exit(f"check_bench: unknown mode {mode}")
    try:
        x = parse(mode, seed, n, ntoy, want, sys.stdin.read())
    except Malformed as e:
        sys.exit(f"check_bench {mode}: {e}")
    bad, summary = gates(mode, seed, n, ntoy, x)
    if bad:
        sys.exit(f"check_bench {mode}: " + "; ".join(f"[{t}] {r}" for t, r in bad))
    print(f"verify_root: {summary}", file=sys.stderr)
    print(f"GATE PASS {mode}")
