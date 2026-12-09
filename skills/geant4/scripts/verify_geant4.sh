#!/bin/bash
# verify_geant4.sh: check that this machine's Geant4 is usable and that the skill's traps
# behave as the skill says. Prints VERIFY OK on stdout on success; every failure prints
# VERIFY FAIL and its reason on stderr and exits non-zero.
#
#   1. g4check.py --selftest     the static checks fire on their own cases only
#   2. data and build            the data files each case needs exist; examples/bench is built in a
#                                fresh directory against THE SAME Geant4 that install_geant4.sh
#                                reported, and the executable's compiled-in version must match it
#   3. he3   3He(n,p) at 0.0253 eV through a 2 cm, 4 atm, 293.15 K cell, against the straight-path,
#            absorption-only reference f = 1 - exp(-n sigma L) with the published thermal
#            sigma = 5333 +- 7 b -> 0.65633; pass if |f - ref| <= 4 stat + 0.0015. Geant4's own
#            sigma (5318.5 b, G4NDL 4.7.1 at 293 K) gives 0.65533 and is printed for information:
#            at 10^6 events the two are 2 standard errors apart, so this check does NOT tell the
#            two cross sections apart. It catches geometry, density, scoring and missing-data
#            errors at the 0.2% level. At least 200000 events.
#   4. co60  the trap itself. The bench prints the threshold the decay process really uses.
#            Default arm: effective threshold 1 y, 0/200 decays (the documented trap; anything
#            else fails, including a future Geant4 that changed the default: update the skill).
#            Raised arm: effective threshold >= 1e59 y, 200/200 decays producing 60Ni, and at
#            least 194/200 events with both cascade gammas (1173 and 1332 keV; measured 1997 of
#            2000), which exercises the photon-evaporation data.
#
# Env: G4V_NEV_HE3 (default 1000000, min 200000), G4V_SEED (default 12345), G4V_KEEP=1 keeps the
# build directory and the per-run logs.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SKILL="$(cd "$HERE/.." && pwd)"
log () { echo "verify_geant4: $*" >&2; }
fail () { echo "VERIFY FAIL: $*" >&2; exit 1; }

python3 "$HERE/g4check.py" --selftest >/dev/null || fail "g4check selftest"
log "g4check selftest OK"

out="$("$HERE/install_geant4.sh")" || fail "install_geant4.sh"
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_ENV=//p' | tail -1)"
VER="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_VERSION=//p' | tail -1)"
PREFIX="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_PREFIX=//p' | tail -1)"
# shellcheck disable=SC1090
if [ -n "$ENVSH" ]; then set +u; . "$ENVSH" >/dev/null 2>&1; set -u; fi
[ -n "$PREFIX" ] && [ -x "$PREFIX/bin/geant4-config" ] || fail "installer reported no usable prefix ('$PREFIX')"
[ "$("$PREFIX/bin/geant4-config" --version)" = "$VER" ] || fail "geant4-config in $PREFIX does not report $VER"
log "Geant4 $VER at $PREFIX"

# --- data, resolved as Geant4 does: the env var, else $GEANT4_DATA_DIR/<data set directory>,
# else the path compiled into geant4-config; then the exact files the cases read
dataset () {  # $1 = env var name -> path
  local v="${!1:-}" c
  if [ -z "$v" ]; then
    c="$("$PREFIX/bin/geant4-config" --datasets 2>/dev/null | awk -v n="$1" '$2==n{print $3}')"
    if [ -n "${GEANT4_DATA_DIR:-}" ] && [ -n "$c" ]; then v="$GEANT4_DATA_DIR/$(basename "$c")"; else v="$c"; fi
  fi
  printf '%s' "$v"
}
have () { [ -s "$1" ] || [ -s "$1.z" ]; }
NDL="$(dataset G4NEUTRONHPDATA)"; RDM="$(dataset G4RADIOACTIVEDATA)"
LEV="$(dataset G4LEVELGAMMADATA)"; ENS="$(dataset G4ENSDFSTATEDATA)"
for k in Inelastic Elastic Capture; do
  have "$NDL/$k/CrossSection/2_3_Helium" || fail "3He $k cross section missing under G4NEUTRONHPDATA='$NDL'"
done
[ -s "$RDM/z27.a60" ] || fail "60Co decay file missing: G4RADIOACTIVEDATA='$RDM'"
[ -s "$LEV/z28.a60" ] || fail "60Ni level file missing: G4LEVELGAMMADATA='$LEV'"
[ -s "$ENS/ENSDFSTATE.dat" ] || fail "ENSDFSTATE.dat missing: G4ENSDFSTATEDATA='$ENS'"
export G4NEUTRONHPDATA="$NDL" G4RADIOACTIVEDATA="$RDM" G4LEVELGAMMADATA="$LEV" G4ENSDFSTATEDATA="$ENS"

