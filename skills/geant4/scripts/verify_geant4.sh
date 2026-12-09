#!/bin/bash
# verify_geant4.sh: check that this machine's Geant4 is usable and that the skill's traps
# behave as the skill says. Prints VERIFY OK on success, exits non-zero otherwise.
#
#   1. g4check.py --selftest           the static checks fire on their own cases only
#   2. build examples/bench             a fresh build directory, every time
#   3. he3   3He(n,p) at 0.0253 eV through a 2 cm, 4 atm, 293.15 K cell. Published anchor:
#            f = 1 - exp(-n sigma L), sigma = 5333 +- 7 b, n = P/(kT) -> 0.65633.
#            Pass: |f - 0.65633| <= 4 * stat + 0.0005 (the 7 b uncertainty).
#   4. co60  the trap itself. Default threshold: 0 decays (60Co, 5.27 y, is never decayed).
#            Threshold raised to 1e60 y: every primary decays. If the default case decays,
#            this Geant4 changed the default; the skill's rule is then harmless, not wrong,
#            and the run says so instead of failing.
#
# Env: G4V_NEV_HE3 (default 200000), G4V_SEED (default 12345), G4V_KEEP=1 keeps the build dir.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SKILL="$(cd "$HERE/.." && pwd)"
log () { echo "verify_geant4: $*" >&2; }
fail () { echo "VERIFY FAIL: $*"; exit 1; }

python3 "$HERE/g4check.py" --selftest >/dev/null || fail "g4check selftest"
log "g4check selftest OK"

out="$("$HERE/install_geant4.sh")" || fail "install_geant4.sh"
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_ENV=//p' | tail -1)"
VER="$(printf '%s\n' "$out" | sed -n 's/^GEANT4_VERSION=//p' | tail -1)"
# shellcheck disable=SC1090
if [ -n "$ENVSH" ]; then set +u; . "$ENVSH" >/dev/null 2>&1; set -u; fi
log "Geant4 $VER"

B="$(mktemp -d "${TMPDIR:-/tmp}/g4bench.XXXXXX")"
[ "${G4V_KEEP:-0}" = 1 ] || trap 'rm -rf "$B"' EXIT
cmake -S "$SKILL/examples/bench" -B "$B" -DCMAKE_BUILD_TYPE=Release >"$B/cmake.log" 2>&1 || { tail -20 "$B/cmake.log"; fail "cmake"; }
cmake --build "$B" -j 4 >"$B/build.log" 2>&1 || { tail -30 "$B/build.log"; fail "build"; }
EXE="$B/g4bench"; [ -x "$EXE" ] || fail "no executable"
log "built $EXE"

run () {  # args -> the G4BENCH line; a nonzero exit or a missing line fails
  local o rc
  set +e; o="$(cd "$B" && "$EXE" "$@" 2>"$B/stderr.log")"; rc=$?; set -e
  [ $rc -eq 0 ] || { tail -20 "$B/stderr.log"; fail "g4bench $* exited $rc"; }
  printf '%s\n' "$o" | grep '^G4BENCH ' | tail -1
}
field () { printf '%s\n' "$1" | tr ' ' '\n' | sed -n "s/^$2=//p"; }

SEED="${G4V_SEED:-12345}"
NEV="${G4V_NEV_HE3:-200000}"
L="$(run he3 "$NEV" "$SEED")"; [ -n "$L" ] || fail "he3: no result line"
f="$(field "$L" fraction)"; e="$(field "$L" err)"; n="$(field "$L" nev)"
[ "$n" = "$NEV" ] || fail "he3: ran $n events, asked $NEV"
python3 - "$f" "$e" <<'EOF' || fail "he3: fraction $f +- $e outside 0.65633 +- (4 stat + 0.0005)"
import math, sys
f, e = float(sys.argv[1]), float(sys.argv[2])
P, kB, T, L, s = 4 * 101325.0, 1.380649e-23, 293.15, 2.0, 5333e-24   # SI for n, then cm
n = P / (kB * T) * 1e-6
ref = 1 - math.exp(-n * s * L)
d = abs(f - ref)
print(f"verify_geant4: he3 {f:.5f} +- {e:.5f}, analytic {ref:.5f}, |diff| {d:.5f}", file=sys.stderr)
sys.exit(0 if d <= 4 * e + 0.0005 else 1)
EOF

L0="$(run co60 200 "$SEED" 0)"; L1="$(run co60 200 "$SEED" 1e60)"
r0="$(field "$L0" reacted)"; r1="$(field "$L1" reacted)"
[ "$r1" = 200 ] || fail "co60 with the threshold raised: $r1 of 200 decayed (expected all)"
if [ "$r0" = 0 ]; then
  log "co60 trap present: default threshold 0/200 decays, raised threshold 200/200"
  TRAP="present"
else
  log "co60: default threshold decays $r0/200 in Geant4 $VER, so the default has changed; the rule is now harmless"
  TRAP="absent-in-$VER"
fi
echo "VERIFY OK geant4=$VER he3_fraction=$f co60_trap=$TRAP"
