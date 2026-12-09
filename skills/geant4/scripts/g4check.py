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
  RDM_THRESHOLD   an ion that is not a known stable light nucleus is the source (GetIon,
                  /gun/ion, /gps/ion; tritium counts) and radioactive decay is in the physics
                  (G4RadioactiveDecayPhysics, G4Radioactivation, or a reference list that
                  registers it: *_HP*, *_AllHP*, *_HPT*, Shielding*, LBE, *_RDM), but the
                  threshold for very long decay times is not raised effectively. Since Geant4
                  11.2 a nuclide whose MEAN LIFE exceeds the threshold (1 year by default) is not
                  decayed, and a decay whose sampled global time exceeds it is dropped, without
                  a warning (3H, 60Co, 137Cs, 22Na, 241Am, 226Ra, ...).
                  A setting counts only if it is at least 1e6 years, or 1e12 years when a
                  primordial nuclide (238U, 235U, 232Th, 40K, 87Rb) is a source. A nuclide with mean
                  life tau loses exp(-T/tau) of its decays at threshold T, so T >= 20 tau loses
                  nothing visible; 1e6 y covers every laboratory source (239Pu, tau = 3.5e4 y, is
                  the longest), while 1000 y loses 226Ra completely and a quarter of 241Am. It
                  must also carry a unit (a bare C++ number is in ns,
                  Geant4's time unit; a UI command without a valid unit is rejected), and sits
                  where it acts: C++ before the run manager is initialised, a macro command
                  after /run/initialize and before a /run/beamOn. Any ineffective setting is
                  reported even if another one looks right, since the last one executed wins.
  PROCESS_NAME    the code tests for the process name "nCapture" while the geometry holds
                  3He, boron or lithium (isotopes, NIST materials, elements). Under the HP
                  models 3He(n,p), 10B(n,alpha) and 6Li(n,t) are filed as "neutronInelastic";
                  "nCapture" is radiative capture only, so a counter keyed on it reads ~0.
                  Identify the reaction by its products.

Limits: the scan cannot tell whether a macro is actually executed, nor the run-time order of
C++ calls spread over several files; an effective-looking fix anywhere in the tree clears
the "never raised" finding.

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
                     r"/process/had/rdm/|\bShielding\w*|\bLBE\b|"
                     r"\b[A-Z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*_(?:All)?HPT?(?:_\w+)?\b|_RDM\b")
ION_SOURCE = re.compile(r"GetIon\s*\(\s*(\d+)?\s*,?\s*(\d+)?|/(?:gun|gps)/ion\s*(\d+)?\s*(\d+)?")
STABLE_LIGHT = {(1, 1), (1, 2), (2, 3), (2, 4), (3, 6), (3, 7), (4, 9), (5, 10), (5, 11), (6, 12),
                (6, 13), (7, 14), (7, 15), (8, 16), (8, 17), (8, 18)}
NUM = r"((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
CPP_FIX = re.compile(r"SetTimeThresholdForRadioactiveDecay\s*\(\s*" + NUM + r"?\s*(?:\*\s*(?:CLHEP::)?(\w+))?")
UI_FIX = re.compile(r"thresholdForVeryLongDecayTime\s+" + NUM + r"\s*(\w+)?")
RUN_INIT = re.compile(r"^\s*/run/initialize\b")
BEAMON = re.compile(r"^\s*/run/beamOn\b")
CPP_BUILT = re.compile(r"(?:->|\.)\s*(?:Initialize|BeamOn)\s*\(")
YR = 365.0 * 86400.0                                  # CLHEP: year = 365 days
UNIT_S = {"year": YR, "years": YR, "y": YR, "d": 86400.0, "day": 86400.0, "h": 3600.0, "hour": 3600.0,
          "min": 60.0, "minute": 60.0, "s": 1.0, "second": 1.0, "ms": 1e-3, "millisecond": 1e-3,
          "us": 1e-6, "microsecond": 1e-6, "ns": 1e-9, "nanosecond": 1e-9, "ps": 1e-12,
          "picosecond": 1e-12}
MIN_YEARS = 1e6
PRIMORDIAL = {(92, 238), (92, 235), (90, 232), (19, 40), (37, 87)}
MIN_YEARS_PRIMORDIAL = 1e12
NCAP = re.compile(r"\"nCapture\"")
LIGHT_ABSORBER = re.compile(r"\bHe3\b|\b3He\b|\bhe3\b|\bB10\b|\b10B\b|\bLi6\b|\b6Li\b|"
                            r"G4Isotope\s*\(\s*\"[^\"]*\"\s*,\s*(2\s*,\s*3|5\s*,\s*10|3\s*,\s*6)\b|"
                            r"\"G4_(?:B|Li)\"|\"G4_(?:BORON|LITHIUM)_\w*\"|"
                            r"FindOrBuildElement\s*\(\s*(?:\"(?:B|Li|Boron|Lithium)\"|[35]\s*[,)])|"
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
    """Remove comments, keeping line numbers and string literals ("/*" inside a string is text)."""
    if path.endswith(".mac") or path.endswith(".in"):
        return [l.split("#", 1)[0] for l in text.splitlines()]
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1]); i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i); i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2); j = n if j < 0 else j + 2
            out.append("\n" * text.count("\n", i, j)); i = j
        else:
            out.append(c); i += 1
    return "".join(out).splitlines()


def to_years(num, unit, cpp):
    """Value in years, or None if the unit is missing or unknown (C++: bare number = ns)."""
    try:
        v = float(num)
    except (TypeError, ValueError):
        return None
    if unit is None:
        return v * 1e-9 / YR if cpp else None
    u = UNIT_S.get(unit) or UNIT_S.get(unit.lower())
    return None if u is None else v * u / YR


