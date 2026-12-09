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
                 r"errordef\s*=\s*(?:" + HALF + r"|Minuit\.LIKELIHOOD)")
# a definition that fixes the level wherever it stands: native Minuit2 FCNBase::Up()
UP_DEF = re.compile(r"\bUp\s*\(\s*\)\s*(?:const)?\s*(?:override)?\s*\{\s*return\s+" + HALF)
# the level passed as a variable that is set to 0.5 in the same file
FIX_VAR = re.compile(r"(?:SetErrorDef|SetUp|setErrorLevel)\s*\(\s*([A-Za-z_]\w*)\s*\)|"
                     r"ExecuteCommand\s*\(\s*\"SET ERR\w*\"\s*,\s*&?\s*([A-Za-z_]\w*)")
SQRT_OVER = re.compile(r"[Ss]qrt\s*\(\s*\(?\s*\*?\s*([A-Za-z_]\w*)(?:\s*(?:->|\.)\s*GetValue\s*\(\s*\))?"
                       r"\s*\)?\s*(?:\*\s*1(?:\.0*)?\s*)?\)\s*/\s*\(?\s*\*?\s*([A-Za-z_]\w*)")
W2 = re.compile(r"(?i)w2|ww|wsq|w_sq|sumw2|sw2")
WSUM = re.compile(r"(?i)^(?!.*lumi)(?:sum_?w\w*|s_?w\w*|w|w_?(?:sum|tot|all)\w*|den\w*|tot\w*|all\w*|norm\w*)$")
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
    """The same lines with string-literal contents replaced by spaces (same length, so offsets
    agree with the raw text): a reminder printed in a string is not a setting."""
    blank = lambda m: m.group(0)[0] + " " * (len(m.group(0)) - 2) + m.group(0)[-1]
    out = []
    for l in lines:
        l = re.sub(r'"(?:\\.|[^"\\])*"', blank, l)
        if path.endswith(".py"):
            l = re.sub(r"'(?:\\.|[^'\\])*'", blank, l)
        out.append(l)
    return out


def first(rx, lines):
    return next((k for k, l in enumerate(lines, 1) if rx.search(l)), None)


