#!/bin/bash
# replay.sh: break each guard of verify_root.sh on a scratch copy and show that it fires.
#   references/replay.sh            (ROOT must be reachable as verify_root.sh would find it)
# Every case states the verdict it expects; the script prints what it saw and exits 1 if any
# case did not behave as expected, or if an edit meant to break something did not apply.
set -u
SK="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d "${TMPDIR:-/tmp}/rootreplay.XXXXXX")"
trap 'rm -rf "$W"' EXIT
BAD=0
copy () { rm -rf "$W/sk"; cp -R "$SK" "$W/sk"; }
edit () {  # file old new: replace exactly once, or report that the edit did not apply
  python3 - "$@" <<'EOF'
import sys; p, a, b = sys.argv[1:4]; s = open(p).read()
if s.count(a) != 1: sys.exit(f"EDIT DID NOT APPLY: {a[:60]}")
open(p, "w").write(s.replace(a, b))
EOF
}
case_ () {  # expect(FAIL|OK) label: run the copied verifier, compare with the expectation
  local expect="$1" label="$2" rc got
  "$W/sk/scripts/verify_root.sh" >"$W/o" 2>"$W/e"; rc=$?
  got="$(grep -h 'VERIFY' "$W/o" "$W/e" | tail -1 | cut -c1-150)"
  if { [ "$expect" = FAIL ] && [ $rc -ne 0 ]; } || { [ "$expect" = OK ] && [ $rc -eq 0 ] && grep -q '^VERIFY OK' "$W/o"; }; then
    printf 'as expected  %-44s %s\n' "$label" "$got"
  else
    printf 'UNEXPECTED   %-44s rc=%s %s (wanted %s)\n' "$label" "$rc" "$got" "$expect"; BAD=$((BAD + 1))
  fi
}
broken () { printf 'UNEXPECTED   %-44s %s\n' "$1" "the edit did not apply"; BAD=$((BAD + 1)); }
B="$W/sk/examples/bench/rootbench.cc"
C="$W/sk/scripts/check_bench.py"

copy; edit "$B" 'if (k == 0) m->SetErrorDef(0.5);' 'if (k == 0) m->SetErrorDef(1.0);' && case_ FAIL "nll fitted at the default level" || broken "nll fitted at the default level"
copy; edit "$B" 's.formula = std::sqrt((1 - s.eps) * (1 - s.eps) * sw2p + s.eps * s.eps * sw2f) / sw;' 's.formula = std::sqrt(sw2p) / sw;' && case_ FAIL "eff formula replaced by the trap" || broken "eff formula replaced by the trap"
copy; edit "$B" 'te->SetStatisticOption(TEfficiency::kFNormal);' 'te->SetStatisticOption(TEfficiency::kBUniform);' && case_ FAIL "TEfficiency statistic changed" || broken "TEfficiency statistic changed"
copy; edit "$B" 'const double w = std::exp(rng.Gaus(0., 0.7));' 'const double w = 1.0;' && case_ FAIL "unit weights (physics removed)" || broken "unit weights"
copy; edit "$B" 'const bool pass = rng.Uniform() < 0.66;' 'const bool pass = rng.Uniform() < 0.80;' && case_ FAIL "pass probability 0.80" || broken "pass probability 0.80"
copy; edit "$B" 'std::printf("ROOTBENCH mode=nll' 'std::printf("ROOTBENCH mode=nll seed=1' && case_ FAIL "duplicate field in the record" || broken "duplicate field"
copy; edit "$B" 'seed, n, mean, est[0], est[1], err[0], err[1]' 'seed, n, -mean, -est[0], est[1], -err[0], -err[1]' && case_ FAIL "negative lifetime and errors" || broken "negative values"
copy; edit "$B" 'seed, n, mean, est[0], est[1], err[0], err[1]' 'seed, n, mean, est[0], 500., err[0], err[1]' && case_ FAIL "default-level estimate wrong" || broken "default-level estimate"
copy; : > "$C"; [ ! -s "$C" ] && case_ FAIL "check_bench.py emptied" || broken "check_bench.py emptied"
copy; edit "$W/sk/scripts/rootcheck.py" 'if (MINIMIZER.search(body)' 'if (False and MINIMIZER.search(body)' && case_ FAIL "rootcheck NLL check disabled" || broken "rootcheck NLL check disabled"
# second Codex pass: every gate and recogniser must be caught on its own
copy; edit "$C" 'if abs(r_fa) >= 0.005:' 'if False:' && case_ FAIL "formula gate disabled alone" || broken "formula gate"
copy; edit "$C" 'if abs(x["toy_mean"] - P) >= 5 * se_mean:' 'if False:' && case_ FAIL "toy-mean gate disabled alone" || broken "toy-mean gate"
copy; edit "$C" '        if off:' '        if False:' && case_ FAIL "regression pin disabled alone" || broken "pin"
copy; edit "$W/sk/scripts/rootcheck.py" '    if UP_DEF.search(body):' '    if False:' && case_ FAIL "rootcheck Up() recogniser disabled" || broken "Up() recogniser"
copy; : > "$W/sk/scripts/rootcheck.py"; [ ! -s "$W/sk/scripts/rootcheck.py" ] && case_ FAIL "rootcheck.py emptied" || broken "rootcheck.py emptied"
copy; edit "$B" '  const double spread = ' '  const double spread = fm; (void)' && case_ FAIL "toy spread replaced by the formula" || broken "spread := formula"
copy; edit "$B" '  s.trap = std::sqrt(sw2p) / sw;' '  s.trap = std::sqrt(sw2p) / sw * 100; s.formula *= 100;' && case_ FAIL "first-sample errors x100" || broken "x100"
# the same physics changes at another seed, where the regression pin does not apply
export R_V_SEED=7
copy; edit "$B" 'const double w = std::exp(rng.Gaus(0., 0.7));' 'const double w = 1.0;' && case_ FAIL "unit weights, seed 7 (no pin)" || broken "unit weights seed 7"
copy; edit "$B" 'const bool pass = rng.Uniform() < 0.66;' 'const bool pass = rng.Uniform() < 0.6618;' && case_ FAIL "pass probability 0.6618, seed 7 (no pin)" || broken "p 0.6618 seed 7"
copy; case_ OK "clean, seed 7"
unset R_V_SEED
copy; case_ OK "restored suite"

R='ROOTBENCH mode=nll root=403460 runtime=403460 seed=7 n=1000 mean=2 tau_hat=2 tau_hat_default=2 err_half=0.0632455532 err_default=0.0894427191 errordef_default=1 errordef_set=0.5'
P="$SK/scripts/check_bench.py"
chk () {  # expect label record-transform
  local expect="$1" label="$2" out rc
  out="$(python3 "$P" nll 7 1000 0 403460 <<<"$3" 2>&1)"; rc=$?
  if { [ "$expect" = FAIL ] && [ $rc -ne 0 ]; } || { [ "$expect" = OK ] && [ $rc -eq 0 ]; }; then
    printf 'as expected  %-44s %s\n' "$label" "$(printf '%s' "$out" | tail -1 | cut -c1-90)"
  else printf 'UNEXPECTED   %-44s rc=%s %s\n' "$label" "$rc" "$out"; BAD=$((BAD + 1)); fi
}
chk OK   "parser: clean record" "$R"
chk FAIL "parser: bare token" "$R junk"
chk FAIL "parser: headers and library disagree" "${R/runtime=403460/runtime=403461}"
chk FAIL "parser: non-finite error" "${R/err_half=0.0632455532/err_half=nan}"
echo "replay: $BAD unexpected"
[ $BAD -eq 0 ]
