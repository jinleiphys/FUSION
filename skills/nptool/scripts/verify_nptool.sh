#!/bin/bash
# verify_nptool.sh: check that this machine's NPTool builds, runs and gives the right numbers.
# Prints VERIFY OK on stdout on success; every failure prints VERIFY FAIL and its reason on
# stderr and exits non-zero.
#
#   1. install_nptool.sh        pinned source, patched, built with at least the SSSD detector
#   2. alpha  npsimulation, 5x10^6 alphas of 5.486 MeV from a point source at the origin, one SSSD
#             on the axis at R = 100 mm. References: the analytic solid angle of the 50 x 50 mm
#             silicon with its front face at 100.99 mm (NPTool places an SSSD 1 mm beyond R;
#             the nominal 100 mm fails at this statistics), the mean deposit from NPTool's He4
#             SRIM tables, and the generated particles read back from the tree.
#   3. dp     npsimulation, 132Sn(d,p)133Sn(g.s.) at 1320 MeV on 0.1 um CD2, protons isotropic in
#             the CM, one SSSD at 130 deg, R = 60 mm. References: relativistic two-body
#             kinematics integrated over the CM sphere (reference.py, no NPTool), the beam
#             energy at the reaction, and a missing-mass Ex of 0 for every proton (closure).
#   4. eloss  NPL::EnergyLoss, 12 MeV proton through 300 um of silicon at 45 and 0 deg, against
#             a step integration of the same SRIM table (reference.py).
#   5. trap   200000 alphas with "SSSDArray" directly above the SSSD block (NPTool's example
#             SSSD.detector copied without its comment lines): no SSSD branch, while the control,
#             the same deck with one comment line between the names, has the SSSD and hits.
# Every run happens in a fresh directory with a project.config sending output to ./out, so
# nothing is read from or written to the shared $NPTOOL/Outputs.
#
# Env: NP_V_NEV (dp events, default 1000000), NP_V_NEV_ALPHA (default 5000000), both at least
# 200000; NP_V_SEED (default 12345); NP_V_KEEP=1 keeps the run directory.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SKILL="$(cd "$HERE/.." && pwd)"
log () { echo "verify_nptool: $*" >&2; }
fail () { echo "VERIFY FAIL: $*" >&2; exit 1; }

# self-tests: each must exit 0 AND end with its own all-passed line, so an emptied file fails
selftest () {  # script expected-prefix minimum-cases
  local out last
  out="$(python3 "$HERE/$1" --selftest 2>&1)" || { printf '%s\n' "$out" | grep -v '^PASS' >&2; fail "$1 --selftest"; }
  last="$(printf '%s\n' "$out" | tail -1)"
  [[ "$last" =~ ^$2\ OK\ ([0-9]+)/([0-9]+)$ ]] && [ "${BASH_REMATCH[1]}" = "${BASH_REMATCH[2]}" ] \
    && [ "${BASH_REMATCH[1]}" -ge "$3" ] || fail "$1 --selftest did not report '$2 OK n/n' with n >= $3 (got '$last')"
  log "$last ($1)"
}
selftest npcheck.py SELFTEST 31
selftest check_np.py "GATE SELFTEST" 29

