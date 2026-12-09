#!/usr/bin/env python3
"""npcheck: static scan of NPTool inputs and run scripts for the silent traps this skill lists.

    npcheck.py DIR_OR_FILE [...]     scan, one line per finding, exit 1 if any
    npcheck.py --selftest            each check must fire on its own bad case, and only there

Files: NPTool inputs (*.detector *.reaction *.source *.config, and project.config), shell
scripts (*.sh, and files whose first line is a shell #!), ROOT macros and C++ (*.C *.cc *.cxx).
Every check targets an error that runs, exits 0 and gives a plausible number. A finding is a
prompt to read the line, not a proof.

Checks
  STACKED_HEADER   two block names on consecutive lines of an NPTool input file. NPTool's
                   parser (NPInputParser.cxx, ReadFile) starts a block at an unindented line
                   and then adds the NEXT physical line to that block without checking it, so
                   a block name right after another is swallowed: the block vanishes, no error,
                   exit 0. NPTool's example SSSD.detector puts "SSSDArray" over "SSSD" with a
                   comment line between, which saves it; copied without the comment, the SSSD
                   vanishes (seen in the test). An unindented key line (A= ..., as in the shipped
                   e611.detector) is read as a block start the same way.
  NO_SEED          npsimulation run without --random-seed: every run repeats the same events,
                   so two runs are one run counted twice.
  TEE_MASK         npsimulation piped into tee (or another command) in a script without
                   "set -o pipefail": the pipeline returns the last command's status, so an
                   abort (for example Qt without a display) reads as success.
  PROJECT_PATHS    a project.config that sets some output paths but not all of AnalysisOutput,
                   SimulationOutput and EnergyLoss: with the file present, NPTool takes every
                   path from it and leaves the missing ones empty (energy-loss tables then are
                   not found).
"""
import os
import re
import sys
import tempfile

INPUT_EXT = (".detector", ".reaction", ".source", ".config")
CODE_EXT = (".sh", ".C", ".cc", ".cxx", ".py")


def files_of(paths):
    out = []
    for p in paths:
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("build", "CMakeFiles", "out")]
                out += [os.path.join(root, n) for n in sorted(names)]
        else:
            print(f"npcheck: no such file or directory: {p}", file=sys.stderr)
            sys.exit(2)
    return out


def is_shell(path, text):
    return path.endswith(".sh") or text.startswith("#!") and re.match(r"#!.*\b(ba|z|k)?sh\b", text)


def comment(line):
    """NPTool input comment: '%' anywhere starts one; a line that is empty after it is a comment."""
    return line.split("%", 1)[0].strip() == ""


def scan(paths):
    findings = []
    for f in files_of(paths):
        try:
            text = open(f, errors="replace").read()
        except OSError:
            continue
        name = os.path.basename(f)
        if f.endswith(INPUT_EXT) or name == "project.config":
            lines = text.splitlines()
            for i in range(len(lines) - 1):
                a, b = lines[i], lines[i + 1]
                if not comment(a) and not comment(b) and not a[:1].isspace() and not b[:1].isspace():
                    findings.append(("STACKED_HEADER", f, i + 2,
                        f"unindented line '{b.split('%')[0].strip()[:40]}' right after unindented line "
                        f"'{a.split('%')[0].strip()[:40]}': NPTool starts a block at an unindented line and adds "
                        "the next line to it unchecked, so this line is swallowed without an error. Indent "
                        "key lines; separate two block names with a comment line, or delete the first"))
            if name == "project.config":
                keys = set(re.findall(r"^\s*(\w+)\s*=", text, re.M))
                need = {"AnalysisOutput", "SimulationOutput", "EnergyLoss"}
                if keys & need and not need <= keys:
                    findings.append(("PROJECT_PATHS", f, 1,
                        f"project.config lacks {', '.join(sorted(need - keys))}: with this file present NPTool "
                        "leaves those paths empty; set every one (EnergyLoss= $NPTOOL/Inputs/EnergyLoss/)"))
            continue
        if not (f.endswith(CODE_EXT) or is_shell(f, text)):
            continue
        code = [l.split("#", 1)[0] if (f.endswith((".sh", ".py")) or is_shell(f, text)) else l.split("//", 1)[0]
                for l in text.splitlines()]
        pipefail = any(re.search(r"set\s+(-\w*o\s+pipefail|-\w*o\w*\s+pipefail)|set -o pipefail|pipefail", l) for l in code)
        for i, l in enumerate(code, 1):
            if not re.search(r"\bnpsimulation\b", l) or re.search(r"--help|-h\b", l):
                continue
            if not re.search(r"--random-seed\b", l):
                findings.append(("NO_SEED", f, i,
                    "npsimulation without --random-seed: every run repeats the same events; pass a different "
                    "seed per run"))
            if re.search(r"(?<!\|)\|(?!\|)", l) and not pipefail and is_shell(f, text):
                findings.append(("TEE_MASK", f, i,
                    "npsimulation output piped without 'set -o pipefail': an abort reads as success; add "
                    "pipefail or redirect to a file and check $?"))
    return findings


