#!/bin/bash
# install_nptool.sh: provision NPTool (NPLib + NPSimulation) and print on the last lines
#   NPTOOL_ENV=<file to source before running npsimulation or a ROOT macro on its output>
#   NPTOOL_HOME=<the NPTool tree, $NPTOOL after sourcing>
#   NPTOOL_DETECTORS=<detector list it was built with>
#
# Everything lives under ${FUSION_NPTOOL_DIR:-~/.cache/fusion/nptool}:
#   env/      a private conda-forge environment: ROOT 6.32.16, Geant4 11.2.2, Python 3.13, GSL,
#             Boost headers, expat, CMake, a C++ compiler (about 3 GB with Geant4's data)
#   src/      NPTool from gitlab.in2p3.fr/np/nptool at a pinned commit (about 1.5 GB; the
#             server is slow, allow 10 minutes), patched, built in place as upstream does
#   env.sh    activation: the conda environment, nptool.sh, and the three variables the
#             skill's trap list explains (QT_QPA_PLATFORM, ROOT_INCLUDE_PATH, NPTOOL)
# The user's own conda environments and any other NPTool tree are never touched.
#
#   install_nptool.sh                       find or build (detectors: $NPTOOL_DETLIST, default SSSD)
#   NPTOOL_DETLIST="SSSD MUST2" install_nptool.sh --rebuild   rebuild with another detector list
#   install_nptool.sh --force               delete the cached env and tree and start again
#
# Why these versions: NPTool's ROOT dictionaries do not build with ROOT 6.40 (checked
# 2026-11-30); ROOT 6.32 with Geant4 11.2 builds. Why a patch: at the pinned commit the
# alpha pile-up event generator does not compile. Its build entry names a file that does not
# exist (EventGeneratorAlphaPileUp.cc; the file is ...AlphaPileup.cc), and the file itself has
# two compile errors (a GetDouble call missing its unit argument; theta defined twice, once in
# degrees and once in radians), so upstream has never compiled it. Fixing it would mean
# guessing its physics; the patch leaves it out of the build instead (the build entry, its
# #include and its block in PrimaryGeneratorAction.cc) and changes nothing else. Consequence:
# an AlphaPileUp block in an event file is ignored.
set -euo pipefail
log () { echo "install_nptool: $*" >&2; }
PIN="867807d72ec55805e99acd7a243e320906b90101"
# NPTOOL_REPO: another URL or a local path holding the pinned commit, for networks that
# cannot reach gitlab.in2p3.fr (the commit is still checked by its hash)
REPO="${NPTOOL_REPO:-https://gitlab.in2p3.fr/np/nptool.git}"
DETLIST="${NPTOOL_DETLIST:-SSSD}"
[[ "$DETLIST" =~ ^[A-Za-z0-9_\ ]+$ ]] || { log "NPTOOL_DETLIST may hold detector names separated by spaces only"; exit 1; }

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
ENV="$CACHE/env"; SRC="$CACHE/src"; ENVSH="$CACHE/env.sh"
EMARK="$ENV/.fusion-nptool-owned"; SMARK="$SRC/.fusion-nptool-owned"; BUILT="$SRC/.fusion-nptool-built"
for d in "$ENV" "$SRC"; do
  if [ -L "$d" ]; then log "$d is a symbolic link; not using or deleting it"; exit 1; fi
done
[ ! -e "$ENV" ] || [ -f "$EMARK" ] || { log "$ENV exists but was not made by this script"; exit 1; }
[ ! -e "$SRC" ] || [ -f "$SMARK" ] || { log "$SRC exists but was not made by this script"; exit 1; }

CONDA=""
for c in micromamba mamba conda; do command -v "$c" >/dev/null 2>&1 && { CONDA="$c"; break; }; done
if [ $FORCE -eq 1 ]; then
  [ -n "$CONDA" ] || { log "--force needs conda, mamba or micromamba to rebuild; nothing deleted"; exit 1; }
  command -v git >/dev/null || { log "--force needs git; nothing deleted"; exit 1; }
  rm -rf "${ENV:?}" "${SRC:?}"
fi

# --- 1. conda environment
if [ ! -x "$ENV/bin/root-config" ] || [ ! -x "$ENV/bin/geant4-config" ]; then
  [ -n "$CONDA" ] || { log "no conda, mamba or micromamba found: install Miniforge first"; exit 1; }
  [ ! -e "$ENV" ] || rm -rf "${ENV:?}"       # ours (marker checked above) but incomplete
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
  touch "$EMARK"
fi