RET2 = re.compile(r"return\s+2(?:\.0*)?\s*\*")
CONTROL = {"if", "for", "while", "switch", "catch", "else", "do", "return", "sizeof"}
FUNC_HEAD = re.compile(r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:override\s*)?(?:noexcept\s*)?\{")
LAMBDA_HEAD = re.compile(r"\b(?:auto|std::function<[^>]*>)\s+([A-Za-z_]\w*)\s*=\s*\[[^\]]*\]\s*\([^)]*\)\s*(?:->\s*\w+\s*)?\{")
PYDEF = re.compile(r"^\s*def\s+([A-Za-z_]\w*)\s*\(", re.M)
HANDED = (r"(?:Functor|SetFCN|Minuit|FitFCN|SetFunction|GradFunctor|Functor1D)\s*(?:<[^>;]*>)?\s*"
          r"(?:[A-Za-z_]\w*\s*)?[({{][^;]*?\b{}\b")
# a minimisation that freezes the errors: the level must be set before the first of these
RUN = re.compile(r"(?:->|\.)\s*(?:Minimize|Migrad|migrad|Hesse|hesse|minos|Minos|Simplex|simplex)\s*\(|"
                 r"\bmnexcm\s*\(\s*\"(?:MIG|MINI|HES|SIMP)|\bExecuteCommand\s*\(\s*\"(?:MIG|MINI|HES|SIMP)|"
                 r"\bCommand\s*\(\s*\"(?:MIG|MINI|HES|SIMP)|\bFitFCN\s*\(|\bMnMigrad\b|\bMnMinimize\b")
# a command string that sets the level: TMinuit::Command / mnexcm / TVirtualFitter::ExecuteCommand
CMD_FIX = re.compile(r"(?:Command|mnexcm|ExecuteCommand)\s*\(\s*\"SET\s+ERR\w*\s+0?\.50*\b")
VALUE_HALF = re.compile(r"^\s*" + HALF + r"\s*(?:[;,)\n]|$)")
ASSIGN = r"\b{}\s*(?:=|\{{)(?!=)"
FIXES_ON = True          # the self-test switches every fix recogniser off to prove each fixture needs one


def function_bodies(body):
    """(name, start, end) of named functions, lambdas bound to a name, and Python defs."""
    out = []
    for rx in (FUNC_HEAD, LAMBDA_HEAD):
        for m in rx.finditer(body):
            if m.group(1) in CONTROL:
                continue
            depth, i = 1, m.end()
            while i < len(body) and depth:
                depth += {"{": 1, "}": -1}.get(body[i], 0); i += 1
            out.append((m.group(1), m.end(), i))
    defs = list(PYDEF.finditer(body))
    for k, m in enumerate(defs):
        out.append((m.group(1), m.end(), defs[k + 1].start() if k + 1 < len(defs) else len(body)))
    return out


def fix_offset(body, raw):
    """Character offset of the first effective error-level setting, or None. A definition that
    fixes the level wherever it is (FCNBase::Up() returning 0.5, the minimised function
    returning twice its NLL) counts as offset 0."""
    if not FIXES_ON:
        return None
    cands = [m.start() for m in FIX.finditer(body)] + [m.start() for m in CMD_FIX.finditer(raw)]
    if UP_DEF.search(body):
        cands.append(0)
    for name, s, e in function_bodies(body):            # the FCN itself returns 2*(...log...)
        seg = body[s:e]
        r = RET2.search(seg)
        nm = re.escape(name)
        handed = re.search(HANDED.format(nm), body) or \
            re.search(r"[(,=]\s*&?\s*" + nm + r"\s*[,)]", body)   # passed as a value, not called
        if r and LOGCALL.search(seg[: r.start()]) and handed:
            cands.append(0)
    for m in FIX_VAR.finditer(raw):                      # SetErrorDef(level): last value of level
        v = m.group(1) or m.group(2)
        last = None
        for a in re.finditer(ASSIGN.format(re.escape(v)), body[: m.start()]):
            last = a
        if last and VALUE_HALF.match(body[last.end():]):
            cands.append(m.start())
    return min(cands) if cands else None


def roofit_own_nll(body):
    """True when what RooMinimizer minimises is RooFit's own NLL object (it carries 0.5)."""
    for m in re.finditer(r"\bRooMinimizer\s+\w+\s*\(\s*\*?\s*([A-Za-z_]\w*)", body):
        v = m.group(1)
        if re.search(r"\b" + re.escape(v) + r"\s*(?:=|\()\s*[^;]*\bcreateNLL\s*\(", body) or \
           re.search(r"\b" + re.escape(v) + r"\s*\{\s*[^;]*\bcreateNLL\s*\(", body):
            return True
    return bool(re.search(r"\bRooMinimizer\s+\w+\s*\(\s*\*?\s*[^;)]*createNLL\s*\(", body))


def line_of(body, off):
    return body.count("\n", 0, off) + 1


def scan(paths):
    findings = []
    for f in files_of(paths):
        with open(f, errors="replace") as fh:
            lines = strip_comments(fh.read(), f)
        raw = "\n".join(lines)                 # comments removed, strings kept (command strings)
        body = "\n".join(code_only(lines, f))  # strings blanked too: text in a string is not a setting
        # ---- NLL_ERRORDEF: the level must be set in code before the first minimisation
        fix = fix_offset(body, raw)
        run = RUN.search(body)
        read = READS_ERR.search(body)
        if (MINIMIZER.search(body) and LIKE.search(body) and LOGCALL.search(body) and read
                and not (FIXES_ON and roofit_own_nll(body))
                and (fix is None or (run is not None and fix > run.start()))):
            findings.append(("NLL_ERRORDEF", f, line_of(body, MINIMIZER.search(body).start()),
                "a log-likelihood is minimised here and its errors read, but the error level is not "
                "set to 0.5 before the minimisation: Minuit's default (1, for chi-square) makes the "
                "parabolic errors sqrt(2) too large, and a level set after the fit does not rescale "
                "them. Call SetErrorDef(0.5) (Minimizer, TMinuit), Config().MinimizerOptions()."
                "SetErrorDef(0.5) (FitFCN), setErrorLevel(0.5) (RooMinimizer), errordef = "
                "Minuit.LIKELIHOOD (iminuit) before minimising, or minimise 2*NLL"))
        # ---- WEIGHTED_EFF (over the whole file, so a line break before '/' does not hide it)
        for m in SQRT_OVER.finditer(body):
            if W2.search(m.group(1)) and PASSN.search(m.group(1)) and WSUM.search(m.group(2)):
                findings.append(("WEIGHTED_EFF", f, line_of(body, m.start()),
                    f"efficiency error as sqrt({m.group(1)})/{m.group(2)}: numerator only, the "
                    "pass/total correlation is dropped (1.7x too large at eps=0.66 when weights do "
                    "not depend on passing). Use sqrt((1-eps)^2*sum_pass_w2 + eps^2*sum_fail_w2)/"
                    "sum_w, or TEfficiency with SetUseWeightedEvents() and kFNormal away from 0 and 1"))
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
    "nll_good_fcnbase_up": ({"fit.C": 'struct NLL : ROOT::Minuit2::FCNBase { double operator()(const std::vector<double>& p) const { double s=0; for(auto t:v) s+=std::log(p[0])+t/p[0]; return s; } // nll\n double Up() const override { return .5; } };\nROOT::Minuit2::MnMigrad mig(NLL(), p0); auto mn = mig(); auto e = mn.UserState().Error(0);\n'}, set()),
    "nll_good_return_twice": ({"fit.C": NLL_FCN.replace('return s;', 'return 2*s;') + MIN}, set()),
    "nll_good_return_twice_multiline": ({"fit.C": 'double nllM(const double* p){\n  double s = 0;\n  for (int i = 0; i < n; ++i) { double m = p[0]; s += m - y[i]*log(m); }\n  if (s > 1e30) return 1e30;\n  return 2*s;\n}\nROOT::Math::Functor f(&nllM, 1);\n' + MIN}, set()),
    "nll_good_errordef_var": ({"fit.C": NLL_FCN + 'constexpr double level = .5;\n' + MIN.replace('m->Minimize', 'm->SetErrorDef(level);\nm->Minimize')}, set()),
    "nll_good_execute_set_err": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); }\n'
                                          'TVirtualFitter* vf = TVirtualFitter::Fitter(0,1); vf->SetFCN(fcn); double level=0.5; vf->ExecuteCommand("SET ERR",&level,1); vf->ExecuteCommand("MIGRAD",0,0); double e = vf->GetParError(0);\n'}, set()),
    "nll_good_errordef": ({"fit.C": NLL_FCN + MIN.replace('m->Minimize', 'm->SetErrorDef(0.5);\nm->Minimize')}, set()),
    "nll_good_twice": ({"fit.C": NLL_FCN.replace('double s=0;', 'double nll=0;').replace('s+=', 'nll+=').replace('return s;', 'return 2.0*nll;') + MIN}, set()),
    "nll_good_tminuit_up": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); } // nll\n'
                                     'TMinuit *gm = new TMinuit(1); gm->SetFCN(fcn); gm->SetErrorDef(0.5); gm->Migrad(); gm->GetParameter(0, v, e);\n'}, set()),
    "nll_good_iminuit": ({"fit.py": 'from iminuit import Minuit\nimport numpy as np\ndef nll(tau): return np.sum(np.log(tau) + t/tau)\nm = Minuit(nll, tau=1.0)\nm.errordef = Minuit.LIKELIHOOD\nm.migrad()\nprint(m.errors["tau"])\n'}, set()),
    "nll_good_th1_L": ({"fit.C": 'h->Fit("f1","L"); // Poisson likelihood, ROOT sets the level\ndouble nll = std::log(2.);\n'}, set()),
    "nll_good_profile_only": ({"scan.C": NLL_FCN + MIN.replace('m->Errors()[0]', 'm->MinValue()')}, set()),
    "nll_good_chi2": ({"fit.C": 'double chi2(const double* p){ double s=0; for(int i=0;i<n;++i) s+= pow((y[i]-p[0]*x[i])/e[i],2); return s; }\n' + MIN}, set()),
    # second Codex pass
    "nll_bad_late_setter": ({"fit.C": NLL_FCN + MIN.replace('printf(', 'm->SetErrorDef(0.5);\nprintf(')}, {"NLL_ERRORDEF"}),
    "nll_bad_quoted_value": ({"fit.C": NLL_FCN + 'double level = 1;\nprintf("level = 0.5\\n");\n' + MIN.replace('m->Minimize', 'm->SetErrorDef(level);\nm->Minimize')}, {"NLL_ERRORDEF"}),
    "nll_bad_var_reset": ({"fit.C": NLL_FCN + 'double level = 0.5;\nlevel = 1;\n' + MIN.replace('m->Minimize', 'm->SetErrorDef(level);\nm->Minimize')}, {"NLL_ERRORDEF"}),
    "nll_bad_var_expr": ({"fit.C": NLL_FCN + 'double level = .5+0.5;\n' + MIN.replace('m->Minimize', 'm->SetErrorDef(level);\nm->Minimize')}, {"NLL_ERRORDEF"}),
    "nll_good_return_twice_passed": ({"fit.C": 'double nllM(const double* p){ double s=0; for(auto t:v) s+=std::log(p[0])+t/p[0]; return 2*s; }\n'
                                              'void run(double (*fcn)(const double*)){ ROOT::Math::Functor f(fcn,1); auto m = ROOT::Math::Factory::CreateMinimizer("Minuit2","Migrad"); m->SetFunction(f); m->Minimize(); printf("%g\\n", m->Errors()[0]); }\n'
                                              'int main(){ run(nllM); }\n'}, set()),
    "nll_bad_unrelated_helper": ({"fit.C": NLL_FCN + 'double helper(double x){ double l = std::log(x); return 2*l; }\n' + MIN}, {"NLL_ERRORDEF"}),
    "nll_bad_unrelated_createnll": ({"fit.C": 'auto nll = pdf.createNLL(data);\nRooFormulaVar myNLL("myNLL", "f", args);\ndouble l = -std::log(p);\nRooMinimizer rm(myNLL);\nrm.migrad();\nrm.hesse();\ndouble e = x.getError();\n'}, {"NLL_ERRORDEF"}),
    "nll_good_command_set_err": ({"fit.C": 'void fcn(int&,double*,double&f,double*p,int){ f=0; for(auto t:v) f += -TMath::Log(pdf(t,p)); }\n'
                                          'TMinuit *gm = new TMinuit(1); gm->SetFCN(fcn); gm->Command("SET ERR 0.5"); gm->Migrad(); gm->GetParameter(0, v, e);\n'}, set()),
    "nll_good_roofit_createnll": ({"fit.C": 'auto nll = pdf.createNLL(data);\ndouble l = -std::log(p);\nRooMinimizer rm(*nll);\nrm.migrad();\nrm.hesse();\ndouble e = x.getError();\n'}, set()),
    "eff_bad_double_paren": ({"ana.C": 'double err = sqrt((sw2p))/sw;\n'}, {"WEIGHTED_EFF"}),
    "eff_bad_line_break": ({"ana.C": 'double err = std::sqrt(sw2p)\n             / sw;\n'}, {"WEIGHTED_EFF"}),
    "eff_good_quoted": ({"ana.C": 'printf("sqrt(sw2p)/sw is the wrong form\\n");\n'}, set()),
    "eff_good_total_lumi": ({"ana.C": 'double e = sqrt(sumw2_sel)/total_luminosity;\n'}, set()),
    "eff_bad_c": ({"ana.C": 'double eff = sw_pass/sw;\ndouble err = TMath::Sqrt(sw2p)/sw;\n'}, {"WEIGHTED_EFF"}),
    "eff_bad_py": ({"ana.py": 'eff = w[sel].sum()/w.sum()\nerr = np.sqrt(sumw2_pass) / sumw\n'}, {"WEIGHTED_EFF"}),
    "eff_bad_W2pass": ({"ana.C": 'double err_p = sqrt(W2pass)/W;\n'}, {"WEIGHTED_EFF"}),
    "eff_good_formula": ({"ana.C": 'double err = std::sqrt(sw2p*(1-eff)*(1-eff) + sw2f*eff*eff)/sw;\n'}, set()),
    "eff_good_unweighted": ({"ana.C": 'double err = sqrt(eff*(1-eff)/n);\n'}, set()),
    "eff_bad_rdf": ({"ana2.C": 'auto numw2 = df.Filter("pass").Sum("w2");\nauto denw = df.Sum("w");\ndouble err = TMath::Sqrt(*numw2)/(*denw);\n'}, {"WEIGHTED_EFF"}),
    "eff_good_yield_over_lumi": ({"ana.C": 'double xs_err = sqrt(sumw2_sel)/lumi;\n'}, set()),
    "eff_good_in_comment": ({"ana.C": '// wrong: sqrt(sw2p)/sw\ndouble err = std::sqrt(sw2p*(1-eff)*(1-eff) + sw2f*eff*eff)/sw;\n'}, set()),
}