def report(findings):
    for cid, f, i, msg in findings:
        print(f"NPCHECK WARN {cid} {f}:{i}: {msg}")
    print(f"NPCHECK {'OK' if not findings else 'FINDINGS'} {len(findings)}")
    return 1 if findings else 0


GOOD_DET = "Target\n Thickness= 0.1 micrometer\n Material= CD2\nSSSD\n THETA= 0 deg\n R= 100 mm\n"
CASES = {
    "stacked_bad": ({"a.detector": "SSSDArray\nSSSD\n THETA= 0 deg\n R= 100 mm\n"}, {"STACKED_HEADER"}),
    "stacked_bad_target": ({"a.detector": "SSSDArray\nTarget\n Thickness= 1 um\nSSSD\n R= 100 mm\n"}, {"STACKED_HEADER"}),
    "stacked_good_comment": ({"a.detector": "SSSDArray\n% a comment\nSSSD\n R= 100 mm\n"}, set()),
    "stacked_good_blank": ({"a.detector": "Beam\n Particle= 132Sn\n\nTwoBodyReaction\n Beam= 132Sn\n"}, set()),
    "stacked_good_normal": ({"a.detector": GOOD_DET}, set()),
    "noseed_bad": ({"run.sh": "#!/bin/bash\nnpsimulation -D a.detector -E a.source -O x -B run.mac > x.log 2>&1\n"}, {"NO_SEED"}),
    "noseed_good": ({"run.sh": "#!/bin/bash\nnpsimulation -D a.detector -E a.source -O x -B run.mac --random-seed 7 > x.log 2>&1\n"}, set()),
    "tee_bad": ({"run.sh": "#!/bin/bash\nnpsimulation -D a.detector -E a.source -O x -B run.mac --random-seed 7 | tee x.log\n"}, {"TEE_MASK"}),
    "tee_good_pipefail": ({"run.sh": "#!/bin/bash\nset -o pipefail\nnpsimulation -D a.detector -E a.source -O x -B run.mac --random-seed 7 | tee x.log\n"}, set()),
    "tee_good_or": ({"run.sh": "#!/bin/bash\nnpsimulation -D a.detector -E a.source -O x -B run.mac --random-seed 7 || exit 1\n"}, set()),
    "noseed_comment": ({"run.sh": "#!/bin/bash\n# npsimulation -D a.detector\n"}, set()),
    "project_bad": ({"project.config": "Project\n SimulationOutput= ./out/\n"}, {"PROJECT_PATHS"}),
    "project_good": ({"project.config": "Project\n AnalysisOutput= ./out/\n SimulationOutput= ./out/\n EnergyLoss= /np/Inputs/EnergyLoss/\n"}, set()),
}


def selftest():
    bad = 0
    for name, (tree, want) in CASES.items():
        with tempfile.TemporaryDirectory() as d:
            for fn, body in tree.items():
                with open(os.path.join(d, fn), "w") as fh:
                    fh.write(body)
            got = {c for c, *_ in scan([d])}
        ok = got == want
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
    print(f"SELFTEST {'OK' if not bad else 'FAILED'} {len(CASES) - bad}/{len(CASES)}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(report(scan(sys.argv[1:])))
