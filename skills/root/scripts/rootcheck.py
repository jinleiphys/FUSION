#!/usr/bin/env python3
"""rootcheck: static scan of ROOT analysis code for the two silent traps this skill lists.

    rootcheck.py DIR_OR_FILE [...]    scan, print one line per finding, exit 1 if any
    rootcheck.py --selftest           run the built-in cases (each check must fire on its own
                                      bad case, and only there)

Scans *.C *.cc *.cpp *.cxx *.h *.hh *.hpp *.py. Every check targets an error that compiles,
runs, exits 0 and gives a plausible number; what ROOT or the compiler reports is not checked.
A finding is a prompt to read the line, not a proof.

Checks (per file)
  NLL_ERRORDEF   a file that minimises a function itself (ROOT::Math::Minimizer, Minuit2,
                 TMinuit, TFitter, ROOT::Fit::Fitter with FitFCN/SetFCN, iminuit), builds a
                 log-likelihood (a log call next to a likelihood name, or a negative log), and
                 reads parameter errors back from the minimizer, but never sets the error
                 level to 0.5 in code before the first error is read (SetErrorDef(0.5) or a
                 variable set to 0.5, SetUp(0.5), "SET ERR 0.5" also through ExecuteCommand,
                 errordef = 0.5 or Minuit.LIKELIHOOD, FCNBase::Up() returning 0.5,
                 RooMinimizer::setErrorLevel(0.5)), nor minimises twice the NLL (a function
                 whose own body takes the log and returns 2*..., or 2*nll). Minuit's default level is 1, the
                 chi-square value, so every error of an NLL fit comes out sqrt(2) too large.
                 TH1::Fit with "L"/"WL" and RooFit set the level themselves and are not flagged.
  WEIGHTED_EFF   an efficiency error written as sqrt(<sum of w^2 over passing events>) divided by
                 the weight sum. That is the error of the numerator alone; it drops the
                 pass/total correlation and is about 1.7 times too large at eps = 0.66. The
                 right one: sqrt((1-eps)^2 sum_pass w^2 + eps^2 sum_fail w^2) / sum w, which is
                 what TEfficiency gives with SetUseWeightedEvents and kFNormal.

Limits: names are matched by convention (w2, sumw2, sw2 with pass, p, num, sel, acc), so an
unusually named variable escapes; a file that prints the wrong form next to the right one as a
comparison is flagged, and the line decides.
"""
import os
import re
import sys
import tempfile

EXT = (".C", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".py")
MINIMIZER = re.compile(r"CreateMinimizer|Minuit2Minimizer|\bTMinuit\b|\bTFitter\b|TVirtualFitter|"
                       r"\bFitFCN\s*\(|\bSetFCN\s*\(|\bMinuit\s*\(|\bMinuit2\b|import\s+iminuit|from\s+iminuit|"
                       r"\bRooMinimizer\b")
LOGCALL = re.compile(r"(?:\blog|\bLog|::log|math\.log|np\.log|TMath::Log)\s*\(")
LIKE = re.compile(r"nll|NLL|[Ll]ikelihood|\blnL\b|\blogL\b|\bLogL\b|\bloglik|\bLL\b|-\s*2\s*\*?\s*ln|"
                  r"-\s*(?:std::|TMath::|np\.|math\.)?[Ll]og\s*\(")
# errors read back from the minimizer; a profile scan that only uses the minimum is not affected
READS_ERR = re.compile(r"Errors\s*\(|GetParError|mnerrs|GetMinosError|CovMatrix|GetCovarianceMatrix|"
                       r"GetErrors|GetParameter\s*\(\s*\w+\s*,\s*\w+\s*,\s*\w+|\.errors\b|"
                       r"\.covariance\b|\.minos\s*\(|ParError\s*\(|Error\s*\(\s*\w+\s*\)|getError\s*\(")
HALF = r"0?\.50*\b"
FIX = re.compile(r"(?:SetErrorDef|SetUp|setErrorLevel|SetDefaultErrorDef)\s*\(\s*" + HALF + r"\s*\)|"
                 r"SET\s+ERR\w*\s+" + HALF + r"|errordef\s*=\s*(?:" + HALF + r"|Minuit\.LIKELIHOOD)|"
                 r"\bUp\s*\(\s*\)\s*(?:const)?\s*(?:override)?\s*\{\s*return\s+" + HALF + r"|"
                 r"\b2(?:\.0*)?\s*\*\s*\(?\s*\w*(?:nll|NLL)\b")
