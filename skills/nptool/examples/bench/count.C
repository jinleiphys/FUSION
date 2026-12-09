// count.C: what an npsimulation output file holds, for verify_nptool.sh.
//   root -l -b -q 'count.C("out/alpha.root", "alpha", "")'
//   root -l -b -q 'count.C("out/dp.root", "dp", "dp.kin")'      also dumps kinematics
// Needs ROOT_INCLUDE_PATH to contain $NPTOOL/NPLib/include (env.sh sets it).
//
// Record: events; hits = events with an SSSD signal (GetEnergyMult() > 0), counted twice, by
// the loop and by a TTree selection (hits_formula), so a broken loop shows; entries and esum
// over all SSSD entries (at the pinned commit an SSSD writes every strip hit twice: count
// events, never entries); branch = 0 if the tree has no SSSD branch (the detector was never
// built); gen_name, gen_tmin, gen_tmax = the particles the generator produced and their
// kinetic-energy range: the reaction products (ReactionConditions) in a reaction run, the
// emitted particles (InitialConditions), both when both are present; beam_min, beam_max = the range of the beam
// energy at the reaction (0 without a reaction).
// The dump file gets about 50000 protons among the reaction products, taken evenly over the
// whole run (every k-th event), with the beam energy at the reaction, the proton's lab kinetic
// energy and the cosine of its lab angle to the beam.
R__LOAD_LIBRARY(libNPSSSD)
R__LOAD_LIBRARY(libNPInitialConditions)
R__LOAD_LIBRARY(libNPReactionConditions)
#include "TSSSDData.h"
#include "TInitialConditions.h"
#include "TReactionConditions.h"
#include <set>
void count(const char* file, const char* label, const char* dump = "") {
  TFile f(file);
  auto t = (TTree*)f.Get("SimulatedTree");
  if (!t) { printf("NPBENCH_ERROR no SimulatedTree in %s\n", file); gSystem->Exit(3); }
  const Long64_t n = t->GetEntries();
  TInitialConditions* ic = nullptr;
  TReactionConditions* rc = nullptr;
  // both branches may exist; per event the reaction products win when there are any
  if (t->GetBranch("ReactionConditions")) t->SetBranchAddress("ReactionConditions", &rc);
  if (t->GetBranch("InitialConditions")) t->SetBranchAddress("InitialConditions", &ic);
  if (!rc && !ic) { printf("NPBENCH_ERROR neither ReactionConditions nor InitialConditions in the tree\n"); gSystem->Exit(3); }
  TSSSDData* d = nullptr;
  const bool has = t->GetBranch("SSSD") != nullptr;
  if (has) t->SetBranchAddress("SSSD", &d);
  Long64_t hit = 0, entries = 0, ndump = 0;
  double esum = 0, tmin = 1e300, tmax = -1e300, bmin = 1e300, bmax = -1e300;
  std::set<std::string> names;
  FILE* out = (dump && dump[0]) ? fopen(dump, "w") : nullptr;
  const Long64_t stride = std::max<Long64_t>(1, n / 50000);
  for (Long64_t i = 0; i < n; ++i) {
    t->GetEntry(i);
    const bool reaction = rc && rc->GetParticleMultiplicity() > 0;
    if (reaction) { bmin = std::min(bmin, rc->GetBeamEnergy()); bmax = std::max(bmax, rc->GetBeamEnergy()); }
    // InitialConditions holds what a source emitted (in a reaction run, the beam as well):
    // every name from both branches is reported, so an extra generator shows up
    const int nic = ic ? ic->GetParticleMultiplicity() : 0;
    for (int k = 0; k < nic; ++k) {
      names.insert(ic->GetParticleName(k));
      tmin = std::min(tmin, ic->GetKineticEnergy(k)); tmax = std::max(tmax, ic->GetKineticEnergy(k));
    }
    const int np = reaction ? rc->GetParticleMultiplicity() : 0;
    for (int k = 0; k < np; ++k) {
      names.insert(rc->GetParticleName(k));
      const double T = rc->GetKineticEnergy(k);
      tmin = std::min(tmin, T); tmax = std::max(tmax, T);
      if (out && i % stride == 0 && rc->GetParticleName(k) == "proton") {
        fprintf(out, "%.9g %.9g %.12g\n", rc->GetBeamEnergy(), T,
                rc->GetParticleDirection(k).Unit().Dot(rc->GetBeamDirection().Unit()));
        ++ndump;
      }
    }
    if (!has) continue;
    const int m = d->GetEnergyMult();
    if (m > 0) ++hit;
    entries += m;
    for (int j = 0; j < m; ++j) esum += d->GetEnergy(j);
  }
  if (out) fclose(out);
  const Long64_t hf = has ? t->GetEntries("fSSSD_StripE_Energy@.size()>0") : 0;
  std::string nm;
  for (auto& s : names) nm += (nm.empty() ? "" : ",") + s;
  if (nm.empty()) nm = "none";
  printf("NPBENCH mode=%s events=%lld hits=%lld hits_formula=%lld branch=%d entries=%lld esum=%.6f "
         "gen_name=%s gen_tmin=%.9g gen_tmax=%.9g beam_min=%.9g beam_max=%.9g\n", label, n, hit, hf,
         has ? 1 : 0, entries, esum, nm.c_str(), names.empty() ? 0. : tmin, names.empty() ? 0. : tmax,
         bmax < 0 ? 0. : bmin, bmax < 0 ? 0. : bmax);
  gSystem->Exit(0);
}