# --- build against exactly this prefix
G4DIR=""
for d in "$PREFIX/lib/cmake/Geant4" "$PREFIX/lib64/cmake/Geant4"; do [ -f "$d/Geant4Config.cmake" ] && { G4DIR="$d"; break; }; done
[ -n "$G4DIR" ] || fail "no Geant4Config.cmake under $PREFIX"
B="$(mktemp -d "${TMPDIR:-/tmp}/g4bench.XXXXXX")"
if [ "${G4V_KEEP:-0}" = 1 ]; then log "keeping $B"; else trap 'rm -rf "$B"' EXIT; fi
cmake -S "$SKILL/examples/bench" -B "$B" -DCMAKE_BUILD_TYPE=Release -DGeant4_DIR="$G4DIR" \
  >"$B/cmake.log" 2>&1 || { tail -20 "$B/cmake.log" >&2; fail "cmake"; }
grep -q "^Geant4_DIR:[A-Z]*=$G4DIR\$" "$B/CMakeCache.txt" || fail "cmake did not use $G4DIR"
cmake --build "$B" -j 4 >"$B/build.log" 2>&1 || { tail -30 "$B/build.log" >&2; fail "build"; }
EXE="$B/g4bench"; [ -x "$EXE" ] || fail "no executable"
WANT="$(printf '%s' "$VER" | awk -F. '{printf "%d%d%d", $1, $2, $3}')"   # 11.4.3 -> 1143
log "built $EXE"

# --- one run: exactly one complete record matching the request, integers recomputed here
NRUN=0
RES_N=""; RES_R=""; RES_C=""; RES_T=""
run () {  # mode nev seed [threshold] -> sets RES_N RES_R RES_C RES_T; call directly, never inside $(...)
  local mode="$1" nev="$2" seed="$3" thr="${4:-0}" rc lines parsed
  NRUN=$((NRUN + 1))
  local L="$B/run$NRUN-$mode.log"
  set +e; (cd "$B" && "$EXE" "$mode" "$nev" "$seed" "$thr") >"$L" 2>"$L.err"; rc=$?; set -e
  [ $rc -eq 0 ] || { tail -20 "$L.err" >&2; fail "g4bench $mode exited $rc (log $L)"; }
  lines="$(grep -c '^G4BENCH ' "$L" || true)"
  [ "$lines" = 1 ] || { tail -5 "$L.err" >&2; fail "g4bench $mode: $lines result records, expected 1 (log $L)"; }
  parsed="$(grep '^G4BENCH ' "$L" | python3 "$HERE/parse_bench.py" "$mode" "$nev" "$seed" "$thr" "$WANT")" \
    || { tail -5 "$L.err" >&2; fail "g4bench $mode: malformed result (log $L)"; }
  read -r RES_N RES_R RES_C RES_T <<<"$parsed"
}

SEED="${G4V_SEED:-12345}"
NEV="${G4V_NEV_HE3:-1000000}"
[[ "$NEV" =~ ^[0-9]+$ ]] && [ "$NEV" -ge 200000 ] || fail "G4V_NEV_HE3=$NEV: at least 200000 events are needed"
run he3 "$NEV" "$SEED"; n="$RES_N"; r="$RES_R"
HE3="$(python3 - "$n" "$r" <<'EOF'
import math, sys
n, r = int(sys.argv[1]), int(sys.argv[2])
f = r / n
e = math.sqrt(f * (1 - f) / n)
dens = 4 * 101325.0 / (1.380649e-23 * 293.15) * 1e-6           # atoms/cm3
pred = lambda s: 1 - math.exp(-dens * s * 1e-24 * 2.0)
pub, lib = pred(5333.0), pred(5318.5)
ok = abs(f - pub) <= 4 * e + 0.0015
print(f"verify_geant4: he3 {f:.5f} +- {e:.5f} ({r}/{n}); reference {pub:.5f} (published sigma), "
      f"{lib:.5f} with G4NDL 4.7.1's sigma (information only)", file=sys.stderr)
print(f"{f:.6f}" if ok else "FAIL")
EOF
)" || fail "he3 comparison"
[ "$HE3" != FAIL ] || fail "he3: fraction outside the window (see the line above)"

run co60 200 "$SEED" 0;    r0="$RES_R"; c0="$RES_C"; t0="$RES_T"
run co60 200 "$SEED" 1e60; r1="$RES_R"; c1="$RES_C"; t1="$RES_T"
python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) == 1.0 else 1)' "$t0" \
  || fail "co60 default arm: the decay process uses a threshold of $t0 y, not the documented 1 y default (a changed Geant4 default, or something set it); trap 1 of the skill needs checking for Geant4 $VER"
[ "$r0" = 0 ] && [ "$c0" = 0 ] || fail "co60 default arm: $r0/200 decays and $c0 cascades at a 1 y threshold, expected 0 (the trap)"
python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) >= 1e59 else 1)' "$t1" \
  || fail "co60 raised arm: the decay process uses $t1 y, the setter did not take effect"
[ "$r1" = 200 ] || fail "co60 raised arm: $r1 of 200 produced 60Ni (expected all; decay data broken?)"
[ "$c1" -ge 194 ] || fail "co60 raised arm: only $c1 of 200 events had both 1173 and 1332 keV gammas (photon-evaporation data broken?)"
log "co60 trap present: default threshold 1 y, 0/200 decays; raised, 200/200 decays, $c1/200 with both gammas"
echo "VERIFY OK geant4=$VER he3_fraction=$HE3 co60_trap=present co60_cascade=$c1/200"
