#!/bin/bash
# replay.sh: break each guard of verify_root.sh on a scratch copy and show that it fires.
#   references/replay.sh            (ROOT must be reachable as verify_root.sh would find it)
# Every case prints one line: the change, and the verifier's last VERIFY line or the parser's
# reason. A case whose edit did not apply says so instead of reporting a false green.
set -u
SK="$(cd "$(dirname "$0")/.." && pwd)"
W="$(mktemp -d "${TMPDIR:-/tmp}/rootreplay.XXXXXX")"
trap 'rm -rf "$W"' EXIT
res () { printf '%-46s %s\n' "$1" "$2"; }
copy () { rm -rf "$W/sk"; cp -R "$SK" "$W/sk"; }
last () { "$W/sk/scripts/verify_root.sh" >"$W/o" 2>"$W/e"; echo "rc=$? $(grep -h 'VERIFY' "$W/o" "$W/e" | tail -1 | cut -c1-140)"; }
edit () {  # file old new: replace once, fail loudly if absent
  python3 - "$@" <<'EOF' || { echo "EDIT DID NOT APPLY"; return 1; }
import sys; p, a, b = sys.argv[1:4]; s = open(p).read()
assert s.count(a) == 1, a
open(p, "w").write(s.replace(a, b))
EOF
}
B="$W/sk/examples/bench/rootbench.cc"

copy; edit "$B" 'if (k == 0) m->SetErrorDef(0.5);' 'if (k == 0) m->SetErrorDef(1.0);' \
  && res "nll fitted at the default level" "$(last)"
copy; edit "$B" 's.formula = std::sqrt((1 - s.eps) * (1 - s.eps) * sw2p + s.eps * s.eps * sw2f) / sw;' 's.formula = std::sqrt(sw2p) / sw;' \
  && res "eff formula replaced by the trap" "$(last)"
copy; edit "$B" 'te->SetStatisticOption(TEfficiency::kFNormal);' 'te->SetStatisticOption(TEfficiency::kBUniform);' \
  && res "TEfficiency statistic changed" "$(last)"
copy; edit "$B" 'std::printf("ROOTBENCH mode=nll' 'std::printf("ROOTBENCH mode=nll seed=1' \
  && res "duplicate field in the record" "$(last)"
copy; edit "$W/sk/scripts/rootcheck.py" 'if (MINIMIZER.search(body)' 'if (False and MINIMIZER.search(body)' \
  && res "rootcheck NLL check disabled" "$(last)"
C="$SK/scripts/check_bench.py"
R='ROOTBENCH mode=nll root=403460 seed=1 n=1000 mean=2 tau_hat=2 err_half=0.0632455532 err_default=0.0894427191 errordef_default=1 errordef_set=0.5'
res "clean nll record" "$(python3 "$C" nll 1 1000 0 403460 <<<"$R" 2>&1 | cut -c1-90)"
res "bare token" "$(python3 "$C" nll 1 1000 0 403460 <<<"$R junk" 2>&1)"
res "wrong compiled-in version" "$(python3 "$C" nll 1 1000 0 403459 <<<"$R" 2>&1)"
res "non-finite error" "$(python3 "$C" nll 1 1000 0 403460 <<<"${R/err_half=0.0632455532/err_half=nan}" 2>&1)"
copy; res "restored suite" "$(last)"
