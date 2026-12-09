#!/usr/bin/env python3
"""Parse one ROOTBENCH record from stdin, check it against the request, apply the gates.

    check_bench.py nll SEED N 0 ROOT_VERSION_CODE
    check_bench.py eff SEED N NTOY ROOT_VERSION_CODE
Exit 0, a summary line on stderr and exactly "GATE PASS <mode>" on stdout if every gate passes
(the verifier requires that token, so an emptied or crashed checker cannot pass); otherwise
exit 1 with the reason.
Rejected as malformed: a missing, repeated or extra field, a token that is not key=value, a
non-finite number, or a field that disagrees with the request.
"""
import math
import sys

mode, seed, n, ntoy, want = sys.argv[1:6]
FIELDS = {
    "nll": ["mode", "root", "runtime", "seed", "n", "mean", "tau_hat", "tau_hat_default", "err_half",
            "err_default", "errordef_default", "errordef_set"],
    "eff": ["mode", "root", "runtime", "seed", "n", "ntoy", "eps", "err_formula", "err_trap", "err_teff",
            "err_formula_mean", "err_trap_mean", "toy_mean", "toy_spread"],
}[mode]


def die(msg):
    sys.exit(f"check_bench {mode}: {msg}")


tok = sys.stdin.read().split()
if not tok or tok[0] != "ROOTBENCH":
    die("record does not start with ROOTBENCH")
kv = {}
for t in tok[1:]:
    k, eq, v = t.partition("=")
    if not eq or not k or not v:
        die(f"token '{t}' is not key=value")
    if k in kv:
        die(f"field {k} given twice")
    kv[k] = v
if sorted(kv) != sorted(FIELDS):
    die(f"fields {sorted(kv)} != {sorted(FIELDS)}")
if kv["mode"] != mode:
    die(f"mode {kv['mode']} != {mode}")
if kv["root"] != want:
    die(f"executable built against ROOT headers {kv['root']}, expected {want}")
if kv["runtime"] != want:
    die(f"executable loaded ROOT library {kv['runtime']}, expected {want}")
for k, v in (("seed", seed), ("n", n)) + ((("ntoy", ntoy),) if mode == "eff" else ()):
    if not kv[k].isdigit() or int(kv[k]) != int(v):
        die(f"{k}={kv[k]}, asked {v}")
x = {}
for k in FIELDS[5:] if mode == "nll" else FIELDS[6:]:
    try:
        x[k] = float(kv[k])
    except ValueError:
        die(f"{k}={kv[k]} is not a number")
    if not math.isfinite(x[k]):
        die(f"{k}={kv[k]} is not finite")

bad = []
if mode == "nll":
    N = int(n)
    analytic = x["mean"] / math.sqrt(N)
    r_est = x["tau_hat"] / x["mean"] - 1
    r_err = x["err_half"] / analytic - 1
    ratio = x["err_default"] / x["err_half"]
    if min(x["mean"], x["tau_hat"], x["err_half"], x["err_default"]) <= 0:
        bad.append("a lifetime or an error is not positive")
    if abs(r_est) >= 1e-5: bad.append(f"tau_hat {x['tau_hat']} is not the sample mean {x['mean']}")
    if abs(x["tau_hat_default"] / x["mean"] - 1) >= 1e-5:
        bad.append(f"default-level fit estimate {x['tau_hat_default']} is not the sample mean")
    if x["errordef_set"] != 0.5: bad.append(f"error level set to {x['errordef_set']}, not 0.5")
    if abs(r_err) >= 1e-3: bad.append(f"error {x['err_half']} vs analytic {analytic:.6g} ({r_err:+.2e})")
    if x["errordef_default"] != 1: bad.append(f"default error level {x['errordef_default']}, documented 1")
    if abs(ratio / math.sqrt(2) - 1) >= 1e-3: bad.append(f"default/0.5 error ratio {ratio:.5f}, not sqrt(2)")
    summary = (f"nll tau_hat={x['tau_hat']:.6f} (mean {x['mean']:.6f}), error {x['err_half']:.6f} vs "
               f"mean/sqrt(N) {analytic:.6f} ({r_err:+.1e}); default error level 1 gives {ratio:.4f}x")
else:
    T, N = int(ntoy), int(n)
    # absolute anchor, fixed by the generator alone: weights exp(G(0, 0.7)) independent of a
    # pass probability 0.66, so Var(eps) = p(1-p) exp(sigma^2) / N (large N)
    P, SIG = 0.66, 0.7
    anchor = math.sqrt(P * (1 - P) * math.exp(SIG ** 2) / N)
    tol = 4 / math.sqrt(2 * T)                     # relative precision of a T-toy spread, x4
    r_sa = x["toy_spread"] / anchor - 1
    r_fa = x["err_formula_mean"] / anchor - 1
    r_te = x["err_teff"] / x["err_formula"] - 1
    r_tr = x["err_trap_mean"] / x["toy_spread"]
    if min(x["err_formula"], x["err_trap"], x["err_teff"], x["err_formula_mean"], x["err_trap_mean"],
           x["toy_spread"]) <= 0:
        bad.append("an error is not positive")
    if not 0 < x["eps"] < 1: bad.append(f"eps {x['eps']} outside (0, 1)")
    if abs(x["toy_mean"] - P) >= 5 * anchor / math.sqrt(T) + 0.001:
        bad.append(f"toy mean {x['toy_mean']:.5f} is not the generator's {P} (selection changed?)")
    if abs(r_sa) >= tol: bad.append(f"toy spread {x['toy_spread']:.6g} vs analytic {anchor:.6g} ({r_sa:+.3f}, allowed {tol:.3f})")
    if abs(r_fa) >= 0.01: bad.append(f"formula {x['err_formula_mean']:.6g} vs analytic {anchor:.6g} ({r_fa:+.4f}, allowed 0.01)")
    if abs(r_te) >= 1e-6: bad.append(f"TEfficiency {x['err_teff']:.8g} != formula {x['err_formula']:.8g}")
    if r_tr < 1.3 or x["err_trap"] / x["err_formula"] < 1.3:
        bad.append(f"trap formula only {r_tr:.3f}x the toy spread; the trap no longer shows")
    summary = (f"eff eps={x['eps']:.5f}; analytic SD {anchor:.6f}: toy spread {x['toy_spread']:.6f} ({r_sa:+.3f}, "
               f"allowed {tol:.3f}), formula {x['err_formula_mean']:.6f} ({r_fa:+.4f}, allowed 0.01); "
               f"TEfficiency = formula ({r_te:+.0e}); trap {r_tr:.2f}x too large")
if bad:
    die("; ".join(bad))
print(f"verify_root: {summary}", file=sys.stderr)
print(f"GATE PASS {mode}")