# the level passed as a variable that is set to 0.5 in the same file
FIX_VAR = re.compile(r"(?:SetErrorDef|SetUp|setErrorLevel)\s*\(\s*([A-Za-z_]\w*)\s*\)|"
                     r"ExecuteCommand\s*\(\s*\"SET ERR\w*\"\s*,\s*&?\s*([A-Za-z_]\w*)")
NO_NLL_OBJ = re.compile(r"createNLL|fitTo\s*\(")    # RooFit's own NLL carries level 0.5
SQRT_OVER = re.compile(r"[Ss]qrt\s*\(\s*\*?\s*([A-Za-z_]\w*)(?:\s*(?:->|\.)\s*GetValue\s*\(\s*\))?"
                       r"\s*(?:\*\s*1(?:\.0*)?\s*)?\)\s*/\s*\(?\s*\*?\s*([A-Za-z_]\w*)")
W2 = re.compile(r"(?i)w2|ww|wsq|w_sq|sumw2|sw2")
WSUM = re.compile(r"(?i)^(?:sum_?w\w*|s_?w\w*|w|w_?(?:sum|tot|all)\w*|den\w*|tot\w*|all\w*|norm\w*)$")
PASSN = re.compile(r"(?i)pass|num|sel|acc|(?:^|_)p(?:$|_)|w2p$|wwp$|sw2p")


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
            print(f"rootcheck: no such file or directory: {p}", file=sys.stderr)
            sys.exit(2)
    return out


def strip_comments(text, path):
    """Remove comments, keeping line numbers and string literals."""
    if path.endswith(".py"):
        out = []
        for l in text.splitlines():
            q, cut = None, len(l)
            for i, c in enumerate(l):
                if q:
                    if c == q: q = None
                elif c in "\"'": q = c
                elif c == "#": cut = i; break
            out.append(l[:cut])
        return out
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


def code_only(lines, path):
    """The same lines with string-literal contents blanked: a reminder printed in a string is
    not a setting."""
    q = "\"'" if path.endswith(".py") else "\""
    return [re.sub(r'"(?:\\.|[^"\\])*"', '""', re.sub(r"'(?:\\.|[^'\\])*'", "''", l)) if "'" in q
            else re.sub(r'"(?:\\.|[^"\\])*"', '""', l) for l in lines]


def first(rx, lines):
    return next((k for k, l in enumerate(lines, 1) if rx.search(l)), None)


RET2 = re.compile(r"return\s+2(?:\.0*)?\s*\*")
FHEAD = re.compile(r"\)\s*(?:const\s*)?(?:override\s*)?\{")


def returns_twice_nll(code):
    """Line of a 'return 2*...' whose own function body (from its header brace) has a log call."""
    for i, l in enumerate(code, 1):
        m = RET2.search(l)
        if not m:
            continue
        j = i
        while j >= 1 and not FHEAD.search(code[j - 1][: m.start()] if j == i else code[j - 1]):
            j -= 1
        if j < 1:
            continue
        head = code[j - 1]
        start = list(FHEAD.finditer(head[: m.start()] if j == i else head))[-1].end()
        span = "\n".join([head[start:]] + code[j:i - 1] + ([l[: m.start()]] if j != i else []))
        if j == i:
            span = l[start: m.start()]
        if LOGCALL.search(span):
            return i
    return None


def has_fix(code, lines):
    """Line of the first effective error-level setting, or None."""
    k = first(FIX, code)
    r = returns_twice_nll(code)
    if r is not None:
        k = r if k is None else min(k, r)
    body = "\n".join(lines)
    for i, l in enumerate(lines, 1):
        for m in FIX_VAR.finditer(l):
            v = m.group(1) or m.group(2)
            if re.search(r"\b" + re.escape(v) + r"\s*(?:=|\{)\s*" + HALF, body):
                k = i if k is None else min(k, i)
    return k


