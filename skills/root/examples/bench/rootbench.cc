// rootbench: the runtime checks behind the root skill's verify_root.sh.
//
//   rootbench nll SEED N
//     N decay times drawn from exp(-t/tau)/tau, tau = 2. The unbinned negative log-likelihood
//     NLL(tau) = sum_i [ ln tau + t_i/tau ] is minimised with Minuit2 through
//     ROOT::Math::Minimizer, the same route a hand-written fit takes. Analytic answer: the
//     estimate is the sample mean, its 1-sigma error mean/sqrt(N) (d2NLL/dtau2 = N/tau^2 at
//     the minimum). Fitted twice: with SetErrorDef(0.5), the correct level for an NLL, and with
//     the minimizer's default (1, the chi-square level), which gives sqrt(2) times the error.
//
//   rootbench eff SEED N NTOY
//     Weighted selection efficiency eps = sum_pass w / sum_all w for N events with log-normal
//     weights and a pass probability of 0.66. Error three ways for the first sample:
//       formula  [ (1-eps)^2 sum_pass w^2 + eps^2 sum_fail w^2 ] / (sum w)^2  (the right one)
//       trap     sqrt(sum_pass w^2) / sum w  (drops the pass/total correlation)
//       teff     TEfficiency filled with weights, normal approximation
//     and, independent of any formula, the standard deviation of eps over NTOY experiments
//     (toys), each with fresh weights and outcomes. The formula is also averaged over the toys
//     (err_formula_mean): a single sample's sum of w^2 fluctuates, the average does not.
//     Absolute anchor, independent of this program: for weights independent of passing,
//     Var(eps) = p(1-p) E[w^2] / (N E[w]^2) = p(1-p) exp(sigma^2) / N = 0.013533^2 for
//     p = 0.66, sigma = 0.7, N = 2000 (exact finite-N value 0.0135283).
//
// Output: one line beginning "ROOTBENCH", key=value pairs.
#include "Math/Factory.h"
#include "Math/Functor.h"
#include "Math/Minimizer.h"
#include "TEfficiency.h"
#include "TH1D.h"
#include "TRandom3.h"
#include "RVersion.h"
#include "TROOT.h"
#include <cmath>
#include <cstdio>
#include <cerrno>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

static int nll(long seed, long n) {
  TRandom3 rng(seed);
  std::vector<double> t(n);
  double sum = 0;
  for (auto& x : t) { x = rng.Exp(2.0); sum += x; }
  const double mean = sum / n;
  auto f = [&](const double* p) {
    double s = 0;
    for (double x : t) s += std::log(p[0]) + x / p[0];
    return s;
  };
  ROOT::Math::Functor fn(f, 1);
  double err[2], est[2], up[2];
  for (int k = 0; k < 2; ++k) {
    std::unique_ptr<ROOT::Math::Minimizer> m(ROOT::Math::Factory::CreateMinimizer("Minuit2", "Migrad"));
    if (!m) { std::fprintf(stderr, "rootbench: no Minuit2 minimizer\n"); return 3; }
    m->SetFunction(fn);
    m->SetLimitedVariable(0, "tau", 1.0, 0.1, 0.01, 100.);
    m->SetTolerance(1e-6);
    m->SetStrategy(2);
    if (k == 0) m->SetErrorDef(0.5);          // k == 1 keeps the default
    up[k] = m->ErrorDef();
    if (!m->Minimize()) { std::fprintf(stderr, "rootbench: minimisation failed (k=%d)\n", k); return 4; }
    if (!m->Hesse()) { std::fprintf(stderr, "rootbench: Hesse failed (k=%d)\n", k); return 5; }
    est[k] = m->X()[0];
    err[k] = m->Errors()[0];
  }
  std::printf("ROOTBENCH mode=nll root=%d runtime=%d seed=%ld n=%ld mean=%.10g tau_hat=%.10g "
              "tau_hat_default=%.10g err_half=%.10g err_default=%.10g errordef_default=%g errordef_set=%g\n",
              ROOT_VERSION_CODE, gROOT->GetVersionCode(), seed, n, mean, est[0], est[1], err[0], err[1], up[1], up[0]);
  return 0;
}

