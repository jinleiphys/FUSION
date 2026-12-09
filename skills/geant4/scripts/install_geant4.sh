#!/bin/bash
# install_geant4.sh: find or provision Geant4, and print on the last lines
#   GEANT4_ENV=<file to source before cmake/make/run; empty if PATH already has Geant4>
#   GEANT4_VERSION=<geant4-config --version>
#   GEANT4_PREFIX=<installation prefix; build against $GEANT4_PREFIX/lib*/cmake/Geant4>
#
# Order, first that works:
#   1. geant4-config already on PATH, version 11.2 or newer: used as is, nothing installed.
#   2. ${GEANT4_ROOT_DIR:-~/.cache/fusion/geant4}/env from an earlier run of this script.
#   3. A new conda-forge environment there (geant4 11.4.3 without Qt, cmake, make, a C++
#      compiler and the data sets, about 3 GB). Needs conda, mamba or micromamba.
# The user's own conda environments are never touched.
#
#   install_geant4.sh           find or install
#   install_geant4.sh --force   rebuild the cached environment (never the user's own Geant4)
set -euo pipefail
log () { echo "install_geant4: $*" >&2; }
PIN="11.4.3"

ROOT_IN="${GEANT4_ROOT_DIR:-$HOME/.cache/fusion/geant4}"
case "$ROOT_IN" in /*) : ;; *) log "GEANT4_ROOT_DIR must be an absolute path"; exit 1 ;; esac
mkdir -p "$ROOT_IN"
ROOT_DIR="$(cd "$ROOT_IN" && pwd -P)"
HOME_C="$(cd "$HOME" && pwd -P)"
case "$ROOT_DIR" in
  "/"|"$HOME_C"|"/usr"|"/usr/"*|"/etc"|"/etc/"*|"/bin"|"/bin/"*|"/System"|"/System/"*|"/Users"|"/home"|"/opt"|"/tmp"|"/private"|"/var")
    log "refusing unsafe GEANT4_ROOT_DIR='$ROOT_IN' (resolves to $ROOT_DIR)"; exit 1 ;;
esac
ENV="$ROOT_DIR/env"
MARK="$ENV/.fusion-geant4-owned"
ENVSH="$ROOT_DIR/env.sh"

new_enough () {  # $1 = version string; true if >= 11.2
  local maj min
  maj="${1%%.*}"; min="${1#*.}"; min="${min%%.*}"
  [[ "$maj" =~ ^[0-9]+$ && "$min" =~ ^[0-9]+$ ]] || return 1
  [ "$maj" -gt 11 ] || { [ "$maj" -eq 11 ] && [ "$min" -ge 2 ]; }
}

FORCE=0; [ "${1:-}" = "--force" ] && FORCE=1

# 1. already on PATH (and not our own cached env, which route 2 handles)
if [ $FORCE -eq 0 ] && command -v geant4-config >/dev/null 2>&1; then
  v="$(geant4-config --version 2>/dev/null || true)"
  if new_enough "$v"; then
    log "using Geant4 $v from PATH ($(command -v geant4-config))"
    echo "GEANT4_ENV="; echo "GEANT4_VERSION=$v"; echo "GEANT4_PREFIX=$(geant4-config --prefix)"; exit 0
  fi
  log "geant4-config on PATH reports '$v' (< 11.2); provisioning $PIN in $ENV instead"
fi

# 2./3. the cached conda environment
if [ $FORCE -eq 1 ] && [ -d "$ENV" ]; then
  [ -f "$MARK" ] || { log "$ENV has no ownership marker; not deleting it"; exit 1; }
  rm -rf "${ENV:?}"
fi
if [ ! -x "$ENV/bin/geant4-config" ]; then
  if [ -d "$ENV" ] && [ ! -f "$MARK" ]; then
    log "$ENV exists but was not made by this script; remove it or set GEANT4_ROOT_DIR"; exit 1
  fi
  CONDA=""
  for c in micromamba mamba conda; do command -v "$c" >/dev/null 2>&1 && { CONDA="$c"; break; }; done
  [ -n "$CONDA" ] || { log "no conda, mamba or micromamba found: install Miniforge, or put Geant4 >= 11.2 on PATH"; exit 1; }
  SUB=""
  [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ] && SUB="CONDA_SUBDIR=osx-arm64"   # an x86 conda on Apple Silicon
  log "creating $ENV with $CONDA (geant4 $PIN, no Qt, plus data sets: about 3 GB, several minutes)"
  env $SUB "$CONDA" create -y -p "$ENV" -c conda-forge --override-channels \
      "geant4=$PIN=noqt*" cmake make cxx-compiler >&2
  touch "$MARK"
fi

# activation: Geant4 data paths (G4NEUTRONHPDATA, G4LEDATA, ...) come from activate.d.
# env.sh is ours only if it carries the header line; a file without it is never overwritten.
HDR="# managed by FUSION install_geant4.sh"
if [ -e "$ENVSH" ] && ! head -1 "$ENVSH" | grep -qxF "$HDR"; then
  log "$ENVSH exists and was not written by this script; not overwriting it"; exit 1
fi
[ -x "$ENV/bin/geant4-config" ] || { log "no geant4-config in $ENV"; exit 1; }
TMPENV="$(mktemp "$ROOT_DIR/.env.sh.XXXXXX")"
cat > "$TMPENV" <<EOF
$HDR
export CONDA_PREFIX="$ENV"
export PATH="$ENV/bin:\$PATH"
# cmake must find THIS environment's HDF5 first: a Homebrew HDF5 (/opt/homebrew, reached via
# PATH) is not thread-safe, and Geant4Config then stops with a FATAL_ERROR about thread safety.
export HDF5_ROOT="$ENV"
export CMAKE_PREFIX_PATH="$ENV\${CMAKE_PREFIX_PATH:+:\$CMAKE_PREFIX_PATH}"
for f in "$ENV"/etc/conda/activate.d/*.sh; do [ -f "\$f" ] && . "\$f"; done
EOF
# validate with the candidate file before it replaces anything
# shellcheck disable=SC1090
v="$(set +u; . "$TMPENV" >/dev/null 2>&1; geant4-config --version)"
[ "$v" = "$PIN" ] || { rm -f "$TMPENV"; log "cached environment reports Geant4 '$v', expected $PIN; run with --force"; exit 1; }
missing="$(set +u; . "$TMPENV" >/dev/null 2>&1; for d in G4NEUTRONHPDATA G4LEDATA G4ENSDFSTATEDATA G4RADIOACTIVEDATA G4LEVELGAMMADATA; do
  p="${!d:-}"; [ -n "$p" ] && [ -d "$p" ] && [ -n "$(ls -A "$p" 2>/dev/null)" ] || echo "$d"; done)"
[ -z "$missing" ] || { rm -f "$TMPENV"; log "data sets missing, unset or empty: $missing; run with --force"; exit 1; }
mv -f "$TMPENV" "$ENVSH"
log "Geant4 $v ready in $ENV"
echo "GEANT4_ENV=$ENVSH"; echo "GEANT4_VERSION=$v"; echo "GEANT4_PREFIX=$ENV"
