#!/bin/bash
# install_root.sh: find or provision ROOT, and print on the last lines
#   ROOT_ENV=<file to source before building or running; empty if PATH already has ROOT>
#   ROOT_VERSION=<root-config --version>
#   ROOT_PREFIX=<installation prefix>
#
# Order, first that works:
#   1. root-config already on PATH, version 6.30 or newer: used as is, nothing installed.
#   2. ${FUSION_ROOT_DIR:-~/.cache/fusion/root}/env from an earlier run of this script.
#   3. A new conda-forge environment there (ROOT 6.40.04 and a C++ compiler, about 2 GB).
#      Needs conda, mamba or micromamba.
# The user's own conda environments are never touched.
#
#   install_root.sh           find or install
#   install_root.sh --force   rebuild the cached environment (never the user's own ROOT)
set -euo pipefail
log () { echo "install_root: $*" >&2; }
PIN="6.40.04"

ROOT_IN="${FUSION_ROOT_DIR:-$HOME/.cache/fusion/root}"
case "$ROOT_IN" in /*) : ;; *) log "FUSION_ROOT_DIR must be an absolute path"; exit 1 ;; esac

new_enough () {  # $1 = version string, strictly MAJOR.MINOR.PATCH or MAJOR.MINOR/PATCH; >= 6.30
  [[ "$1" =~ ^([0-9]+)\.([0-9]+)[./]([0-9]+)$ ]] || return 1
  local maj=$((10#${BASH_REMATCH[1]})) min=$((10#${BASH_REMATCH[2]}))
  [ "$maj" -gt 6 ] || { [ "$maj" -eq 6 ] && [ "$min" -ge 30 ]; }
}
FORCE=0; [ "${1:-}" = "--force" ] && FORCE=1

# 1. already on PATH, checked before anything is created. A root-config from the cached
# environment (its bin on PATH without env.sh sourced) is not taken as is: route 2 activates it.
if [ $FORCE -eq 0 ] && command -v root-config >/dev/null 2>&1; then
  onpath="$(cd "$(root-config --prefix 2>/dev/null || echo /nonexistent)" 2>/dev/null && pwd -P || true)"
  cached="$(cd "$ROOT_IN/env" 2>/dev/null && pwd -P || echo "$ROOT_IN/env")"
  if [ -n "$onpath" ] && [ "$onpath" != "$cached" ]; then
    v="$(root-config --version 2>/dev/null || true)"
    if new_enough "$v"; then
      log "using ROOT $v from PATH ($(command -v root-config))"
      echo "ROOT_ENV="; echo "ROOT_VERSION=$v"; echo "ROOT_PREFIX=$(root-config --prefix)"; exit 0
    fi
    log "root-config on PATH reports '$v' (not a version >= 6.30); using the cached environment instead"
  fi
fi

mkdir -p "$ROOT_IN"
CACHE="$(cd "$ROOT_IN" && pwd -P)"
HOME_C="$(cd "$HOME" && pwd -P)"
case "$CACHE" in
  "/"|"$HOME_C"|"/usr"|"/usr/"*|"/etc"|"/etc/"*|"/bin"|"/bin/"*|"/System"|"/System/"*|"/Users"|"/home"|"/opt"|"/tmp"|"/private"|"/var")
    log "refusing unsafe FUSION_ROOT_DIR='$ROOT_IN' (resolves to $CACHE)"; exit 1 ;;
esac
ENV="$CACHE/env"
# ownership marker beside the environment, written before conda starts, so an interrupted
# create is still recognised as ours and can be removed and retried (older installs kept it
# inside the environment; that is still accepted)
MARK="$CACHE/.env-owned-by-fusion"
OLDMARK="$ENV/.fusion-root-owned"
ENVSH="$CACHE/env.sh"
HDR="# managed by FUSION install_root.sh"
owned () { [ -f "$MARK" ] || [ -f "$OLDMARK" ]; }

# 2./3. the cached conda environment: ours only if it is a real directory with the marker.
# Everything that could refuse is checked before anything is deleted.
if [ -L "$ENV" ]; then log "$ENV is a symbolic link; not using or deleting it"; exit 1; fi
if [ -e "$ENV" ] && ! owned; then
  log "$ENV exists but was not made by this script; remove it or set FUSION_ROOT_DIR"; exit 1
fi
if [ -L "$ENVSH" ]; then log "$ENVSH is a symbolic link; not replacing it"; exit 1; fi
if [ -e "$ENVSH" ] && ! head -1 "$ENVSH" | grep -qxF "$HDR"; then
  log "$ENVSH exists and was not written by this script; not overwriting it"; exit 1
fi
CONDA=""
for c in micromamba mamba conda; do command -v "$c" >/dev/null 2>&1 && { CONDA="$c"; break; }; done
if [ $FORCE -eq 1 ] && [ -d "$ENV" ]; then
  [ -n "$CONDA" ] || { log "--force needs conda, mamba or micromamba to rebuild; nothing deleted"; exit 1; }
  rm -rf "${ENV:?}"
fi
if [ ! -x "$ENV/bin/root-config" ]; then
  [ -n "$CONDA" ] || { log "no conda, mamba or micromamba found: install Miniforge, or put ROOT >= 6.30 on PATH"; exit 1; }
  [ ! -e "$ENV" ] || rm -rf "${ENV:?}"         # ours but incomplete (an interrupted create)
  touch "$MARK"
  SUB=""
  [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ] && SUB="CONDA_SUBDIR=osx-arm64"   # an x86 conda on Apple Silicon
  log "creating $ENV with $CONDA (root $PIN and a C++ compiler: about 2 GB, several minutes)"
  env $SUB "$CONDA" create -y -p "$ENV" -c conda-forge --override-channels "root=$PIN" cxx-compiler >&2
fi

# activation file (ownership of an existing one was checked above)
[ -x "$ENV/bin/root-config" ] || { log "no root-config in $ENV"; exit 1; }
TMPENV="$(mktemp "$CACHE/.env.sh.XXXXXX")"
cat > "$TMPENV" <<EOF
$HDR
export CONDA_PREFIX="$ENV"
export PATH="$ENV/bin:\$PATH"
# every conda activation hook must succeed; the first failure fails the activation
for f in "$ENV"/etc/conda/activate.d/*.sh; do
  [ -f "\$f" ] || continue
  . "\$f" || { echo "env.sh: activation hook \$f failed" >&2; return 1 2>/dev/null || exit 1; }
done
EOF
# Validate in a CLEAN environment, so nothing inherited (a PATH ROOT, an earlier activation)
# can satisfy the check: the version, and that ROOT's interpreter actually starts.
# Activation and the interpreter must both succeed (exit 0), not merely print the right text.
clean () { env -i HOME="$HOME" PATH=/usr/bin:/bin TMPDIR="${TMPDIR:-/tmp}" bash -c "$1" _ "$TMPENV"; }
v="$(clean 'set +u; . "$1" >/dev/null 2>&1 || exit 9; root-config --version' || echo "(activation failed)")"
[ "$v" = "$PIN" ] || { rm -f "$TMPENV"; log "cached environment reports ROOT '$v', expected $PIN; run with --force"; exit 1; }
ok="$(clean 'set +u; . "$1" >/dev/null 2>&1 || exit 9; o="$(root -l -b -q -e "printf(\"%d\\n\", 6*7); gSystem->Exit(0);" 2>/dev/null)" || exit 8; printf "%s" "$o" | tail -1' || echo "(failed)")"
[ "$ok" = 42 ] || { rm -f "$TMPENV"; log "ROOT's interpreter does not start cleanly in $ENV (got '$ok'); run with --force"; exit 1; }
mv -f "$TMPENV" "$ENVSH"
log "ROOT $v ready in $ENV"
echo "ROOT_ENV=$ENVSH"; echo "ROOT_VERSION=$v"; echo "ROOT_PREFIX=$ENV"
