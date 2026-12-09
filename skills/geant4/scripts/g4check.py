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
  RDM_THRESHOLD   a radioactive ion is the source (GetIon with Z >= 3 or unknown, /gun/ion,
                  /gps/ion) and radioactive decay is in the physics (G4RadioactiveDecayPhysics,
                  G4Radioactivation, or a reference list that registers it: *_HP, *_AllHP,
                  *_HPT, Shielding*, LBE), but the threshold for very long decay times is not
                  raised effectively. Since Geant4 11.2 a nuclide whose MEAN LIFE exceeds the
                  threshold (1 year by default) is not decayed, and a decay whose sampled time
                  exceeds it is dropped, without a warning (60Co, 137Cs, 22Na, 226Ra, ...).
                  Also raised when the only fix is ineffective: the UI command placed before
                  /run/initialize in the same macro (it does not exist yet and is rejected),
                  or a value below 1000 years.
  PROCESS_NAME    the code tests for the process name "nCapture" while the geometry holds
                  3He, boron or lithium (isotopes, NIST materials, elements). Under the HP
                  models 3He(n,p), 10B(n,alpha) and 6Li(n,t) are filed as "neutronInelastic";
                  "nCapture" is radiative capture only, so a counter keyed on it reads ~0.
                  Identify the reaction by its products.

Limits: the scan cannot tell whether a macro is actually executed, nor whether a C++ setter
runs before the physics list is built; a fix found anywhere in the tree clears the finding.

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
                     r"/process/had/rdm/|\bShielding\w*|\bLBE\b|\b[A-Z][A-Za-z_]*_(?:HP|AllHP|HPT)\b|"
                     r"_RDM\b")
ION_SOURCE = re.compile(r"GetIon\s*\(\s*(\d+)?|/gun/ion\s*(\d+)?|/gps/ion\s*(\d+)?")
CPP_FIX = re.compile(r"SetTimeThresholdForRadioactiveDecay\s*\(\s*([0-9.eE+-]+)?\s*\*?\s*(\w+)?")
UI_FIX = re.compile(r"thresholdForVeryLongDecayTime\s+([0-9.eE+-]+)\s*(\w+)?")
RUN_INIT = re.compile(r"^\s*/run/initialize\b")
YEARS = {"year": 1.0, "y": 1.0, "s": 1 / 3.15576e7, "second": 1 / 3.15576e7, "ns": 1e-9 / 3.15576e7,
         "ms": 1e-3 / 3.15576e7, "ps": 1e-12 / 3.15576e7, "us": 1e-6 / 3.15576e7, "min": 60 / 3.15576e7,
         "minute": 60 / 3.15576e7, "h": 3600 / 3.15576e7, "hour": 3600 / 3.15576e7, "d": 1 / 365.25,
         "day": 1 / 365.25}
MIN_YEARS = 1000.0
NCAP = re.compile(r"\"nCapture\"")
LIGHT_ABSORBER = re.compile(r"\bHe3\b|\b3He\b|\bhe3\b|\bB10\b|\b10B\b|\bLi6\b|\b6Li\b|"
                            r"G4Isotope\s*\(\s*\"[^\"]*\"\s*,\s*(2\s*,\s*3|5\s*,\s*10|3\s*,\s*6)\b|"
                            r"\"G4_(?:B|Li)\"|\"G4_(?:BORON|LITHIUM)_\w*\"|"
                            r"FindOrBuildElement\s*\(\s*\"(?:B|Li|Boron|Lithium)\"|"
                            r"\b(?:[Bb]oron|[Ll]ithium)\b|G4Element\s*\([^)]*\"(?:B|Li)\"")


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


def strip_comments(text, path):
    """Remove comments, keeping line numbers."""
    if path.endswith(".mac") or path.endswith(".in"):
        return [l.split("#", 1)[0] for l in text.splitlines()]
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return [l.split("//", 1)[0] for l in text.splitlines()]


def to_years(num, unit):
    try:
        v = float(num)
    except (TypeError, ValueError):
        return None
    return v * YEARS.get((unit or "year").lower(), 1.0) if (unit or "year").lower() in YEARS else None