# good fixtures that are good only because of a fix: with every fix recogniser off, each must
# become a finding, which proves the fixture exercises a recogniser and nothing else clears it
FIX_FIXTURES = {"nll_good_errordef", "nll_good_twice", "nll_good_tminuit_up", "nll_good_iminuit",
                "nll_good_fcnbase_up", "nll_good_errordef_var", "nll_good_execute_set_err",
                "nll_good_return_twice", "nll_good_return_twice_multiline", "nll_good_command_set_err",
                "nll_good_roofit_createnll", "nll_good_return_twice_passed"}


def selftest():
    global FIXES_ON
    bad, n = 0, 0
    for name, (tree, want) in CASES.items():
        with tempfile.TemporaryDirectory() as d:
            for fn, body in tree.items():
                with open(os.path.join(d, fn), "w") as fh:
                    fh.write(body)
            got = {c for c, *_ in scan([d])}
            ok = got == want
            n += 1; bad += not ok
            print(f"{'PASS' if ok else 'FAIL'} {name}: want {sorted(want)} got {sorted(got)}")
            if name in FIX_FIXTURES:
                FIXES_ON = False
                try:
                    off = {c for c, *_ in scan([d])}
                finally:
                    FIXES_ON = True
                ok = off == {"NLL_ERRORDEF"}
                n += 1; bad += not ok
                print(f"{'PASS' if ok else 'FAIL'} {name} with fixes off: want ['NLL_ERRORDEF'] got {sorted(off)}")
    missing = FIX_FIXTURES - set(CASES)
    if missing:
        print(f"FAIL fixtures named in FIX_FIXTURES but absent: {sorted(missing)}"); bad += 1
    print(f"SELFTEST {'OK' if not bad else 'FAILED'} {n - bad}/{n}")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(report(scan(sys.argv[1:])))