out="$("$HERE/install_nptool.sh")" || fail "install_nptool.sh"
ENVSH="$(printf '%s\n' "$out" | sed -n 's/^NPTOOL_ENV=//p' | tail -1)"
HOME_NP="$(printf '%s\n' "$out" | sed -n 's/^NPTOOL_HOME=//p' | tail -1)"
DETS="$(printf '%s\n' "$out" | sed -n 's/^NPTOOL_DETECTORS=//p' | tail -1)"
[ -n "$ENVSH" ] && [ -f "$ENVSH" ] || fail "installer reported no activation file"
case " $DETS " in *" SSSD "*) : ;; *) fail "NPTool was built without SSSD (detectors: '$DETS')" ;; esac
# shellcheck disable=SC1090
set +u; . "$ENVSH" >/dev/null 2>&1 || fail "sourcing $ENVSH failed"; set -u
[ "$(cd "$NPTOOL" && pwd -P)" = "$(cd "$HOME_NP" && pwd -P)" ] || fail "NPTOOL=$NPTOOL is not the installed tree $HOME_NP"
NPS="$(command -v npsimulation || true)"
case "$NPS" in "$NPTOOL"/*|"$(cd "$NPTOOL" && pwd -P)"/*) : ;; *) fail "npsimulation ($NPS) is not from $NPTOOL" ;; esac
log "NPTool at $NPTOOL, detectors '$DETS'"

NEV="${NP_V_NEV:-1000000}"
NEVA="${NP_V_NEV_ALPHA:-5000000}"
for v in "$NEV" "$NEVA"; do
  [[ "$v" =~ ^[1-9][0-9]*$ ]] && [ "$v" -ge 200000 ] || fail "NP_V_NEV/NP_V_NEV_ALPHA=$v: at least 200000 events are needed"
done
# the simulator must be the compiled program of this tree, not a script or a link elsewhere
NPS_REAL="$(cd "$(dirname "$NPS")" && pwd -P)/$(basename "$NPS")"
[ -f "$NPS" ] && [ ! -L "$NPS" ] || fail "npsimulation ($NPS) is not a regular file"
case "$(head -c 4 "$NPS" | od -An -tx1 | tr -d ' \n')" in
  7f454c46|cffaedfe|cefaedfe|cafebabe) : ;;              # ELF, Mach-O 64/32, universal
  *) fail "npsimulation ($NPS_REAL) is not a compiled executable" ;;
esac
W="$(mktemp -d "${TMPDIR:-/tmp}/npbench.XXXXXX")"
if [ "${NP_V_KEEP:-0}" = 1 ]; then log "keeping $W"; else trap 'rm -rf "$W"' EXIT; fi
cp "$SKILL"/examples/bench/{alpha.detector,alpha.source,dp.detector,dp.reaction,sssdarray.detector,count.C,eloss.C} "$W/"
cp "$SKILL/examples/bench/project.config" "$W/project.config.in"
sha () { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
# the benchmark's inputs are fixed: a changed deck (a moved source, another beam energy, another
# target material, a detector a degree off) can shift a result by less than the statistics
# resolve, so each file must be byte for byte the one these references were computed for
while read -r f h; do
  [ "$(sha "$W/$f")" = "$h" ] \
    || fail "examples/bench/$f differs from the file the references were computed for (update its hash here only together with the references)"
done <<'PINS'
alpha.detector 8f61d1db0f77f83988079e87ab8f418f558b4d434ae171e7c0eecb9d779a394f
alpha.source 9dde46cd4abca4944e093542d4059df9c135e31d7fbb409bde17d103decd2523
dp.detector e8cb238c94cac3d4007525e57dbcbbd6e6ecb6c58366aa70f3f97b58958460ab
dp.reaction ff4d73ce4f287bb9da81646b71e8d9b0430432194394b3b3ff48e49771fcf3ed
sssdarray.detector 5c45a25d8e3f4612c0d10e056a675e6fc576a3bb54199f9e85c73d8f6fbb1b83
eloss.C 6a6793a9c8f4d065e6b6896edc03f3116059fc253f04257336e94b75e30a5c80
count.C b20aeb22ab078545f530ba6c43716c775138e437763d1fed957ee1b6a8a70c31
project.config.in 2a7784d8d8d6245152dd64f551df855d423590528ef68b0f5985633019fd1c05
PINS
# NPTool's own inputs (SRIM tables, cross sections) must be those of the pinned commit
git -C "$NPTOOL" diff --quiet HEAD -- Inputs || fail "files under $NPTOOL/Inputs differ from the pinned commit (git -C \$NPTOOL status Inputs)"
# the control for the trap: the same deck with a comment line between the two block names
python3 - "$W/sssdarray.detector" "$W/control.detector" <<'EOF' || true
import sys; s = open(sys.argv[1]).read(); a = "SSSDArray\nSSSD\n"
if s.count(a) != 1: sys.exit("sssdarray.detector no longer has the stacked block names")
open(sys.argv[2], "w").write(s.replace(a, "SSSDArray\n% control: a comment line between the names\nSSSD\n"))
EOF
[ -s "$W/control.detector" ] || fail "sssdarray.detector no longer has the stacked block names (the trap case needs them)"
sed "s|NPTOOL_INPUTS_ENERGYLOSS|$NPTOOL/Inputs/EnergyLoss/|" "$W/project.config.in" > "$W/project.config"
mkdir "$W/out"     # npsimulation exits 0 without writing anything if this directory is missing
SEED="${NP_V_SEED:-12345}"
[[ "$SEED" =~ ^[1-9][0-9]{0,8}$ ]] || fail "NP_V_SEED must be an integer in [1, 999999999]"
printf '/run/beamOn %s\n' "$NEV" > "$W/run.mac"
printf '/run/beamOn %s\n' "$NEVA" > "$W/alpha.mac"
printf '/run/beamOn 200000\n' > "$W/trap.mac"

gate () {  # mode nev [refs...] < record: check_np.py must exit 0 AND print "GATE PASS <mode>"
  local verdict rc rec="$1"; shift
  set +e; verdict="$(python3 "$HERE/check_np.py" "$@" <<<"$rec" 2>"$W/gate.err")"; rc=$?; set -e
  if [ $rc -eq 0 ] && [ "$verdict" = "GATE PASS $1" ]; then cat "$W/gate.err" >&2
  else echo "record: $rec" >&2; fail "$(cat "$W/gate.err") (gate exit $rc, verdict '$verdict')"; fi
}
ref () {  # reference.py args...: its exit status must be 0 and its output one REF line
  local out
  out="$(python3 "$HERE/reference.py" "$@")" || fail "reference.py $* exited non-zero"
  [ "$(printf '%s\n' "$out" | grep -c '^REF ')" = 1 ] && [ "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" = 1 ] \
    || fail "reference.py $* printed something other than one REF line"
  printf '%s' "$out"
}
one () {  # exactly one line starting with $1 from file $2
  local n; n="$(grep -c "^$1 " "$2" || true)"
  [ "$n" = 1 ] || { tail -15 "$2" >&2; fail "$n '$1' records in $2, expected 1"; }
  grep "^$1 " "$2"
}
simulate () {  # name detector source/reaction macro [dump]: npsimulation into ./out/name.root, then count
  local rc
  touch "$W/$1.start"; sleep 1
  # an explicit seed: without one every run repeats the same events
  ( cd "$W" && set +e; "$NPS" -D "$2" -E "$3" -O "$1" -B "$4" --random-seed "$SEED" > "$1.log" 2>&1; echo $? > "$1.rc" )
  rc="$(cat "$W/$1.rc")"
  [ "$rc" = 0 ] || { tail -20 "$W/$1.log" >&2; fail "npsimulation $1 exited $rc"; }
  [ -s "$W/out/$1.root" ] || { tail -20 "$W/$1.log" >&2; fail "npsimulation $1 wrote no out/$1.root"; }
  [ "$W/out/$1.root" -nt "$W/$1.start" ] || fail "out/$1.root is older than the run that should have written it"
  ( cd "$W" && root -l -b -q "count.C(\"out/$1.root\", \"$1\", \"${5:-}\")" > "$1.count" 2>&1 ) \
    || { tail -10 "$W/$1.count" >&2; fail "count.C on $1 failed"; }
}

log "alpha: $NEVA events"; t0=$SECONDS
simulate alpha alpha.detector alpha.source alpha.mac
RA="$(ref alpha "$NPTOOL/Inputs/EnergyLoss")" || fail "reference.py alpha failed"
QA="$(one NPBENCH "$W/alpha.count")" || fail "alpha record"
gate "$QA" alpha "$NEVA" "$RA"
log "alpha took $((SECONDS - t0)) s"; t0=$SECONDS
simulate dp dp.detector dp.reaction run.mac dp.kin
RD="$(ref dp)" || fail "reference.py dp failed"
RC="$(ref closure "$W/dp.kin")" || fail "reference.py closure failed"
QD="$(one NPBENCH "$W/dp.count")" || fail "dp record"
gate "$QD" dp "$NEV" "$RD" "$RC"
log "dp took $((SECONDS - t0)) s"
( cd "$W" && root -l -b -q eloss.C > eloss.out 2>&1 ) || { tail -10 "$W/eloss.out" >&2; fail "eloss.C failed"; }
RE="$(ref eloss "$NPTOOL/Inputs/EnergyLoss/proton_Si.SRIM")" || fail "reference.py eloss failed"
QE="$(one NPBENCH "$W/eloss.out")" || fail "eloss record"
gate "$QE" eloss 0 "$RE"
simulate trap sssdarray.detector alpha.source trap.mac
simulate control control.detector alpha.source trap.mac
sed -i.bak 's/^NPBENCH mode=control /NPBENCH mode=trap /' "$W/control.count"
RT="$(one NPBENCH "$W/trap.count")" || fail "trap record"
RCT="$(one NPBENCH "$W/control.count")" || fail "control record"
gate "$RT" trap 0 "" "$RCT"
echo "VERIFY OK nptool=867807d detectors=$(printf '%s' "$DETS" | tr ' ' ',') alpha=pass dp=pass eloss=pass trap=present"