struct Sample { double eps, formula, trap, teff; };

static Sample sample(TRandom3& rng, long n, bool withTeff) {
  double sw = 0, swp = 0, sw2p = 0, sw2f = 0;
  TEfficiency* te = nullptr;
  if (withTeff) {
    te = new TEfficiency("te", "", 1, 0., 1.);
    te->SetUseWeightedEvents(true);
    te->SetStatisticOption(TEfficiency::kFNormal);
  }
  for (long i = 0; i < n; ++i) {
    const double w = std::exp(rng.Gaus(0., 0.7));
    const bool pass = rng.Uniform() < 0.66;
    sw += w;
    if (pass) { swp += w; sw2p += w * w; } else { sw2f += w * w; }
    if (te) te->FillWeighted(pass, w, 0.5);
  }
  Sample s;
  s.eps = swp / sw;
  s.formula = std::sqrt((1 - s.eps) * (1 - s.eps) * sw2p + s.eps * s.eps * sw2f) / sw;
  s.trap = std::sqrt(sw2p) / sw;
  s.teff = te ? 0.5 * (te->GetEfficiencyErrorLow(1) + te->GetEfficiencyErrorUp(1)) : 0;
  delete te;
  return s;
}

static int eff(long seed, long n, long ntoy) {
  TRandom3 rng(seed);
  const Sample s0 = sample(rng, n, true);
  double m1 = 0, m2 = 0, fm = 0, tm = 0;
  for (long k = 0; k < ntoy; ++k) {
    const Sample s = sample(rng, n, false);
    m1 += s.eps; m2 += s.eps * s.eps; fm += s.formula; tm += s.trap;
  }
  m1 /= ntoy; fm /= ntoy; tm /= ntoy;
  const double spread = std::sqrt((m2 / ntoy - m1 * m1) * ntoy / (ntoy - 1.));
  std::printf("ROOTBENCH mode=eff root=%d runtime=%d seed=%ld n=%ld ntoy=%ld eps=%.10g err_formula=%.10g "
              "err_trap=%.10g err_teff=%.10g err_formula_mean=%.10g err_trap_mean=%.10g toy_mean=%.10g "
              "toy_spread=%.10g\n",
              ROOT_VERSION_CODE, gROOT->GetVersionCode(), seed, n, ntoy, s0.eps, s0.formula, s0.trap, s0.teff,
              fm, tm, m1, spread);
  return 0;
}

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "";
  // every number must parse completely ("1.5" or "1junk" is refused, not truncated); TRandom3
  // takes seed 0 as "random" and wraps values above 2^32-1, so the seed must lie in between
  auto whole = [](const char* s, long lo, long hi, long& v) {
    char* end = nullptr; errno = 0;
    const long long x = std::strtoll(s, &end, 10);
    if (errno || end == s || *end || x < lo || x > hi) return false;
    v = (long)x; return true;
  };
  long sd = 0, n = 0, nt = 0;
  if (argc > 2 && !whole(argv[2], 1, 4294967295L, sd)) { std::fprintf(stderr, "rootbench: SEED must be an integer in [1, 2^32-1]\n"); return 2; }
  if (argc > 3 && !whole(argv[3], 2, 100000000L, n)) { std::fprintf(stderr, "rootbench: N must be an integer >= 2\n"); return 2; }
  if (argc > 4 && !whole(argv[4], 2, 1000000L, nt)) { std::fprintf(stderr, "rootbench: NTOY must be an integer >= 2\n"); return 2; }
  if (mode == "nll" && argc == 4) return nll(sd, n);
  if (mode == "eff" && argc == 5) return eff(sd, n, nt);
  std::fprintf(stderr, "usage: rootbench nll SEED N | rootbench eff SEED N NTOY\n");
  return 2;
}