def scan(paths):
    text = {}
    for f in files_of(paths):
        with open(f, errors="replace") as fh:
            text[f] = strip_comments(fh.read(), f)
    findings = []
    every = "\n".join("\n".join(v) for v in text.values())

    # ---- RDM_THRESHOLD
    radioactive_source = False
    for m in ION_SOURCE.finditer(every):
        z = next((g for g in m.groups() if g), None)
        if z is None or int(z) >= 3:
            radioactive_source = True
    rdm_line = None
    for f, lines in text.items():
        for i, l in enumerate(lines, 1):
            if RDM_USE.search(l) and not l.lstrip().startswith("#include"):
                rdm_line = rdm_line or (f, i)
    if radioactive_source and rdm_line:
        good, bad = [], []
        for f, lines in text.items():
            is_mac = f.endswith((".mac", ".in"))
            for i, l in enumerate(lines, 1):
                for rx in (CPP_FIX, UI_FIX):
                    m = rx.search(l)
                    if not m:
                        continue
                    y = to_years(m.group(1), m.group(2))
                    if y is not None and y < MIN_YEARS:
                        bad.append((f, i, f"threshold set to {m.group(1)} {m.group(2) or ''} (< {MIN_YEARS:g} y): "
                                          "decays with a sampled time beyond it are still dropped; use 1.e+60*year"))
                    elif rx is UI_FIX and is_mac and any(RUN_INIT.search(x) for x in lines[i:]):
                        bad.append((f, i, "UI threshold command placed BEFORE /run/initialize: the command does "
                                          "not exist yet and is rejected; move it after /run/initialize"))
                    else:
                        good.append((f, i))
        if not good:
            if bad:
                for f, i, msg in bad:
                    findings.append(("RDM_THRESHOLD", f, i, msg))
            else:
                f, i = rdm_line
                findings.append(("RDM_THRESHOLD", f, i,
                    "radioactive source with radioactive decay, threshold for very long decay times never raised: "
                    "nuclides with mean life > 1 y are not decayed. Before the physics is built: "
                    "G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year); "
                    "or after /run/initialize: /process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year"))

    # ---- PROCESS_NAME
    if LIGHT_ABSORBER.search(every):
        for f, lines in text.items():
            for i, l in enumerate(lines, 1):
                if NCAP.search(l):
                    findings.append(("PROCESS_NAME", f, i,
                        "\"nCapture\" tested while 3He/B/Li is present: their (n,p)/(n,alpha)/(n,t) "
                        "is \"neutronInelastic\" under HP; tag the reaction by its products"))
    return findings


def report(findings):
    for cid, f, i, msg in findings:
        print(f"G4CHECK WARN {cid} {f}:{i}: {msg}")
    print(f"G4CHECK {'OK' if not findings else 'FINDINGS'} {len(findings)}")
    return 1 if findings else 0


# --- self-test: each bad case must raise exactly its own check, each good case nothing
CASES = {
    # RDM_THRESHOLD
    "rdm_bad": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_gps": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gps/particle ion\n/gps/ion 27 60\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_hp_list": ({"main.cc": 'auto pl = factory.GetReferencePhysList("QGSP_BIC_HP");\n',
                         "run.mac": '/gps/particle ion\n/gps/ion 27 60\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_ftfp_hp": ({"main.cc": 'auto pl = new FTFP_BERT_HP;\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_macro_order": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "run.mac": '/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year\n/run/initialize\n/run/beamOn 10\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_small_value": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1*year);\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_block_comment": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": '/* G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1e60*year);\n */\n'}, {"RDM_THRESHOLD"}),
    "rdm_comment_only": ({"Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "Phys.cc": '// G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1e60*year);\n'
                                     'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, {"RDM_THRESHOLD"}),
    "rdm_good": ({"Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "Phys.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1e60*year);\n'
                             'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, set()),
    "rdm_good_macro": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "run.mac": '/run/initialize\n/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year\n/run/beamOn 10\n'}, set()),
    "rdm_good_applycommand": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "main.cc": 'UI->ApplyCommand("/process/had/rdm/thresholdForVeryLongDecayTime 1e9 year");\n'}, set()),
    "rdm_include_only": ({"Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "Phys.cc": '#include "G4RadioactiveDecayPhysics.hh"\n'}, set()),
    "rdm_no_ion": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, set()),
    "rdm_stable_ion": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gps/particle ion\n/gps/ion 2 4\n'}, set()),
    # PROCESS_NAME
    "ncap_bad": ({"Det.cc": 'auto iso = new G4Isotope("He3", 2, 3, 3.016*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_isotope_only": ({"Det.cc": 'auto iso = new G4Isotope("helium", 2, 3, 3.016*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_nist_boron": ({"Det.cc": 'auto b = nist->FindOrBuildMaterial("G4_B");\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_element_li": ({"Det.cc": 'auto li = nist->FindOrBuildElement("Li");\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_element_boron": ({"Det.cc": 'auto b = new G4Element("Boron", "B", 5., 10.81*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_good": ({"Det.cc": 'auto ge = nist->FindOrBuildMaterial("G4_Ge");\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, set()),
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
