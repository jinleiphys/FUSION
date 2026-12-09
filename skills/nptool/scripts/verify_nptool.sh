#!/bin/bash
# verify_nptool.sh: check that this machine's NPTool builds, runs and gives the right numbers.
# Prints VERIFY OK on stdout on success; every failure prints VERIFY FAIL and its reason on
# stderr and exits non-zero.
#
#   1. install_nptool.sh        pinned source, patched, built with at least the SSSD detector
#   2. alpha  npsimulation, 5.486 MeV alphas from a point source at the origin, one SSSD on the
#             axis at R = 100 mm. Reference: the analytic solid angle of the 50 x 50 mm silicon
#             with its front face at 100.99 mm (NPTool places an SSSD 1 mm beyond R).
#   3. dp     npsimulation, 132Sn(d,p)133Sn(g.s.) at 1320 MeV on 0.1 um CD2, protons isotropic in
#             the CM, one SSSD at 130 deg, R = 60 mm. Reference: relativistic two-body
#             kinematics integrated over the CM sphere (reference.py, no NPTool).
#   4. eloss  NPL::EnergyLoss, 12 MeV proton through 300 um of silicon at 45 and 0 deg, against
#             a step integration of the same SRIM table (reference.py).
#   5. trap   the alpha case again, 200000 events, with a line "SSSDArray" directly above the
#             SSSD block (NPTool's example SSSD.detector copied without its comment lines): the
#             block must disappear silently (exit 0, a full tree without an SSSD branch). If the
#             SSSD is built, the parser changed and the run fails so the trap list gets rechecked.
# Every run happens in a fresh directory with a project.config sending output to ./out, so
# nothing is read from or written to the shared $NPTOOL/Outputs.
#
# Env: NP_V_NEV (events per simulation, default 1000000, minimum 200000), NP_V_KEEP=1 keeps the
# run directory.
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
selftest npcheck.py SELFTEST 13
selftest check_np.py "GATE SELFTEST" 13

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
[[ "$NEV" =~ ^[1-9][0-9]*$ ]] && [ "$NEV" -ge 200000 ] || fail "NP_V_NEV=$NEV: at least 200000 events are needed"
W="$(mktemp -d "${TMPDIR:-/tmp}/npbench.XXXXXX")"
if [ "${NP_V_KEEP:-0}" = 1 ]; then log "keeping $W"; else trap 'rm -rf "$W"' EXIT; fi
cp "$SKILL"/examples/bench/{alpha.detector,alpha.source,dp.detector,dp.reaction,sssdarray.detector,count.C,eloss.C} "$W/"
sed "s|NPTOOL_INPUTS_ENERGYLOSS|$NPTOOL/Inputs/EnergyLoss/|" "$SKILL/examples/bench/project.config" > "$W/project.config"
mkdir "$W/out"
SEED="${NP_V_SEED:-12345}"
[[ "$SEED" =~ ^[1-9][0-9]{0,8}$ ]] || fail "NP_V_SEED must be an integer in [1, 999999999]"
printf '/run/beamOn %s\n' "$NEV" > "$W/run.mac"
printf '/run/beamOn 200000\n' > "$W/trap.mac"

gate () {  # mode nev ref-record record: check_np.py must exit 0 AND print "GATE PASS <mode>"
  local verdict rc
  set +e; verdict="$(python3 "$HERE/check_np.py" "$1" "$2" "$3" <<<"$4" 2>"$W/gate.err")"; rc=$?; set -e
  if [ $rc -eq 0 ] && [ "$verdict" = "GATE PASS $1" ]; then cat "$W/gate.err" >&2
  else echo "record: $4" >&2; fail "$(cat "$W/gate.err") (gate exit $rc, verdict '$verdict')"; fi
}
one () {  # grep exactly one line starting with $1 from file $2
  local n; n="$(grep -c "^$1 " "$2" || true)"
  [ "$n" = 1 ] || { tail -15 "$2" >&2; fail "$n '$1' records in $2, expected 1"; }
  grep "^$1 " "$2"
}
simulate () {  # name detector source/reaction [macro]: npsimulation into ./out/name.root, then count
  local rc mac="${4:-run.mac}"
  # an explicit seed: without one every run repeats the same events
  ( cd "$W" && set +e; npsimulation -D "$2" -E "$3" -O "$1" -B "$mac" --random-seed "$SEED" > "$1.log" 2>&1; echo $? > "$1.rc" )
  rc="$(cat "$W/$1.rc")"
  [ "$rc" = 0 ] || { tail -20 "$W/$1.log" >&2; fail "npsimulation $1 exited $rc"; }
  [ -s "$W/out/$1.root" ] || { tail -20 "$W/$1.log" >&2; fail "npsimulation $1 wrote no out/$1.root"; }
  ( cd "$W" && root -l -b -q "count.C(\"out/$1.root\", \"$1\")" > "$1.count" 2>&1 ) \
    || { tail -10 "$W/$1.count" >&2; fail "count.C on $1 failed"; }
}

log "alpha: $NEV events"; t0=$SECONDS
simulate alpha alpha.detector alpha.source
gate alpha "$NEV" "$(python3 "$HERE/reference.py" alpha "$NPTOOL/Inputs/EnergyLoss")" "$(one NPBENCH "$W/alpha.count")"
log "alpha took $((SECONDS - t0)) s"; t0=$SECONDS
simulate dp dp.detector dp.reaction
gate dp "$NEV" "$(python3 "$HERE/reference.py" dp)" "$(one NPBENCH "$W/dp.count")"
log "dp took $((SECONDS - t0)) s"
( cd "$W" && root -l -b -q eloss.C > eloss.out 2>&1 ) || { tail -10 "$W/eloss.out" >&2; fail "eloss.C failed"; }
gate eloss 0 "$(python3 "$HERE/reference.py" eloss "$NPTOOL/Inputs/EnergyLoss/proton_Si.SRIM")" "$(one NPBENCH "$W/eloss.out")"
simulate trap sssdarray.detector alpha.source trap.mac
rec="$(one NPBENCH "$W/trap.count")"
[[ "$rec" =~ ^NPBENCH\ mode=trap\ events=200000\ hits=([0-9]+)\ branch=([01])\ entries=[0-9]+\ esum=[0-9.]+$ ]] || fail "trap record malformed: $rec"
[ "${BASH_REMATCH[2]}" = 0 ] || fail "trap: with the SSSDArray line the SSSD was built (${BASH_REMATCH[1]} hits); this NPTool no longer drops the block, recheck the skill's trap list"
grep -q "Adding Detector SSSD" "$W/trap.log" && fail "trap: the log says the SSSD was added, yet the tree has no SSSD branch"
log "trap present: a block name directly above the SSSD block swallows it (exit 0, 200000 events, no SSSD branch)"
echo "VERIFY OK nptool=867807d detectors=$(printf '%s' "$DETS" | tr ' ' ',') alpha=pass dp=pass eloss=pass"
