#!/bin/bash
# install_nptool.sh: provision NPTool (NPLib + NPSimulation) and print on the last lines
#   NPTOOL_ENV=<file to source before running npsimulation or a ROOT macro on its output>
#   NPTOOL_HOME=<the NPTool tree, $NPTOOL after sourcing>
#   NPTOOL_DETECTORS=<detector list it was built with>
#
# Everything lives under ${FUSION_NPTOOL_DIR:-~/.cache/fusion/nptool}:
#   env/      a private conda-forge environment: ROOT 6.32.16, Geant4 11.2.2, Python 3.13, GSL,
#             Boost headers, expat, CMake, a C++ compiler (about 2 GB to download)
#   src/      NPTool from gitlab.in2p3.fr/np/nptool at a pinned commit (about 1.5 GB; the
#             server is slow and unreachable from some networks: NPTOOL_REPO), built in place
#   env.sh    activation: the conda environment, nptool.sh, and the variables the skill's trap
#             list explains (QT_QPA_PLATFORM, ROOT_INCLUDE_PATH)
# The user's own conda environments and any other NPTool tree are never touched.
#
#   install_nptool.sh                       find or build (detectors: $NPTOOL_DETLIST, default SSSD)
#   NPTOOL_DETLIST="SSSD MUST2" install_nptool.sh --rebuild   rebuild with another detector list
#   install_nptool.sh --force               delete the cached env and tree and start again
#
# Why these versions: NPTool's ROOT dictionaries do not build with ROOT 6.40 (checked
# 2026-11-30); ROOT 6.32 with Geant4 11.2 builds. No source is changed. One thing is repaired
# on case-insensitive filesystems (the macOS default): the pinned commit holds two event
# generators whose file names differ only in case, EventGeneratorAlphaPileUp.{cc,hh} (built,
# working) and EventGeneratorAlphaPileup.{cc,hh} (an unbuilt draft that does not compile).
# Such a filesystem keeps one file per name, and the checkout can leave the draft where the
# build expects the working one; the installer then writes the working blobs back from git and
# checks their hashes. On Linux the checkout is already right.
set -euo pipefail
log () { echo "install_nptool: $*" >&2; }
PIN="867807d72ec55805e99acd7a243e320906b90101"
# NPTOOL_REPO: another URL or a local path holding the pinned commit, for networks that
# cannot reach gitlab.in2p3.fr (the commit is still checked by its hash)
REPO="${NPTOOL_REPO:-https://gitlab.in2p3.fr/np/nptool.git}"
DETLIST="${NPTOOL_DETLIST:-SSSD}"
[[ "$DETLIST" =~ ^[A-Za-z0-9_]+(\ [A-Za-z0-9_]+)*$ ]] || { log "NPTOOL_DETLIST: detector names separated by single spaces"; exit 1; }

