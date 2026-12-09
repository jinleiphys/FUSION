#!/usr/bin/env python3
"""npcheck: static scan of NPTool inputs and run scripts for the silent traps this skill lists.

    npcheck.py DIR_OR_FILE [...]     scan, one line per finding, exit 1 if any
    npcheck.py --selftest            each check must fire on its own bad case, and only there

Input files (*.detector *.reaction *.source *.config, project.config) are read the way NPTool
reads them (NPLib/Core/NPInputParser.cxx at the pinned commit): a line holding a '%' anywhere,
or nothing but spaces, is a comment and is dropped whole; a line's level is its number of
leading SPACES (a tab does not count); a level-0 line starts a block, and the next physical line
is then added to that block without being checked. Every check targets an input that runs,
exits 0 and gives a plausible number. A finding is a prompt to read the line, not a proof.

Checks
  SWALLOWED_BLOCK  a block name (a bare word, no '=') read as a line of the block above it:
                   it came directly after that block's name, so the block it starts is never
                   built. NPTool's example SSSD.detector puts "SSSDArray" over "SSSD" with a
                   comment line between, which saves it; copied without the comment, the SSSD
                   vanishes (seen in the test). A stray text line without '%' does the same to
                   the block under it.
  KEY_AS_BLOCK     a key line (with '=') at level 0, not right after a block name: NPTool starts
                   a new block with it, and the key never reaches the block it belongs to
                   (unindented, or indented with a tab; NPTool's own e611.detector has two).
  INLINE_COMMENT   a key line with a '%' after its content: the whole line is a comment to NPTool,
                   so the key is silently missing.
  CRLF             Windows line endings: NPTool keeps the carriage return and builds no block.
  NO_SEED          npsimulation run without --random-seed, with seed 0, with the same literal seed
                   in two calls of one script, or with a literal seed inside a loop: those runs
                   repeat the same events.
  TEE_MASK         npsimulation piped into another command in a shell script whose pipefail is
                   not on at that point: the pipeline returns the last command's status, so an
                   abort (for example Qt without a display) reads as success.
  PROJECT_PATHS    a project.config that sets some paths but not all of AnalysisOutput,
                   SimulationOutput and EnergyLoss (with the file present NPTool takes every path
                   from it), or that writes $NPTOOL in a path (NPTool does not expand it).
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


def is_comment(line):
    """NPTool: empty after stripping spaces, or any '%' anywhere."""
    return line.strip(" ") == "" or "%" in line


def level(line):
    return len(line) - len(line.lstrip(" "))


def nptool_blocks(text):
    """[(header_lineno, header, [(lineno, line), ...])] exactly as ReadFile builds them."""
    lines = text.split("\n")
    blocks, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not is_comment(line) and level(line) == 0:
            blocks.append((i + 1, line, []))
            i += 1
            if i < len(lines) and not is_comment(lines[i]):
                blocks[-1][2].append((i + 1, lines[i]))       # added unchecked
                i += 1
            continue
        if blocks and not is_comment(line):
            blocks[-1][2].append((i + 1, line))
        i += 1
    return blocks


def scan_input(f, text):
    out = []
    if "\r" in text:
        out.append(("CRLF", f, 1, "Windows line endings: NPTool keeps the carriage return in every token and "
                    "builds no block from this file; convert it to Unix line endings"))
    for hl, head, body in nptool_blocks(text):
        word = head.strip().split()[0] if head.strip() else ""
        if "=" in head:
            out.append(("KEY_AS_BLOCK", f, hl,
                f"key line '{head.strip()[:40]}' starts a block of its own (it is at level 0: no leading "
                "spaces, or a tab), so the key never reaches the block above; indent it with spaces"))
        for ln, line in body:
            s = line.strip()
            if s and "=" not in s and ":" not in s and level(line) == 0:
                out.append(("SWALLOWED_BLOCK", f, ln,
                    f"block '{s}' comes directly after the line '{head.strip()[:30]}' and is read as one of its "
                    "lines: it is never built, without an error. Delete the line above it, or put a comment "
                    "line between"))
    for i, line in enumerate(text.split("\n"), 1):
        before = line.split("%", 1)[0]
        if "%" in line and "=" in before and before.strip():
            out.append(("INLINE_COMMENT", f, i,
                f"'{before.strip()[:40]}' is followed by a '%': NPTool drops the whole line, so this key "
                "is missing; put the comment on a line of its own"))
    if os.path.basename(f) == "project.config":
        vals = {b.split("=")[0].strip().lower(): b.split("=", 1)[1].strip()
                for _, h, body in nptool_blocks(text) for _, b in body if "=" in b}
        keys = {k for k, v in vals.items() if v}            # an empty value is as good as missing
        need = {"analysisoutput", "simulationoutput", "energyloss"}
        if set(vals) & need and not need <= keys:
            out.append(("PROJECT_PATHS", f, 1,
                f"project.config lacks (or leaves empty) {', '.join(sorted(need - keys))}: with this file present NPTool leaves "
                "those paths empty; set every one, as full paths"))
        if any("$NPTOOL" in l or "${NPTOOL}" in l for l in text.split("\n") if not is_comment(l)):
            out.append(("PROJECT_PATHS", f, 1, "project.config writes $NPTOOL in a path: NPTool does not "
                        "expand variables there; write the full path"))
    return out


def is_shell(path, text):
    return path.endswith(".sh") or bool(re.match(r"#!.*\b(ba|z|k)?sh\b", text))


def scan_code(f, text):
    out = []
    shell = is_shell(f, text)
    raw = text.replace("\\\n", " ")                       # join continued lines
    if shell or f.endswith(".py"):
        lines = [l.split("#", 1)[0] if not l.startswith("#!") else "" for l in raw.split("\n")]
    else:
        lines = [l.split("//", 1)[0] for l in raw.split("\n")]
    pipefail, seeds, loop = False, {}, 0
    for i, l in enumerate(lines, 1):
        loop += len(re.findall(r"\bdo\b", l)) - len(re.findall(r"\bdone\b", l)) if shell else 0
        if shell and re.search(r"\bset\s+(-\w*o\s+pipefail|-o\s+pipefail)", l):
            pipefail = True
        if shell and re.search(r"\bset\s+\+o\s+pipefail", l):
            pipefail = False
        if not re.search(r"\bnpsimulation\b", l) or re.search(r"(--help|\s-h)(\s|$)", l):
            continue
        m = re.search(r"--random-seed\s+['\"]?([^\s'\";|&]+)", l)
        inloop = loop > 0 or (shell and re.search(r"\bdo\b", l))
        if not m:
            out.append(("NO_SEED", f, i, "npsimulation without --random-seed: every run repeats the same events"))
        elif m.group(1) == "0":
            out.append(("NO_SEED", f, i, "--random-seed 0 does not set a seed: the run repeats the default one"))
        elif m.group(1).isdigit():
            if inloop:
                out.append(("NO_SEED", f, i, f"the literal seed {m.group(1)} is inside a loop: every pass repeats "
                            "the same events; derive the seed from the loop variable"))
            elif m.group(1) in seeds:
                out.append(("NO_SEED", f, i, f"seed {m.group(1)} already used on line {seeds[m.group(1)]}: "
                            "the two runs are the same run"))
            seeds.setdefault(m.group(1), i)
        if shell and re.search(r"(?<!\|)\|(?!\|)", l) and not pipefail:
            out.append(("TEE_MASK", f, i,
                "npsimulation piped without pipefail on: an abort reads as success; 'set -o pipefail' first, "
                "or redirect to a file and check $?"))
    return out


def scan(paths):
    findings = []
    for f in files_of(paths):
        try:
            text = open(f, errors="replace", newline="").read()   # keep \r: NPTool sees it
        except OSError:
            continue
        if f.endswith(INPUT_EXT) or os.path.basename(f) == "project.config":
            findings += scan_input(f, text)
        elif f.endswith(CODE_EXT) or is_shell(f, text):
            findings += scan_code(f, text)
    return findings


def report(findings):
    for cid, f, i, msg in findings:
        print(f"NPCHECK WARN {cid} {f}:{i}: {msg}")
    print(f"NPCHECK {'OK' if not findings else 'FINDINGS'} {len(findings)}")
    return 1 if findings else 0


RUN = "npsimulation -D a.detector -E a.source -O x -B run.mac"
CASES = {
    "swallowed_bad": ({"a.detector": "SSSDArray\nSSSD\n THETA= 0 deg\n R= 100 mm\n"}, {"SWALLOWED_BLOCK"}),
    "swallowed_bad_target": ({"a.detector": "SSSDArray\nTarget\n Thickness= 1 um\nSSSD\n R= 100 mm\n"}, {"SWALLOWED_BLOCK"}),
    "swallowed_bad_stray_text": ({"a.detector": "% a comment\nleftover text.)\nTarget\n Thickness= 1 um\n"}, {"SWALLOWED_BLOCK"}),
    "swallowed_good_comment": ({"a.detector": "SSSDArray\n% a comment\nSSSD\n R= 100 mm\n"}, set()),
    "swallowed_good_blank": ({"a.reaction": "Beam\n Particle= 132Sn\n\nTwoBodyReaction\n Beam= 132Sn\n"}, set()),
    "good_normal": ({"a.detector": "Target\n Thickness= 0.1 micrometer\n Material= CD2\nSSSD\n THETA= 0 deg\n R= 100 mm\n"}, set()),
    "good_unindented_first_key": ({"a.detector": "SSSD\nR= 100 mm\n THETA= 0 deg\n"}, set()),
    "swallowed_bad_two_words": ({"a.detector": "Sharc\nSharc QQQ\n R= 100 mm\n"}, {"SWALLOWED_BLOCK"}),
    "crlf_bad": ({"a.detector": "Target\r\n Thickness= 1 um\r\nSSSD\r\n R= 100 mm\r\n"}, {"CRLF"}),
    "key_as_block_bad": ({"e611.detector": "Chio\nA= 1 2 3 mm\nB= 4 5 6 mm\nC= 7 8 9 mm\nD= 1 1 1 mm\n"}, {"KEY_AS_BLOCK"}),
    "key_as_block_tab": ({"a.detector": "SSSD\n THETA= 0 deg\n\tR= 100 mm\n"}, {"KEY_AS_BLOCK"}),
    "inline_comment_bad": ({"a.detector": "SSSD\n THETA= 0 deg\n R= 100 mm % distance\n"}, {"INLINE_COMMENT"}),
    "noseed_bad": ({"run.sh": f"#!/bin/bash\n{RUN} > x.log 2>&1\n"}, {"NO_SEED"}),
    "noseed_zero": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 0 > x.log 2>&1\n"}, {"NO_SEED"}),
    "noseed_repeated": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 7 > x.log 2>&1\n{RUN} --random-seed 7 > y.log 2>&1\n"}, {"NO_SEED"}),
    "noseed_quoted_repeated": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed '7' > x.log 2>&1\n{RUN} --random-seed \"7\" > y.log 2>&1\n"}, {"NO_SEED"}),
    "noseed_fixed_in_loop": ({"run.sh": f"#!/bin/bash\nfor i in 1 2 3; do\n  {RUN} --random-seed 5 > x$i.log 2>&1\ndone\n"}, {"NO_SEED"}),
    "noseed_good": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 7 > x.log 2>&1\n{RUN} --random-seed 8 > y.log 2>&1\n"}, set()),
    "noseed_good_variable": ({"run.sh": f"#!/bin/bash\nfor s in 1 2; do {RUN} --random-seed $s > x$s.log 2>&1; done\n"}, set()),
    "tee_bad": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 7 | tee x.log\n"}, {"TEE_MASK"}),
    "tee_bad_continued": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 7 \\\n  | tee x.log\n"}, {"TEE_MASK"}),
    "tee_bad_turned_off": ({"run.sh": f"#!/bin/bash\nset -o pipefail\nset +o pipefail\n{RUN} --random-seed 7 | tee x.log\n"}, {"TEE_MASK"}),
    "tee_good_pipefail": ({"run.sh": f"#!/bin/bash\nset -o pipefail\n{RUN} --random-seed 7 | tee x.log\n"}, set()),
    "tee_good_or": ({"run.sh": f"#!/bin/bash\n{RUN} --random-seed 7 || exit 1\n"}, set()),
    "noseed_comment": ({"run.sh": "#!/bin/bash\n# npsimulation -D a.detector\n"}, set()),
    "project_bad": ({"project.config": "Project\n SimulationOutput= ./out/\n"}, {"PROJECT_PATHS"}),
    "project_bad_variable": ({"project.config": "Project\n AnalysisOutput= ./out/\n SimulationOutput= ./out/\n EnergyLoss= $NPTOOL/Inputs/EnergyLoss/\n"}, {"PROJECT_PATHS"}),
    "project_good_comment_mentions": ({"project.config": "% outputs would go to $NPTOOL/Outputs\nProject\n AnalysisOutput= ./out/\n SimulationOutput= ./out/\n EnergyLoss= /np/Inputs/EnergyLoss/\n"}, set()),
    "project_bad_empty": ({"project.config": "Project\n AnalysisOutput= ./out/\n SimulationOutput=\n EnergyLoss=\n"}, {"PROJECT_PATHS"}),
    "project_good_lowercase": ({"project.config": "Project\n analysisoutput= ./out/\n simulationoutput= ./out/\n energyloss= /np/Inputs/EnergyLoss/\n"}, set()),
    "project_good": ({"project.config": "Project\n AnalysisOutput= ./out/\n SimulationOutput= ./out/\n EnergyLoss= /np/Inputs/EnergyLoss/\n"}, set()),
}


def selftest():
    bad = 0
    for name, (tree, want) in CASES.items():
        with tempfile.TemporaryDirectory() as d:
            for fn, body in tree.items():
                with open(os.path.join(d, fn), "w", newline="") as fh:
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