def scan(paths):
    text = {}
    for f in files_of(paths):
        with open(f, errors="replace") as fh:
            text[f] = strip_comments(fh.read(), f)
    findings = []
    every = "\n".join("\n".join(v) for v in text.values())

    # ---- RDM_THRESHOLD
    radioactive_source = False
    need = MIN_YEARS
    for m in ION_SOURCE.finditer(every):
        z, a = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        if z is None or a is None or (int(z), int(a)) not in STABLE_LIGHT:
            radioactive_source = True
        if z and a and (int(z), int(a)) in PRIMORDIAL:
            need = MIN_YEARS_PRIMORDIAL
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
                    cpp = rx is CPP_FIX
                    y = to_years(m.group(1), m.group(2), cpp)
                    shown = f"{m.group(1)} {m.group(2) or '(no unit)'}"
                    if y is None:
                        bad.append((f, i, f"threshold {shown}: missing or unknown unit, the setting is rejected "
                                          "or not what it seems; write 1.0e+60 year"))
                    elif y < need:
                        bad.append((f, i, f"threshold {shown} = {y:.3g} y (< {need:g} y for these sources): "
                                          "nuclides with a mean life above it, and decays sampled beyond it, "
                                          "are still dropped; use 1.e+60*year"))
                    elif is_mac and not any(RUN_INIT.search(x) for x in lines[:i - 1]):
                        bad.append((f, i, "UI threshold command before /run/initialize in this macro: the "
                                          "command does not exist yet and is rejected; move it after /run/initialize"))
                    elif is_mac and not any(BEAMON.search(x) for x in lines[i:]):
                        bad.append((f, i, "UI threshold command after the last /run/beamOn of this macro: it "
                                          "acts on no run; move it before /run/beamOn"))
                    elif cpp and any(CPP_BUILT.search(x) for x in lines[:i - 1]):
                        bad.append((f, i, "C++ threshold set after Initialize()/BeamOn() in this file: the "
                                          "physics is already built; set it before the run manager is initialised"))
                    else:
                        good.append((f, i))
        for f, i, msg in bad:
            findings.append(("RDM_THRESHOLD", f, i, msg))
        if not good and not bad:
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
    "rdm_good_applycommand": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "main.cc": 'UI->ApplyCommand("/process/had/rdm/thresholdForVeryLongDecayTime 1e60 year");\n'}, set()),
    "rdm_include_only": ({"Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "Phys.cc": '#include "G4RadioactiveDecayPhysics.hh"\n'}, set()),
    "rdm_no_ion": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n'}, set()),
    "rdm_stable_ion": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gps/particle ion\n/gps/ion 2 4\n'}, set()),
    "rdm_bad_tritium": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gun/particle ion\n/gun/ion 1 3\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_1000y": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1000*year);\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_bare_number": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1000);\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_overwritten": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year);\n', "P3.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1*year);\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_after_beamon": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "main.cc": 'runManager->BeamOn(100);\nG4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*year);\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_ui_unit": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "run.mac": '/run/initialize\n/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 eons\n/run/beamOn 10\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_ui_after_beamon": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "run.mac": '/run/initialize\n/run/beamOn 10\n/process/had/rdm/thresholdForVeryLongDecayTime 1.0e+60 year\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_hp_emz": ({"main.cc": 'auto pl = factory.GetReferencePhysList("FTFP_BERT_HP_EMZ");\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_allhpt": ({"main.cc": 'auto pl = factory.GetReferencePhysList("QGSP_BIC_AllHPT");\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_string_comment": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'const char* a = "/*"; SetTimeThresholdForRadioactiveDecay(1*year); const char* b = "*/";\n'}, {"RDM_THRESHOLD"}),
    "rdm_bad_u238_1e9": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gps/particle ion\n/gps/ion 92 238\n/run/initialize\n/process/had/rdm/thresholdForVeryLongDecayTime 1e9 year\n/run/beamOn 10\n'}, {"RDM_THRESHOLD"}),
    "rdm_good_co60_1e9": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gps/particle ion\n/gps/ion 27 60\n/run/initialize\n/process/had/rdm/thresholdForVeryLongDecayTime 1e9 year\n/run/beamOn 10\n'}, set()),
    "rdm_good_cpp_dot": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "Gen.cc": 'gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));\n', "P2.cc": 'G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(1.e+60*CLHEP::year);\nrunManager->Initialize();\n'}, set()),
    "rdm_stable_beam": ({"Phys.cc": 'RegisterPhysics(new G4RadioactiveDecayPhysics);\n', "run.mac": '/gun/particle ion\n/gun/ion 6 12\n'}, set()),
    # PROCESS_NAME
    "ncap_bad": ({"Det.cc": 'auto iso = new G4Isotope("He3", 2, 3, 3.016*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_isotope_only": ({"Det.cc": 'auto iso = new G4Isotope("helium", 2, 3, 3.016*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_nist_boron": ({"Det.cc": 'auto b = nist->FindOrBuildMaterial("G4_B");\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_element_li": ({"Det.cc": 'auto li = nist->FindOrBuildElement("Li");\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_element_boron": ({"Det.cc": 'auto b = new G4Element("Boron", "B", 5., 10.81*g/mole);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
    "ncap_bad_numeric_z": ({"Det.cc": 'auto b = nist->FindOrBuildElement(5);\n', "Step.cc": 'if (p->GetProcessName() == "nCapture") n++;\n'}, {"PROCESS_NAME"}),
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
