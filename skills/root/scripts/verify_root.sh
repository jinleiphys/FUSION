#!/bin/bash
# verify_root.sh: check that this machine's ROOT is usable and that the skill's two traps
# behave as the skill says. Prints VERIFY OK on stdout on success; every failure prints
# VERIFY FAIL and its reason on stderr and exits non-zero.
#
#   1. rootcheck.py --selftest   the static checks fire on their own cases only
#   2. build                     examples/bench/rootbench.cc compiled in a fresh directory with
#                                the root-config of THE SAME ROOT install_root.sh reported; the
#                                executable's compiled-in version must match it
#   3. nll   unbinned exponential-lifetime fit through ROOT::Math::Minimizer (Minuit2), 1000
#            events. Analytic: estimate = sample mean, error = mean/sqrt(N).
#            With SetErrorDef(0.5): |tau_hat/mean - 1| < 1e-5, |err/(mean/sqrt N) - 1| < 1e-3.
#            With the default: the minimizer must report error level 1 and an error sqrt(2)
#            times larger (to 1e-3), which is the trap.
#   4. eff   weighted efficiency, 2000 events with log-normal weights, against the spread of
#            eps over 4000 toy experiments (independent of any error formula):
#            the formula averaged over the toys within 4/sqrt(2*NTOY) (4.5%) of the spread;
#            TEfficiency (weighted, normal approximation) equal to the formula to 1e-6;
#            the trap sqrt(sum_pass w^2)/sum w at least 1.3 times the spread (measured 1.7).
#
# Env: R_V_SEED (default 12345), R_V_KEEP=1 keeps the build directory and the logs.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SKILL="$(cd "$HERE/.." && pwd)"
log () { echo "verify_root: $*" >&2; }
fail () { echo "VERIFY FAIL: $*" >&2; exit 1; }

# self-tests: each must exit 0 AND end with its own all-passed line, so an emptied file fails
selftest () {  # script expected-prefix
  local out last
  out="$(python3 "$HERE/$1" --selftest 2>&1)" || { printf '%s\n' "$out" | grep -v '^PASS' >&2; fail "$1 --selftest"; }
  last="$(printf '%s\n' "$out" | tail -1)"
  [[ "$last" =~ ^$2\ OK\ ([0-9]+)/([0-9]+)$ ]] && [ "${BASH_REMATCH[1]}" = "${BASH_REMATCH[2]}" ] \
    && [ "${BASH_REMATCH[1]}" -ge "$3" ] || fail "$1 --selftest did not report '$2 OK n/n' with n >= $3 (got '$last')"
  log "$last ($1)"
}
selftest rootcheck.py SELFTEST 53
selftest check_bench.py "GATE SELFTEST" 22

out="$("$HERE/install_root.sh")" || fail "install_root.sh"
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^ROOT_ENV=//p' | tail -1)"
VER="$(printf '%s\n' "$out" | sed -n 's/^ROOT_VERSION=//p' | tail -1)"
PREFIX="$(printf '%s\n' "$out" | sed -n 's/^ROOT_PREFIX=//p' | tail -1)"
# shellcheck disable=SC1090
if [ -n "$ENVSH" ]; then set +u; . "$ENVSH" >/dev/null 2>&1; set -u; fi
[[ "$VER" =~ ^[0-9]+\.[0-9]+[./][0-9]+$ ]] || fail "installer reported a malformed ROOT version '$VER'"
RC="$PREFIX/bin/root-config"
[ -n "$PREFIX" ] && [ -x "$RC" ] || fail "installer reported no usable prefix ('$PREFIX')"
[ "$("$RC" --version)" = "$VER" ] || fail "root-config in $PREFIX does not report $VER"
log "ROOT $VER at $PREFIX"

INC="$("$RC" --incdir)"
case "$(cd "$INC" 2>/dev/null && pwd -P)/" in "$(cd "$PREFIX" && pwd -P)/"*) : ;;
  *) fail "root-config --incdir ($INC) is not inside $PREFIX" ;; esac
[ -f "$INC/RVersion.h" ] || fail "no RVersion.h in $INC"
# the flags used to compile must name that same directory
case " $("$RC" --cflags) " in *" -I$INC "*) : ;; *) fail "root-config --cflags does not use $INC" ;; esac
# headers and libraries must come from this prefix only, not from the caller's search paths
unset CPATH CPLUS_INCLUDE_PATH C_INCLUDE_PATH LIBRARY_PATH
B="$(mktemp -d "${TMPDIR:-/tmp}/rootbench.XXXXXX")"
if [ "${R_V_KEEP:-0}" = 1 ]; then log "keeping $B"; else trap 'rm -rf "$B"' EXIT; fi
# shellcheck disable=SC2046
"$("$RC" --cxx)" -O2 $("$RC" --cflags) "$SKILL/examples/bench/rootbench.cc" $("$RC" --libs) -lMinuit2 \
  -o "$B/rootbench" >"$B/build.log" 2>&1 || { tail -30 "$B/build.log" >&2; fail "build"; }
# ROOT_VERSION_CODE = (major<<16) + (minor<<8) + patch
WANT="$(printf '%s' "$VER" | awk -F'[./]' '{printf "%d", $1*65536 + $2*256 + $3}')"
log "built $B/rootbench"

SEED="${R_V_SEED:-12345}"
[[ "$SEED" =~ ^[1-9][0-9]{0,9}$ ]] && [ "$SEED" -le 4294967295 ] \
  || fail "R_V_SEED must be an integer in [1, 2^32-1] (TRandom3: 0 means random, larger values wrap)"
NRUN=0
REC=""
run () {  # args... -> sets REC to the one ROOTBENCH record; call directly, never inside $(...)
  local rc lines L
  NRUN=$((NRUN + 1)); L="$B/run$NRUN-$1.log"
  set +e; "$B/rootbench" "$@" >"$L" 2>"$L.err"; rc=$?; set -e
  [ $rc -eq 0 ] || { tail -20 "$L.err" >&2; fail "rootbench $1 exited $rc (log $L)"; }
  lines="$(grep -c '^ROOTBENCH ' "$L" || true)"
  [ "$lines" = 1 ] || { tail -5 "$L.err" >&2; fail "rootbench $1: $lines result records, expected 1 (log $L)"; }
  REC="$(grep '^ROOTBENCH ' "$L")"
}

gate () {  # mode seed n ntoy: check_bench.py must exit 0 AND print exactly "GATE PASS <mode>"
  local verdict rc
  set +e; verdict="$(python3 "$HERE/check_bench.py" "$@" "$WANT" <<<"$REC" 2>"$B/gate.err")"; rc=$?; set -e
  if [ $rc -eq 0 ] && [ "$verdict" = "GATE PASS $1" ]; then cat "$B/gate.err" >&2
  else echo "record: $REC" >&2; fail "$(cat "$B/gate.err") (gate exit $rc, verdict '$verdict')"; fi
}
run nll "$SEED" 1000;      gate nll "$SEED" 1000 0
run eff "$SEED" 2000 4000; gate eff "$SEED" 2000 4000
echo "VERIFY OK root=$VER nll=pass eff=pass"
