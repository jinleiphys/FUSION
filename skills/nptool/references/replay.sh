#!/bin/bash
# replay.sh: break each guard of verify_nptool.sh on a scratch copy and show that IT fires.
#   references/replay.sh        (uses the installed NPTool; 200000 events per run, 1000000 for
#                                the case that needs the alpha statistics; ~25 minutes)
# Every case states the verdict it expects and, for a failure, a fragment of the reason; the
# script exits 1 if any case surprises it, fails for another reason, or if an edit meant to
# break something did not apply.
set -u
SK="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d "${TMPDIR:-/tmp}/npreplay.XXXXXX")"
trap 'rm -rf "$W"' EXIT
export NP_V_NEV=200000 NP_V_NEV_ALPHA=200000
BAD=0
copy () { rm -rf "$W/sk"; cp -R "$SK" "$W/sk"; }
edit () {  # file old new: replace exactly once, or report that the edit did not apply
  python3 - "$@" <<'EOF'
import sys; p, a, b = sys.argv[1:4]; s = open(p).read()
if s.count(a) != 1: sys.exit(f"EDIT DID NOT APPLY: {a[:60]}")
open(p, "w").write(s.replace(a, b))
EOF
}
case_ () {  # expect(FAIL|OK) reason-fragment label
  local expect="$1" why="$2" label="$3" rc got
  "$W/sk/scripts/verify_nptool.sh" >"$W/o" 2>"$W/e"; rc=$?
  got="$(grep -h 'VERIFY' "$W/o" "$W/e" | tail -1)"
  if { [ "$expect" = FAIL ] && [ $rc -ne 0 ] && printf '%s' "$got" | grep -qF -- "$why"; } \
     || { [ "$expect" = OK ] && [ $rc -eq 0 ] && grep -q '^VERIFY OK' "$W/o"; }; then
    printf 'as expected  %-44s %s\n' "$label" "$(printf '%s' "$got" | cut -c1-150)"
  else
    printf 'UNEXPECTED   %-44s rc=%s %s (wanted %s: %s)\n' "$label" "$rc" "$(printf '%s' "$got" | cut -c1-150)" "$expect" "$why"
    BAD=$((BAD + 1))
  fi
}
# a deck changed on purpose is re-pinned in the copy, so that the physics gate, not the pin,
# has to catch it (the pin itself has its own case below)
repin () {  # deck-name
  local h; h="$( { sha256sum "$E/$1" 2>/dev/null || shasum -a 256 "$E/$1"; } | cut -d' ' -f1)"
  python3 - "$S/verify_nptool.sh" "$1" "$h" <<'EOF'
import re, sys; p, f, h = sys.argv[1:4]; s = open(p).read()
s2 = re.sub(r"^" + re.escape(f) + r" [0-9a-f]{64}$", f"{f} {h}", s, flags=re.M)
if s2 == s: sys.exit(f"REPIN DID NOT APPLY: {f}")
open(p, "w").write(s2)
EOF
}
broken () { printf 'UNEXPECTED   %-44s %s\n' "$1" "the edit did not apply"; BAD=$((BAD + 1)); }
E="$W/sk/examples/bench"; S="$W/sk/scripts"

copy; edit "$S/reference.py" 'HALF = 25.0 ' 'HALF = 24.0 ' && case_ FAIL "check_np alpha: [frac]" "alpha reference for a 48 mm square" || broken "half size"
copy; edit "$E/alpha.source" ' EnergyLow= 5.486 MeV' ' EnergyLow= 3.55 MeV' && edit "$E/alpha.source" ' EnergyHigh= 5.486 MeV' ' EnergyHigh= 3.55 MeV' \
  && repin alpha.source && case_ FAIL "check_np alpha: [source]" "alpha source at 3.55 MeV" || broken "source energy"
