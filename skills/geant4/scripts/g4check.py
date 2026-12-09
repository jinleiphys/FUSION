#!/usr/bin/env python3
"""g4check: static scan of a Geant4 application for the silent traps this skill lists.

    g4check.py DIR_OR_FILE [...]      scan, print one line per finding, exit 1 if any
    g4check.py --selftest             run the built-in cases (each check must fire on its
                                      own bad case, and only there)

Scans *.cc *.cpp *.cxx *.hh *.h *.hpp *.mac *.in. Every check targets an error that compiles,
runs, exits 0 and gives a plausible number; errors the compiler or Geant4 itself reports are
deliberately not checked here. A finding is a prompt to look, not a proof: read the line it
names and decide.

Checks
  RDM_THRESHOLD   a radioactive ion is the source (GetIon, G4IonTable, /gun/ion, /gps/ion) and
                  radioactive decay is used, but nothing raises the threshold for very long
                  decay times. Since Geant4 11.2 nuclides with half-life above 1 year
                  (60Co, 137Cs, 22Na, 226Ra, ...) are then NOT decayed, without a warning.
  PROCESS_NAME    the code tests for the process name "nCapture" while the geometry holds
                  3He, 10B or 6Li. Under the HP models 3He(n,p), 10B(n,alpha) and 6Li(n,t) are
                  filed as "neutronInelastic"; "nCapture" is radiative capture only, so a
                  counter keyed on it reads ~0. Identify the reaction by its products.

Not checked, on purpose: unit mixing (SI numbers next to Geant4 units). A literal scan flagged
correct code (8.314*joule/(mole*kelvin) is fine) as often as wrong code, so the check is a
runtime one instead: print the material through Geant4's own getters (see SKILL.md).
"""
import os
import re
import sys
import tempfile

EXT = (".cc", ".cpp", ".cxx", ".hh", ".h", ".hpp", ".mac", ".in")

RDM_USE = re.compile(r"G4RadioactiveDecayPhysics|G4Radioactivation\b|G4RadioactiveDecay\b|"
                     r"/process/had/rdm/|\bShielding\b|\bLBE\b|_HP_RDM|G4EmLivermorePolarized_RDM")
ION_SOURCE = re.compile(r"GetIon\s*\(|G4IonTable|/gun/ion\b|/gps/ion\b|/gps/particle\s+ion\b")
RDM_FIX = re.compile(r"SetTimeThresholdForRadioactiveDecay|thresholdForVeryLongDecayTime")
NCAP = re.compile(r"\"nCapture\"")
LIGHT_ABSORBER = re.compile(r"\bHe3\b|\b3He\b|\bhe3\b|\bB10\b|\b10B\b|\bLi6\b|\b6Li\b|"
                            r"G4Isotope\s*\(\s*\"[^\"]*\"\s*,\s*(2\s*,\s*3|5\s*,\s*10|3\s*,\s*6)\b")
def files_of(paths):
    out = []
    for p in paths:
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("build", "CMakeFiles")]
                out += [os.path.join(root, n) for n in sorted(names) if n.endswith(EXT)]
        else:
            print(f"g4check: no such file or directory: {p}", file=sys.stderr)
            sys.exit(2)
    return out


def strip_comment(line, path):
    if path.endswith(".mac") or path.endswith(".in"):
        return line.split("#", 1)[0]
    return line.split("//", 1)[0]


def scan(paths):
    text = {}
    for f in files_of(paths):
        with open(f, errors="replace") as fh:
            text[f] = [strip_comment(l, f) for l in fh.read().splitlines()]
    findings = []
    every = "\n".join("\n".join(v) for v in text.values())

    if ION_SOURCE.search(every) and not RDM_FIX.search(every):
        for f, lines in text.items():
            for i, l in enumerate(lines, 1):
                if RDM_USE.search(l) and not l.lstrip().startswith("#include"):
                    findings.append(("RDM_THRESHOLD", f, i,
                        "radioactive decay used, threshold for very long decay times never raised: "
                        "nuclides with T1/2 > 1 y will not decay. Before the physics is built: "
                        "G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year);"))
                    break

    if LIGHT_ABSORBER.search(every):
        for f, lines in text.items():
            for i, l in enumerate(lines, 1):
                if NCAP.search(l):
                    findings.append(("PROCESS_NAME", f, i,
                        "\"nCapture\" tested while 3He/10B/6Li is present: their (n,p)/(n,alpha)/(n,t) "
                        "is \"neutronInelastic\" under HP; tag the reaction by its products"))

    return findings


def report(findings):
    for cid, f, i, msg in findings:
        print(f"G4CHECK WARN {cid} {f}:{i}: {msg}")
    print(f"G4CHECK {'OK' if not findings else 'FINDINGS'} {len(findings)}")
    return 1 if findings else 0


# --- self-test: each bad case must raise exactly its own check, each good case nothing
CASES = {
    "rdm_bad": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n',
                 "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_gps": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n',
                     "run.mac": '/gps/particle ion\n/gps/ion 27 60\n'}, {"RDM_THRESHOLD"}),
    "rdm_no_ion": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, set()),
    "rdm_good": ({"Gen.cc": 'GetIon(27, 60, 0.);\n', "Phys.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1e60*year);\n'
                             'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, set()),
    "rdm_good_macro": ({"Gen.cc": 'GetIon(27, 60, 0.);\n', "Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n',
                        "run.mac": '/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year\n'}, set()),
    "rdm_include_only": ({"Gen.cc": 'GetIon(27, 60, 0.);\n', "Phys.cc": '#include "G4RadioactiveDecayPhysics.hh"\n'}, set()),
    "rdm_comment_only": ({"Gen.cc": 'GetIon(27, 60, 0.);\n', "Phys.cc": '// G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1e60*year);\n'
                                     'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, {"RDM_THRESHOLD"}),
    "ncap_bad": ({"Det.cc": 'auto iso = new G4Isotope("He3", 2, 3, 3.016*g/mole);\n',
                  "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_isotope_only": ({"Det.cc": 'auto iso = new G4Isotope("helium", 2, 3, 3.016*g/mole);\n',
                               "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_good": ({"Det.cc": 'auto ge = nist->FindOrBuildMaterial("G4_Ge");\n',
                   "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, set()),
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