ROOT_IN="${FUSION_NPTOOL_DIR:-$HOME/.cache/fusion/nptool}"
case "$ROOT_IN" in /*) : ;; *) log "FUSION_NPTOOL_DIR must be an absolute path"; exit 1 ;; esac
FORCE=0; REBUILD=0
case "${1:-}" in --force) FORCE=1 ;; --rebuild) REBUILD=1 ;; "") : ;; *) log "unknown option $1"; exit 1 ;; esac
mkdir -p "$ROOT_IN"
CACHE="$(cd "$ROOT_IN" && pwd -P)"
HOME_C="$(cd "$HOME" && pwd -P)"
case "$CACHE" in
  "/"|"$HOME_C"|"/usr"|"/usr/"*|"/etc"|"/etc/"*|"/bin"|"/bin/"*|"/System"|"/System/"*|"/Users"|"/home"|"/opt"|"/tmp"|"/private"|"/var")
    log "refusing unsafe FUSION_NPTOOL_DIR='$ROOT_IN' (resolves to $CACHE)"; exit 1 ;;
esac
ENV="$CACHE/env"; SRC="$CACHE/src"; ENVSH="$CACHE/env.sh"; BUILT="$CACHE/.built-by-fusion"
# ownership markers beside the directories, regular files, written before a directory is
# created, so an interrupted create is still ours (older installs kept them inside; accepted)
EMARK="$CACHE/.env-owned-by-fusion"; SMARK="$CACHE/.src-owned-by-fusion"
marked () {  # sidecar legacy
  local m
  for m in "$1" "$2"; do [ -f "$m" ] && [ ! -L "$m" ] && return 0; done
  return 1
}
HDR="# managed by FUSION install_nptool.sh"

# --- every refusal first: nothing is deleted before all of these pass
for d in "$ENV" "$SRC"; do
  if [ -L "$d" ]; then log "$d is a symbolic link; not using or deleting it"; exit 1; fi
done
[ ! -e "$ENV" ] || marked "$EMARK" "$ENV/.fusion-nptool-owned" || { log "$ENV exists but was not made by this script"; exit 1; }
[ ! -e "$SRC" ] || marked "$SMARK" "$SRC/.fusion-nptool-owned" || { log "$SRC exists but was not made by this script"; exit 1; }
if [ -L "$ENVSH" ]; then log "$ENVSH is a symbolic link; not replacing it"; exit 1; fi
if [ -e "$ENVSH" ] && ! head -1 "$ENVSH" | grep -qxF "$HDR"; then
  log "$ENVSH exists and was not written by this script; not overwriting it"; exit 1
fi
CONDA=""
for c in micromamba mamba conda; do command -v "$c" >/dev/null 2>&1 && { CONDA="$c"; break; }; done
if [ $FORCE -eq 1 ]; then
  [ -n "$CONDA" ] || { log "--force needs conda, mamba or micromamba to rebuild; nothing deleted"; exit 1; }
  command -v git >/dev/null || { log "--force needs git; nothing deleted"; exit 1; }
  rm -rf "${ENV:?}" "${SRC:?}" "$BUILT"
fi

# --- 1. conda environment
if [ ! -x "$ENV/bin/root-config" ] || [ ! -x "$ENV/bin/geant4-config" ]; then
  [ -n "$CONDA" ] || { log "no conda, mamba or micromamba found: install Miniforge first"; exit 1; }
  [ ! -e "$ENV" ] || rm -rf "${ENV:?}"       # ours (checked above) but incomplete
  rm -f "$BUILT"; touch "$EMARK"
  SUB=""; EXTRA=""
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) SUB="CONDA_SUBDIR=osx-arm64" ;;   # an x86 conda on Apple Silicon
    Linux-*) EXTRA="libgl-devel xorg-libxmu" ;;     # Geant4's OpenGL headers for NPSimulation
  esac
  # micromamba keeps its package cache under its root prefix: keep that inside our cache too
  [ "$CONDA" = micromamba ] && export MAMBA_ROOT_PREFIX="${MAMBA_ROOT_PREFIX:-$CACHE/mamba}"
  if [ "$CONDA" = conda ] && [ "$(conda config --show solver 2>/dev/null | awk '{print $2}')" != libmamba ]; then
    log "conda with the classic solver: this environment can take over an hour to solve (libmamba or micromamba: minutes); Miniforge ships mamba"
  fi
  log "creating $ENV with $CONDA (ROOT 6.32.16, Geant4 11.2.2 and data: about 2 GB to download)"
  # shellcheck disable=SC2086
  env $SUB "$CONDA" create -y -p "$ENV" -c conda-forge --override-channels \
      "root=6.32.16" "geant4=11.2.2" "python=3.13" gsl libboost-headers expat cmake make cxx-compiler $EXTRA >&2
fi

# --- 2. source at the pinned commit
if [ ! -d "$SRC/.git" ] || [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$PIN" ]; then
  command -v git >/dev/null || { log "git is needed"; exit 1; }
  [ ! -e "$SRC" ] || rm -rf "${SRC:?}"
  rm -f "$BUILT"; touch "$SMARK"
  log "fetching NPTool $PIN from $REPO (about 1.5 GB)"
  git init -q "$SRC"
  git -C "$SRC" remote add origin "$REPO"
  git -C "$SRC" fetch -q --depth 1 origin "$PIN"
  git -C "$SRC" checkout -q FETCH_HEAD
fi
[ "$(git -C "$SRC" rev-parse HEAD)" = "$PIN" ] || { log "source is not at $PIN"; exit 1; }
# every tracked file must be the pinned commit's (an edit anywhere would be compiled in); the
# only paths allowed to differ are the draft's two on a case-insensitive filesystem, which share
# their file with the working generator
DRAFT=(":!NPSimulation/EventGenerator/EventGeneratorAlphaPileup.cc" ":!NPSimulation/EventGenerator/EventGeneratorAlphaPileup.hh")
if ! git -C "$SRC" diff --quiet HEAD -- . "${DRAFT[@]}" || ! git -C "$SRC" diff --cached --quiet HEAD -- . "${DRAFT[@]}"; then
  log "tracked files differ from the pinned commit; resetting them: $(git -C "$SRC" diff --name-only HEAD -- . "${DRAFT[@]}" | head -5 | tr '\n' ' ')"
  git -C "$SRC" checkout -q HEAD -- . ; rm -f "$BUILT"
fi
# the case collision: the build needs the AlphaPileUp blobs under their own names
for f in NPSimulation/EventGenerator/EventGeneratorAlphaPileUp.cc NPSimulation/EventGenerator/EventGeneratorAlphaPileUp.hh; do
  want="$(git -C "$SRC" rev-parse "HEAD:$f")"
  if [ "$(git -C "$SRC" hash-object "$f" 2>/dev/null)" != "$want" ]; then
    git -C "$SRC" cat-file blob "$want" > "$SRC/$f"
    log "case-insensitive filesystem: wrote $f from the pinned commit"
    rm -f "$BUILT"
  fi
  [ "$(git -C "$SRC" hash-object "$f")" = "$want" ] || { log "$f does not match the pinned commit"; exit 1; }
done
# every requested detector must be one NPTool has, in both halves
for d in $DETLIST; do
  [ -d "$SRC/NPLib/Detectors/$d" ] && [ -d "$SRC/NPSimulation/Detectors/$d" ] \
    || { log "NPTOOL_DETLIST: '$d' is not a detector of this NPTool (see $SRC/NPSimulation/Detectors)"; exit 1; }
done

# --- 3. activation file (its ownership was checked above)
TMPENV="$(mktemp "$CACHE/.env.sh.XXXXXX")"
cat > "$TMPENV" <<EOF
$HDR
export CONDA_PREFIX="$ENV"
export PATH="$ENV/bin:\$PATH"
export HDF5_ROOT="$ENV"
export CMAKE_PREFIX_PATH="$ENV\${CMAKE_PREFIX_PATH:+:\$CMAKE_PREFIX_PATH}"
# every conda activation hook must succeed; the first failure fails the activation
for f in "$ENV"/etc/conda/activate.d/*.sh; do
  [ -f "\$f" ] || continue
  . "\$f" || { echo "env.sh: activation hook \$f failed" >&2; return 1 2>/dev/null || exit 1; }
done
. "$SRC/nptool.sh" >/dev/null || { echo "env.sh: nptool.sh failed" >&2; return 1 2>/dev/null || exit 1; }
# npsimulation links Geant4's Qt viewer and aborts without a display unless told otherwise
export QT_QPA_PLATFORM=offscreen
# ROOT macros reading NPTool output need the detector data classes' headers (TSSSDData, ...)
export ROOT_INCLUDE_PATH="$SRC/NPLib/include\${ROOT_INCLUDE_PATH:+:\$ROOT_INCLUDE_PATH}"
EOF
clean () { env -i HOME="$HOME" PATH=/usr/bin:/bin TMPDIR="${TMPDIR:-/tmp}" bash -c "$1" _ "$TMPENV"; }

# --- 4. build NPLib then NPSimulation, in place (upstream's layout); skipped if this commit and
#        detector list were built and validated before
STAMP="$PIN $DETLIST v3"
if [ $REBUILD -eq 1 ] || [ ! -f "$BUILT" ] || [ "$(cat "$BUILT")" != "$STAMP" ]; then
  rm -f "$BUILT"
  NJ="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)"
  log "building NPLib and NPSimulation with detectors '$DETLIST' ($NJ jobs, 1 to 30 minutes)"
  clean "set +u; . \"\$1\" >/dev/null 2>&1 || exit 9; set -e
    cd \"$SRC/NPLib\"
    cmake -DNPTOOL_DETLIST=\"$DETLIST\" ./ > cmake.log 2>&1 || { tail -30 cmake.log >&2; exit 11; }
    make -j$NJ > make.log 2>&1 || { tail -40 make.log >&2; exit 12; }
    make install > install.log 2>&1 || { tail -20 install.log >&2; exit 13; }
    cd \"$SRC/NPSimulation\"
    cmake -DNPTOOL_DETLIST=\"$DETLIST\" ./ > cmake.log 2>&1 || { tail -30 cmake.log >&2; exit 14; }
    make -j$NJ > make.log 2>&1 || { tail -40 make.log >&2; exit 15; }
    make install > install.log 2>&1 || { tail -20 install.log >&2; exit 16; }" \
    || { rm -f "$TMPENV"; log "build failed (logs: $SRC/NPLib/*.log, $SRC/NPSimulation/*.log)"; exit 1; }
fi

# --- 5. validate in a clean environment, every step by its exit status: the activation, the
#        simulator, and for each detector its simulation plugin and its data library
ok="$(clean 'set +u; . "$1" >/dev/null 2>&1 || exit 9
  npsimulation -h >/dev/null 2>&1 || exit 8
  for d in '"$DETLIST"'; do
    p="$(ls "$NPTOOL"/NPSimulation/lib/libNPS"$d".* 2>/dev/null | head -1)"; [ -n "$p" ] && [ -s "$p" ] || exit 7
    root -l -b -q -e "int r = gSystem->Load(\"libNP$d\"); gSystem->Exit(r < 0 ? 1 : 0);" >/dev/null 2>&1 || exit 6
  done
  echo ready' || true)"
[ "$ok" = ready ] || { rm -f "$TMPENV" "$BUILT"; log "validation failed (activation, npsimulation, or a detector's libraries); the next run rebuilds"; exit 1; }
mv -f "$TMPENV" "$ENVSH"
echo "$STAMP" > "$BUILT"       # only after everything above passed
log "NPTool ($PIN, detectors '$DETLIST') ready in $SRC"
echo "NPTOOL_ENV=$ENVSH"; echo "NPTOOL_HOME=$SRC"; echo "NPTOOL_DETECTORS=$DETLIST"