copy; edit "$E/alpha.source" 'Particle= alpha' 'Particle= proton' && repin alpha.source && case_ FAIL "check_np alpha: [source]" "alpha source emits protons" || broken "source particle"
copy; edit "$E/dp.detector" ' THETA= 130 deg' ' THETA= 120 deg' && repin dp.detector && case_ FAIL "check_np dp: [frac]" "dp detector moved to 120 deg" || broken "dp angle"
copy; edit "$E/dp.reaction" '  Energy= 1320 MeV' '  Energy= 1200 MeV' && repin dp.reaction && case_ FAIL "check_np dp: [beam]" "dp beam at 1200 MeV" || broken "beam energy"
# an excited residual is named Sn133[200.000] by the generator, so the products gate fires first and
# the closure reference is never produced; the closure gate alone is covered by the self-test case
# "dp Ex 0.2 MeV" of check_np.py
copy; edit "$E/dp.reaction" '  ExcitationEnergyHeavy= 0.0 MeV' '  ExcitationEnergyHeavy= 0.2 MeV' && repin dp.reaction && case_ FAIL "check_np dp: [products]" "dp residual excited to 0.2 MeV" || broken "Ex"
copy; edit "$E/count.C" '    t->GetEntry(i);' '    t->GetEntry(i - i % 2);' && repin count.C && case_ FAIL "check_np alpha: [hits]" "count loop reads half the events twice" || broken "count loop"
copy; edit "$E/sssdarray.detector" $'SSSDArray\nSSSD' $'SSSDArray\n% comment\nSSSD' && repin sssdarray.detector && case_ FAIL "sssdarray.detector no longer has the stacked block names" "trap deck repaired (SSSD built)" || broken "trap comment"
copy; edit "$E/sssdarray.detector" $'SSSDArray\nSSSD' 'SSSDx' && repin sssdarray.detector && case_ FAIL "sssdarray.detector no longer has the stacked block names" "trap deck with a misspelled detector" || broken "misspelled"
copy; edit "$E/project.config" ' EnergyLoss= NPTOOL_INPUTS_ENERGYLOSS' '' && cp "$E/project.config" "$E/project.config.in" && repin project.config.in && rm "$E/project.config.in" && case_ FAIL "eloss.C failed" "project.config without EnergyLoss" || broken "project.config"
copy; edit "$S/reference.py" '    print(out)' '    print(out); sys.exit(19)' && case_ FAIL "reference.py alpha" "reference prints, then exits 19" || broken "reference exit"
copy; edit "$S/check_np.py" '    if not abs(f - r) <= 4 * sig + allow:' '    if False:' && case_ FAIL "check_np.py --selftest" "fraction gate disabled alone" || broken "frac gate"
copy; edit "$S/check_np.py" '    if h and abs(rec["entries"] / h - 2) >= 0.01:' '    if False:' && case_ FAIL "check_np.py --selftest" "double-entry gate disabled alone" || broken "double gate"
copy; edit "$S/check_np.py" '        if ctl["branch"] != 1 or ctl["hits"] < 1000:' '        if False:' && case_ FAIL "check_np.py --selftest" "trap control gate disabled alone" || broken "control gate"
copy; : > "$S/check_np.py"; [ ! -s "$S/check_np.py" ] && case_ FAIL "check_np.py --selftest did not report" "check_np.py emptied" || broken "check_np emptied"
copy; : > "$S/npcheck.py"; [ ! -s "$S/npcheck.py" ] && case_ FAIL "npcheck.py --selftest did not report" "npcheck.py emptied" || broken "npcheck emptied"
copy; edit "$E/dp.detector" ' R= 60 mm' ' R= 60.5 mm' && case_ FAIL "differs from the file the references were computed for" "dp detector moved 0.5 mm, not re-pinned" || broken "pin"
copy; case_ OK "" "restored suite"
# the 1 mm offset needs the alpha statistics: the face at the nominal 100 mm in the reference
export NP_V_NEV_ALPHA=5000000
copy; edit "$S/reference.py" 'FRONT_OFFSET = 1.0 - 0.010 ' 'FRONT_OFFSET = 0.0 ' && case_ FAIL "check_np alpha: [frac]" "reference without the 1 mm offset (5e6 alphas)" || broken "offset"
echo "replay: $BAD unexpected"
[ $BAD -eq 0 ]