def scan(paths):
    findings = []
    for f in files_of(paths):
        with open(f, errors="replace") as fh:
            lines = strip_comments(fh.read(), f)
        code = code_only(lines, f)
        body = "\n".join(code)
        # ---- NLL_ERRORDEF: the level must be set (in code, not in a string) before errors are read
        read = first(READS_ERR, code)
        fix = has_fix(code, lines)
        roofit_own = re.search(r"\bRooMinimizer\b", body) and NO_NLL_OBJ.search(body)
        if (MINIMIZER.search(body) and LIKE.search(body) and LOGCALL.search(body) and read
                and not roofit_own and (fix is None or fix > read)):
            i = first(MINIMIZER, code)
            findings.append(("NLL_ERRORDEF", f, i,
                "a log-likelihood is minimised here but the error level is never set to 0.5: Minuit's "
                "default (1, for chi-square) makes every error sqrt(2) too large. Call "
                "SetErrorDef(0.5) (Minuit2/Minimizer), SetErrorDef(0.5) or 'SET ERR 0.5' (TMinuit), "
                "errordef = Minuit.LIKELIHOOD (iminuit), or minimise 2*NLL"))
        # ---- WEIGHTED_EFF
        for i, l in enumerate(lines, 1):
            for m in SQRT_OVER.finditer(l):
                if W2.search(m.group(1)) and PASSN.search(m.group(1)) and WSUM.search(m.group(2)):
                    findings.append(("WEIGHTED_EFF", f, i,
                        f"efficiency error as sqrt({m.group(1)})/{m.group(2)}: numerator only, the "
                        "pass/total correlation is dropped (about 1.7x too large at eps=0.66). Use "
                        "sqrt((1-eps)^2*sum_pass_w2 + eps^2*sum_fail_w2)/sum_w, or TEfficiency with "
                        "SetUseWeightedEvents() and kFNormal"))
    return findings


def report(findings):
    for cid, f, i, msg in findings:
        print(f"ROOTCHECK WARN {cid} {f}:{i}: {msg}")
    print(f"ROOTCHECK {'OK' if not findings else 'FINDINGS'} {len(findings)}")
    return 1 if findings else 0


NLL_FCN = ('double nll(const double* p){ double s=0; for(double t: v) s+= std::log(p[0]) + t/p[0]; return s; }\n'
           'ROOT::Math::Functor f(&nll,1);\n')
MIN = ('auto m = ROOT::Math::Factory::CreateMinimizer("Minuit2","Migrad");\nm->SetFunction(f);\nm->Minimize();\n'
       'printf("%g +- %g\\n", m->X()[0], m->Errors()[0]);\n')
