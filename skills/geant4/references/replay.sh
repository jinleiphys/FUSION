#!/bin/bash
# replay.sh: break each guard of verify_geant4.sh on a scratch copy and show that it fires.
#   references/replay.sh        (uses the installed Geant4; 200000 he3 events per run; minutes)
# Every case states the verdict it expects; the script exits 1 if any case surprises it or if
# an edit meant to break something did not apply.
set -u
SK="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d "${TMPDIR:-/tmp}/g4replay.XXXXXX")"
trap 'rm -rf "$W"' EXIT
export G4V_NEV_HE3=200000
BAD=0
copy () { rm -rf "$W/sk"; cp -R "$SK" "$W/sk"; }
edit () {  # file old new: replace exactly once, or report that the edit did not apply
  python3 - "$@" <<'EOF'
import sys; p, a, b = sys.argv[1:4]; s = open(p).read()
if s.count(a) != 1: sys.exit(f"EDIT DID NOT APPLY: {a[:60]}")
open(p, "w").write(s.replace(a, b))
EOF
}
case_ () {  # expect(FAIL|OK) label
  local expect="$1" label="$2" rc got
  "$W/sk/scripts/verify_geant4.sh" >"$W/o" 2>"$W/e"; rc=$?
  got="$(grep -h 'VERIFY' "$W/o" "$W/e" | tail -1 | cut -c1-160)"
  if { [ "$expect" = FAIL ] && [ $rc -ne 0 ]; } || { [ "$expect" = OK ] && [ $rc -eq 0 ] && grep -q '^VERIFY OK' "$W/o"; }; then
    printf 'as expected  %-42s %s\n' "$label" "$got"
  else
    printf 'UNEXPECTED   %-42s rc=%s %s (wanted %s)\n' "$label" "$rc" "$got" "$expect"; BAD=$((BAD + 1))
  fi
}
broken () { printf 'UNEXPECTED   %-42s %s\n' "$1" "the edit did not apply"; BAD=$((BAD + 1)); }
B="$W/sk/examples/bench/g4bench.cc"; S="$W/sk/scripts"
# a data directory swapped in by the test must survive env.sh's activation hooks, which reset
# the G4*DATA variables: the copy re-applies OVR_LEV after sourcing
scaffold () { edit "$S/verify_geant4.sh" 'if [ -n "$ENVSH" ]; then set +u; . "$ENVSH" >/dev/null 2>&1; set -u; fi' \
  'if [ -n "$ENVSH" ]; then set +u; . "$ENVSH" >/dev/null 2>&1; set -u; fi; [ -n "${OVR_LEV:-}" ] && export G4LEVELGAMMADATA="$OVR_LEV"'; }

copy; edit "$B" 'if (thresholdYears > 0)' 'if (true)' && edit "$B" 'SetTimeThresholdForRadioactiveDecay(thresholdYears * year)' 'SetTimeThresholdForRadioactiveDecay(1e60 * year)' \
  && case_ FAIL "co60 default arm raised too" || broken "default arm"
copy; edit "$B" 'const double P = 4. * atmosphere' 'const double P = 3. * atmosphere' && case_ FAIL "he3 cell at 3 atm" || broken "3 atm"
copy; mkdir -p "$W/pe"; echo x > "$W/pe/README"; scaffold && OVR_LEV="$W/pe" case_ FAIL "level data: README only" || broken "scaffold"
copy; edit "$S/check_g4.py" '    if not abs(f - pub) <= 4 * e + 0.0015:' '    if False:' && case_ FAIL "he3 fraction gate disabled alone" || broken "frac gate"
copy; edit "$S/check_g4.py" '    if c1 < 194:' '    if False:' && case_ FAIL "cascade gate disabled alone" || broken "cascade gate"
copy; : > "$S/check_g4.py"; [ ! -s "$S/check_g4.py" ] && case_ FAIL "check_g4.py emptied" || broken "check_g4 emptied"
copy; : > "$S/g4check.py"; [ ! -s "$S/g4check.py" ] && case_ FAIL "g4check.py emptied" || broken "g4check emptied"
copy; case_ OK "restored suite"
echo "replay: $BAD unexpected"
[ $BAD -eq 0 ]
