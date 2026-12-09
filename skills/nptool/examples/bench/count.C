// count.C: events with an SSSD signal in an npsimulation output file, and the entries and
// energy behind them. At the pinned commit an SSSD writes every hit twice (same strip, the
// energy smeared twice): count events with GetEnergyMult() > 0, never entries.
//   root -l -b -q 'count.C("out/alpha.root", "alpha")'
// Needs ROOT_INCLUDE_PATH to contain $NPTOOL/NPLib/include (env.sh sets it) for TSSSDData.
R__LOAD_LIBRARY(libNPSSSD)
#include "TSSSDData.h"
void count(const char* file, const char* label) {
  TFile f(file);
  auto t = (TTree*)f.Get("SimulatedTree");
  if (!t) { printf("NPBENCH_ERROR no SimulatedTree in %s\n", file); gSystem->Exit(3); }
  Long64_t n = t->GetEntries(), hit = 0, entries = 0;
  double esum = 0;
  // no SSSD branch means npsimulation never built the detector (see the trap list)
  if (!t->GetBranch("SSSD")) { printf("NPBENCH mode=%s events=%lld hits=0 branch=0 entries=0 esum=0\n", label, n); gSystem->Exit(0); }
  TSSSDData* d = nullptr;
  t->SetBranchAddress("SSSD", &d);
  for (Long64_t i = 0; i < n; ++i) {
    t->GetEntry(i);
    const int m = d->GetEnergyMult();
    if (m > 0) ++hit;
    entries += m;
    for (int j = 0; j < m; ++j) esum += d->GetEnergy(j);
  }
  printf("NPBENCH mode=%s events=%lld hits=%lld branch=1 entries=%lld esum=%.6f\n", label, n, hit, entries, esum);
  gSystem->Exit(0);
}