CASES = {
    "nll_bad_minimizer": ({"fit.C": NLL_FCN + MIN}, {"NLL_ERRORDEF"}),
    "nll_bad_tminuit": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); } // nll\n'
                                  'TMinuit *gm = new TMinuit(1); gm->SetFCN(fcn); gm->Migrad(); gm->GetParameter(0, v, e);\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_iminuit": ({"fit.py": 'from iminuit import Minuit\nimport numpy as np\ndef nll(tau): return np.sum(np.log(tau) + t/tau)\nm = Minuit(nll, tau=1.0)\nm.migrad()\nprint(m.errors["tau"])\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_fix_in_comment": ({"fit.C": NLL_FCN + MIN + '// m->SetErrorDef(0.5);\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_fix_in_string": ({"fit.C": NLL_FCN + MIN + 'printf("remember m->SetErrorDef(0.5);\\n");\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_unrelated_twice": ({"fit.C": NLL_FCN + MIN + 'double other(double s){ return 2*s; }\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_iminuit_late": ({"fit.py": 'from iminuit import Minuit\nimport numpy as np\ndef nll(tau): return np.sum(np.log(tau) + t/tau)\nm = Minuit(nll, tau=1.0)\nm.migrad()\nprint(m.errors["tau"])\nm.errordef = Minuit.LIKELIHOOD\n'}, {"NLL_ERRORDEF"}),
    "nll_bad_fitfcn": ({"fit.C": NLL_FCN + 'ROOT::Fit::Fitter fitter; fitter.FitFCN(f, p0);\nauto e = fitter.Result().Error(0);\n'}, {"NLL_ERRORDEF"}),
    "nll_good_fcnbase_up": ({"fit.C": 'struct F : ROOT::Minuit2::FCNBase { double operator()(const std::vector<double>& p) const { double s=0; for(auto t:v) s+=std::log(p[0])+t/p[0]; return s; } // nll\n double Up() const override { return .5; } };\nROOT::Minuit2::MnMigrad mig(F(), p0); auto mn = mig(); auto e = mn.UserState().Error(0);\n'}, set()),
    "nll_good_return_twice": ({"fit.C": NLL_FCN.replace('return s;', 'return 2*s;') + MIN}, set()),
    "nll_good_return_twice_multiline": ({"fit.C": 'double nllM(const double* p){\n  double s = 0;\n  for (int i = 0; i < n; ++i) { double m = p[0]; s += m - y[i]*log(m); }\n  return 2*s;\n}\n' + MIN.replace('SetFunction(f)', 'SetFunction(fn)')}, set()),
    "nll_good_errordef_var": ({"fit.C": NLL_FCN + 'constexpr double level = .5;\n' + MIN.replace('m->Minimize', 'm->SetErrorDef(level);\nm->Minimize')}, set()),
    "nll_good_execute_set_err": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); }\n'
                                          'TVirtualFitter* vf = TVirtualFitter::Fitter(0,1); vf->SetFCN(fcn); double level=0.5; vf->ExecuteCommand("SET ERR",&level,1); vf->ExecuteCommand("MIGRAD",0,0); double e = vf->GetParError(0);\n'}, set()),
    "nll_good_errordef": ({"fit.C": NLL_FCN + MIN.replace('m->Minimize', 'm->SetErrorDef(0.5);\nm->Minimize')}, set()),
    "nll_good_twice": ({"fit.C": NLL_FCN.replace('double s=0;', 'double nll=0;').replace('s+=', 'nll+=').replace('return s;', 'return 2.0*nll;') + MIN}, set()),
    "nll_good_tminuit_up": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); } // nll\n'
                                     'TMinuit *gm = new TMinuit(1); gm->SetFCN(fcn); gm->SetErrorDef(0.5); gm->Migrad();\n'}, set()),
    "nll_good_iminuit": ({"fit.py": 'from iminuit import Minuit\nimport numpy as np\ndef nll(tau): return np.sum(np.log(tau) + t/tau)\nm = Minuit(nll, tau=1.0)\nm.errordef = Minuit.LIKELIHOOD\nm.migrad()\n'}, set()),
    "nll_good_th1_L": ({"fit.C": 'h->Fit("f1","L"); // Poisson likelihood, ROOT sets the level\ndouble nll = std::log(2.);\n'}, set()),
    "nll_good_profile_only": ({"scan.C": NLL_FCN + MIN.replace('m->Errors()[0]', 'm->MinValue()')}, set()),
    "nll_good_chi2": ({"fit.C": 'double chi2(const double* p){ double s=0; for(int i=0;i<n;++i) s+= pow((y[i]-p[0]*x[i])/e[i],2); return s; }\n' + MIN}, set()),
    "eff_bad_c": ({"ana.C": 'double eff = sw_pass/sw;\ndouble err = TMath::Sqrt(sw2p)/sw;\n'}, {"WEIGHTED_EFF"}),
    "eff_bad_py": ({"ana.py": 'eff = w[sel].sum()/w.sum()\nerr = np.sqrt(sumw2_pass) / sumw\n'}, {"WEIGHTED_EFF"}),
    "eff_bad_W2pass": ({"ana.C": 'double err_p = sqrt(W2pass)/W;\n'}, {"WEIGHTED_EFF"}),
    "eff_good_formula": ({"ana.C": 'double err = std::sqrt(sw2p*(1-eff)*(1-eff) + sw2f*eff*eff)/sw;\n'}, set()),
    "eff_good_unweighted": ({"ana.C": 'double err = sqrt(eff*(1-eff)/n);\n'}, set()),
    "eff_bad_rdf": ({"ana2.C": 'auto numw2 = df.Filter("pass").Sum("w2");\nauto denw = df.Sum("w");\ndouble err = TMath::Sqrt(*numw2)/(*denw);\n'}, {"WEIGHTED_EFF"}),
    "eff_good_yield_over_lumi": ({"ana.C": 'double xs_err = sqrt(sumw2_sel)/lumi;\n'}, set()),
    "eff_good_in_comment": ({"ana.C": '// wrong: sqrt(sw2p)/sw\ndouble err = std::sqrt(sw2p*(1-eff)*(1-eff) + sw2f*eff*eff)/sw;\n'}, set()),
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