# --- 2. source at the pinned commit, patched
if [ ! -d "$SRC/.git" ] || [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$PIN" ]; then
  command -v git >/dev/null || { log "git is needed"; exit 1; }
  [ ! -e "$SRC" ] || rm -rf "${SRC:?}"
  log "fetching NPTool $PIN from $REPO (about 1.5 GB)"
  git init -q "$SRC"; touch "$SRC/.git/info/exclude"; echo ".fusion-nptool-*" >> "$SRC/.git/info/exclude"
  touch "$SMARK"
  git -C "$SRC" remote add origin "$REPO"
  git -C "$SRC" fetch -q --depth 1 origin "$PIN"
  git -C "$SRC" checkout -q FETCH_HEAD
fi
[ -f "$SMARK" ] || touch "$SMARK"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$PIN" ] || { log "source is not at $PIN"; exit 1; }
# the patch: start from the pinned files every time, so a re-run (or a changed patch) is exact
git -C "$SRC" checkout -q -- NPSimulation/EventGenerator/CMakeLists.txt NPSimulation/Core/PrimaryGeneratorAction.cc
python3 - "$SRC" <<'EOF'
import sys, pathlib
src = pathlib.Path(sys.argv[1])
pga = (
    '    blocks = parser.GetAllBlocksWithToken("AlphaPileUp");\n'
    '    if (blocks.size()>0) {\n'
    '        NPS::VEventGenerator* myEventGenerator = new EventGeneratorAlphaPileUp();\n'
    '        myEventGenerator->ReadConfiguration(parser);\n'
    '        myEventGenerator->InitializeRootOutput();\n'
    '        m_EventGenerator.push_back(myEventGenerator);\n'
    '    }\n'
    '    blocks.clear();\n')
edits = [
    ("NPSimulation/EventGenerator/CMakeLists.txt", "EventGeneratorAlphaPileUp.cc ", ""),
    ("NPSimulation/Core/PrimaryGeneratorAction.cc", '#include "EventGeneratorAlphaPileUp.hh"\n', ""),
    ("NPSimulation/Core/PrimaryGeneratorAction.cc", pga, ""),
]
for f, old, new in edits:
    p = src / f; s = p.read_text()
    if s.count(old) != 1:
        sys.exit(f"patch: expected text found {s.count(old)} times in {f}; the pinned source changed?")
    p.write_text(s.replace(old, new))
print("install_nptool: alpha pile-up generator left out of the build (3 edits)", file=sys.stderr)
EOF

# --- 3. activation file (env.sh is ours only if it carries the header line)
HDR="# managed by FUSION install_nptool.sh"
if [ -L "$ENVSH" ]; then log "$ENVSH is a symbolic link; not replacing it"; exit 1; fi
if [ -e "$ENVSH" ] && ! head -1 "$ENVSH" | grep -qxF "$HDR"; then
  log "$ENVSH exists and was not written by this script; not overwriting it"; exit 1
fi
TMPENV="$(mktemp "$CACHE/.env.sh.XXXXXX")"
cat > "$TMPENV" <<EOF
$HDR
export CONDA_PREFIX="$ENV"
export PATH="$ENV/bin:\$PATH"
export HDF5_ROOT="$ENV"
export CMAKE_PREFIX_PATH="$ENV\${CMAKE_PREFIX_PATH:+:\$CMAKE_PREFIX_PATH}"
for f in "$ENV"/etc/conda/activate.d/*.sh; do [ -f "\$f" ] && . "\$f"; done
. "$SRC/nptool.sh" >/dev/null
# npsimulation links Geant4's Qt viewer and aborts without a display unless told otherwise
export QT_QPA_PLATFORM=offscreen
# ROOT macros reading NPTool output need the detector data classes' headers (TSSSDData, ...)
export ROOT_INCLUDE_PATH="$SRC/NPLib/include\${ROOT_INCLUDE_PATH:+:\$ROOT_INCLUDE_PATH}"
EOF
clean () { env -i HOME="$HOME" PATH=/usr/bin:/bin TMPDIR="${TMPDIR:-/tmp}" bash -c "$1" _ "$TMPENV"; }

# --- 4. build NPLib then NPSimulation, in place (upstream's layout); skipped if already built
#        for this commit and detector list
STAMP="$PIN $DETLIST patch-2"
if [ $REBUILD -eq 1 ] || [ ! -f "$BUILT" ] || [ "$(cat "$BUILT")" != "$STAMP" ]; then
  rm -f "$BUILT"
  NJ="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)"
  log "building NPLib and NPSimulation with detectors '$DETLIST' ($NJ jobs, 10 to 30 minutes)"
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
  echo "$STAMP" > "$BUILT"
fi

# --- 5. validate in a clean environment: the tools exist and start, each detector's library
#        loads in ROOT
ok="$(clean 'set +u; . "$1" >/dev/null 2>&1 || exit 9; command -v npsimulation >/dev/null || exit 8
  for d in '"$DETLIST"'; do root -l -b -q -e "int r = gSystem->Load(\"libNP$d\"); gSystem->Exit(r < 0 ? 1 : 0);" >/dev/null 2>&1 || exit 7; done
  echo ready' || true)"
[ "$ok" = ready ] || { rm -f "$TMPENV"; log "validation failed: npsimulation missing or a detector library does not load ($ok)"; exit 1; }
mv -f "$TMPENV" "$ENVSH"
log "NPTool ($PIN, detectors '$DETLIST') ready in $SRC"
echo "NPTOOL_ENV=$ENVSH"; echo "NPTOOL_HOME=$SRC"; echo "NPTOOL_DETECTORS=$DETLIST"
