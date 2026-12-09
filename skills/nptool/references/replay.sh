#!/bin/bash
# replay.sh: break each guard of verify_nptool.sh on a scratch copy and show that it fires.
#   references/replay.sh        (uses the installed NPTool; 200000 events per run; ~10 minutes)
# Every case states the verdict it expects; the script exits 1 if any case surprises it or if
# an edit meant to break something did not apply.
set -u
SK="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d "${TMPDIR:-/tmp}/npreplay.XXXXXX")"
trap 'rm -rf "$W"' EXIT
export NP_V_NEV=200000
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
  "$W/sk/scripts/verify_nptool.sh" >"$W/o" 2>"$W/e"; rc=$?
  got="$(grep -h 'VERIFY' "$W/o" "$W/e" | tail -1 | cut -c1-160)"
  if { [ "$expect" = FAIL ] && [ $rc -ne 0 ]; } || { [ "$expect" = OK ] && [ $rc -eq 0 ] && grep -q '^VERIFY OK' "$W/o"; }; then
    printf 'as expected  %-40s %s\n' "$label" "$got"
  else
    printf 'UNEXPECTED   %-40s rc=%s %s (wanted %s)\n' "$label" "$rc" "$got" "$expect"; BAD=$((BAD + 1))
  fi
}
broken () { printf 'UNEXPECTED   %-40s %s\n' "$1" "the edit did not apply"; BAD=$((BAD + 1)); }
E="$W/sk/examples/bench"; S="$W/sk/scripts"

copy; edit "$S/reference.py" 'HALF = 25.0 ' 'HALF = 24.0 ' && case_ FAIL "alpha reference for a 48 mm square" || broken "half size"
copy; edit "$E/dp.detector" ' THETA= 130 deg' ' THETA= 120 deg' && case_ FAIL "dp detector moved to 120 deg" || broken "dp angle"
copy; edit "$E/alpha.source" 'Particle= alpha' 'Particle= proton' && case_ FAIL "alpha source emits protons" || broken "source particle"
copy; edit "$E/sssdarray.detector" $'SSSDArray\nSSSD' $'SSSDArray\n% comment\nSSSD' && case_ FAIL "trap deck with a comment line (SSSD built)" || broken "trap comment"
copy; edit "$E/project.config" ' EnergyLoss= NPTOOL_INPUTS_ENERGYLOSS' '' && case_ FAIL "project.config without EnergyLoss" || broken "project.config"
copy; edit "$S/check_np.py" '        if not abs(f - r) <= allowed:' '        if False:' && case_ FAIL "fraction gate disabled alone" || broken "frac gate"
copy; : > "$S/check_np.py"; [ ! -s "$S/check_np.py" ] && case_ FAIL "check_np.py emptied" || broken "check_np emptied"
copy; : > "$S/npcheck.py"; [ ! -s "$S/npcheck.py" ] && case_ FAIL "npcheck.py emptied" || broken "npcheck emptied"
copy; case_ OK "restored suite"
echo "replay: $BAD unexpected"
[ $BAD -eq 0 ]
