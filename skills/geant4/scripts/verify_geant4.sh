#!/bin/bash
# verify_geant4.sh: check that this machine's Geant4 is usable and that the skill's traps
# behave as the skill says. Prints VERIFY OK on stdout on success; every failure prints
# VERIFY FAIL and its reason on stderr and exits non-zero.
#
#   1. g4check.py --selftest     the static checks fire on their own cases only
#   2. data and build            the data files each case needs exist; examples/bench is built in a
#                                fresh directory against THE SAME Geant4 that install_geant4.sh
#                                reported, and the executable's compiled-in version must match it
#   3. he3   3He(n,p) at 0.0253 eV through a 2 cm, 4 atm, 293.15 K cell, f = 1 - exp(-n sigma L):
#            library    sigma = 5318.5 b (G4NDL 4.7.1 at 293 K)  -> 0.65533, |f - ref| <= 4 stat + 0.0002
#            published  sigma = 5333 +- 7 b (thermal value)       -> 0.65633, |f - ref| <= 4 stat + 0.0015
#            The 0.15% between them is the evaluated data, not the transport. The library check is
#            applied only with G4NDL 4.7.x; the published check always. At least 200000 events.
#   4. co60  the trap itself, a decay counted only when the 60Ni daughter is produced.
#            Threshold raised to 1e60 y: 200/200 must decay.
#            Default threshold: 0/200 is the documented trap. 200/200 means this Geant4 changed
#            the default (reported, not a failure). Anything in between is a broken install.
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

# --- data: the env var, else what geant4-config says; then the exact files the cases read
dataset () {  # $1 = env var name -> path
  local v="${!1:-}"
  [ -n "$v" ] || v="$("$PREFIX/bin/geant4-config" --datasets 2>/dev/null | awk -v n="$1" '$2==n{print $3}')"
  printf '%s' "$v"
}
NDL="$(dataset G4NEUTRONHPDATA)"; RDM="$(dataset G4RADIOACTIVEDATA)"
LEV="$(dataset G4LEVELGAMMADATA)"; ENS="$(dataset G4ENSDFSTATEDATA)"
[ -s "$NDL/Inelastic/CrossSection/2_3_Helium.z" ] || [ -s "$NDL/Inelastic/CrossSection/2_3_Helium" ] \
  || fail "3He neutron data missing under G4NEUTRONHPDATA='$NDL'"
[ -s "$RDM/z27.a60" ] || fail "60Co decay file missing: G4RADIOACTIVEDATA='$RDM'"
[ -d "$LEV" ] && [ -n "$(ls -A "$LEV" 2>/dev/null)" ] || fail "G4LEVELGAMMADATA empty or missing ('$LEV')"
[ -d "$ENS" ] && [ -n "$(ls -A "$ENS" 2>/dev/null)" ] || fail "G4ENSDFSTATEDATA empty or missing ('$ENS')"
export G4NEUTRONHPDATA="$NDL" G4RADIOACTIVEDATA="$RDM" G4LEVELGAMMADATA="$LEV" G4ENSDFSTATEDATA="$ENS"
NDLVER="$(basename "$NDL")"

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
RES_N=""; RES_R=""
run () {  # mode nev seed [threshold] -> sets RES_N RES_R; call directly, never inside $(...)
  local mode="$1" nev="$2" seed="$3" thr="${4:-0}" rc lines parsed
  NRUN=$((NRUN + 1))
  local L="$B/run$NRUN-$mode.log"
  set +e; (cd "$B" && "$EXE" "$mode" "$nev" "$seed" "$thr") >"$L" 2>"$L.err"; rc=$?; set -e
  [ $rc -eq 0 ] || { tail -20 "$L.err" >&2; fail "g4bench $mode exited $rc (log $L)"; }
  lines="$(grep -c '^G4BENCH ' "$L" || true)"
  [ "$lines" = 1 ] || fail "g4bench $mode: $lines result records, expected 1 (log $L)"
  parsed="$(grep '^G4BENCH ' "$L" | python3 "$HERE/parse_bench.py" "$mode" "$nev" "$seed" "$thr" "$WANT")" \
    || fail "g4bench $mode: malformed result (log $L)"
  read -r RES_N RES_R <<<"$parsed"
}

SEED="${G4V_SEED:-12345}"
NEV="${G4V_NEV_HE3:-1000000}"
[[ "$NEV" =~ ^[0-9]+$ ]] && [ "$NEV" -ge 200000 ] || fail "G4V_NEV_HE3=$NEV: at least 200000 events are needed"
run he3 "$NEV" "$SEED"; n="$RES_N"; r="$RES_R"
HE3="$(python3 - "$n" "$r" "$NDLVER" <<'EOF'
import math, sys
n, r, ndl = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
f = r / n
e = math.sqrt(f * (1 - f) / n)
dens = 4 * 101325.0 / (1.380649e-23 * 293.15) * 1e-6           # atoms/cm3
pred = lambda s: 1 - math.exp(-dens * s * 1e-24 * 2.0)
pub, lib = pred(5333.0), pred(5318.5)
ok_pub = abs(f - pub) <= 4 * e + 0.0015
lib_on = "4.7" in ndl
ok_lib = (abs(f - lib) <= 4 * e + 0.0002) if lib_on else True
print(f"verify_geant4: he3 {f:.5f} +- {e:.5f} ({r}/{n}); library {lib:.5f} "
      f"({'checked' if lib_on else 'not checked, data ' + ndl}), published {pub:.5f}", file=sys.stderr)
if not ok_pub: print("published", file=sys.stderr)
if not ok_lib: print("library", file=sys.stderr)
print(f"{f:.6f}" if ok_pub and ok_lib else "FAIL")
EOF
)" || fail "he3 comparison"
[ "$HE3" != FAIL ] || fail "he3: fraction outside the window (see the line above)"

run co60 200 "$SEED" 0;    r0="$RES_R"
run co60 200 "$SEED" 1e60; r1="$RES_R"
[ "$r1" = 200 ] || fail "co60 with the threshold raised: $r1 of 200 produced 60Ni (expected all; decay data broken?)"
case "$r0" in
  0)   log "co60 trap present: default threshold 0/200 decays, raised threshold 200/200"; TRAP=present ;;
  200) log "co60: the default threshold decays 200/200 in Geant4 $VER, so the default changed; the rule is now harmless"; TRAP="absent-in-$VER" ;;
  *)   fail "co60 default threshold: $r0/200 decays, neither the documented 0 nor a changed default" ;;
esac
echo "VERIFY OK geant4=$VER he3_fraction=$HE3 co60_trap=$TRAP"
