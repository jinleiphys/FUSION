// g4bench: the two runtime checks behind the geant4 skill's verify_geant4.sh.
//
//   g4bench he3  NEV SEED
//     0.0253 eV neutrons, pencil beam along the axis of a 2 cm cell of pure 3He
//     at 4 atm and 293.15 K. Prints the fraction that undergo 3He(n,p)3H.
//     Anchor: 1 - exp(-n sigma L) with sigma = 5333 +- 7 b (thermal value);
//     the cross section is 1/v, so the thermal motion of the gas does not change
//     the rate, and elastic scattering (a few b) is below the statistics.
//     The reaction is identified by its triton, NOT by a process name: under the
//     HP models 3He(n,p) is filed as "neutronInelastic", not "nCapture".
//
//   g4bench co60 NEV SEED THRESHOLD_YEARS
//     60Co at rest with G4RadioactiveDecayPhysics. Counts primaries whose decay produced a
//     60Ni daughter (reacted), and events that contain both cascade gammas, 1173.2 and
//     1332.5 keV within 1 keV (cascade): the second needs the photon-evaporation data.
//     Also prints the threshold the decay process actually uses after initialisation
//     (effective_threshold_years), so a control that silently got the wrong value is seen.
//     THRESHOLD_YEARS <= 0 leaves Geant4's default threshold for very long
//     decay times (1 year since 11.2): 60Co (mean life 7.6 y) then never decays and
//     no warning is printed. A large value (1e60) restores the decay. The cut is applied
//     to the mean life AND to the sampled decay time, so a value just above 7.6 y still
//     loses part of the decays; use a huge value.
//
// Output: one line beginning "G4BENCH", key=value pairs, integers only. Units: internal
// Geant4 units are used throughout; nothing here mixes in SI constants.
#include "G4RunManager.hh"
#include "G4VUserDetectorConstruction.hh"
#include "G4VUserPrimaryGeneratorAction.hh"
#include "G4UserSteppingAction.hh"
#include "G4UserEventAction.hh"
#include "G4VUserActionInitialization.hh"
#include "G4VModularPhysicsList.hh"
#include "G4ParticleGun.hh"
#include "G4ParticleTable.hh"
#include "G4IonTable.hh"
#include "G4NistManager.hh"
#include "G4Material.hh"
#include "G4Isotope.hh"
#include "G4Element.hh"
#include "G4Box.hh"
#include "G4Tubs.hh"
#include "G4LogicalVolume.hh"
#include "G4PVPlacement.hh"
#include "G4Step.hh"
#include "G4Track.hh"
#include "G4Event.hh"
#include "G4VProcess.hh"
#include "G4SystemOfUnits.hh"
#include "G4PhysicalConstants.hh"
#include "G4EmStandardPhysics.hh"
#include "G4DecayPhysics.hh"
#include "G4RadioactiveDecayPhysics.hh"
#include "G4HadronElasticPhysicsHP.hh"
#include "G4HadronPhysicsQGSP_BIC_HP.hh"
#include "G4HadronicParameters.hh"
#include "G4VRadioactiveDecay.hh"
#include "G4ProcessManager.hh"
#include "G4GenericIon.hh"
#include <cmath>
#include "Randomize.hh"
#include "G4Version.hh"
#include <cstdio>
#include <cstdlib>
#include <string>

static std::string gMode;
static long gReacted = 0, gEvents = 0;
static bool gThisEvent = false;
static long gCascade = 0;
static bool g1173 = false, g1332 = false;

struct Detector : G4VUserDetectorConstruction {
  G4VPhysicalVolume* Construct() override {
    auto nist = G4NistManager::Instance();
    auto vac = nist->FindOrBuildMaterial("G4_Galactic");
    auto worldLV = new G4LogicalVolume(new G4Box("world", 1 * m, 1 * m, 1 * m), vac, "world");
    auto world = new G4PVPlacement(nullptr, {}, worldLV, "world", nullptr, false, 0);
    if (gMode == "he3") {
      auto iso = new G4Isotope("He3", 2, 3, 3.0160293 * g / mole);
      auto el = new G4Element("enrichedHe3", "He3", 1);
      el->AddIsotope(iso, 100. * perCent);
      const double P = 4. * atmosphere, T = 293.15 * kelvin;
      // ideal gas, all in Geant4 units: rho = P M / (N_A k T)
      const double rho = P * (3.0160293 * g / mole) / (Avogadro * k_Boltzmann * T);
      auto gas = new G4Material("He3gas", rho, 1, kStateGas, T, P);
      gas->AddElement(el, 1);
      auto cellLV = new G4LogicalVolume(new G4Tubs("cell", 0, 2 * cm, 1 * cm, 0, twopi), gas, "cell");
      new G4PVPlacement(nullptr, G4ThreeVector(0, 0, 1 * cm), cellLV, "cell", worldLV, false, 0, true);
      std::printf("G4BENCH_INFO he3_number_density_per_cm3=%.6e\n",
                  gas->GetTotNbOfAtomsPerVolume() * cm3);
    }
    return world;
  }
};

struct Generator : G4VUserPrimaryGeneratorAction {
  G4ParticleGun gun{1};
  void GeneratePrimaries(G4Event* ev) override {
    gun.SetParticlePosition({0, 0, -1 * mm});
    if (gMode == "he3") {
      gun.SetParticleDefinition(G4ParticleTable::GetParticleTable()->FindParticle("neutron"));
      gun.SetParticleEnergy(0.0253 * eV);
      gun.SetParticleMomentumDirection({0, 0, 1});
    } else {
      // Ions are created here, not in the constructor: GenericIon is not ready
      // before the run is initialised (G4Exception PART105, then a null pointer).
      gun.SetParticleDefinition(G4IonTable::GetIonTable()->GetIon(27, 60, 0.));
      gun.SetParticleCharge(0.);
      gun.SetParticleEnergy(0.);
      gun.SetParticleMomentumDirection({0, 0, 1});
    }
    gun.GeneratePrimaryVertex(ev);
  }
};

struct Stepping : G4UserSteppingAction {
  void UserSteppingAction(const G4Step* step) override {
    auto trk = step->GetTrack();
    if (gMode == "he3") {
      // a triton produced anywhere = 3He(n,p)3H happened
      if (trk->GetParentID() == 1 && trk->GetCurrentStepNumber() == 1 &&
          trk->GetDefinition()->GetParticleName() == "triton")
        gThisEvent = true;
      return;
    }
    // A decay is a step of the primary that PRODUCES the daughter 60Ni. Counting the process
    // invocation alone is not enough: with the 60Co decay file missing, the process still
    // fires and produces nothing. The excited 60Ni must live long enough to de-excite, so only
    // light particles are killed; gammas are counted when they are created.
    auto sec = step->GetSecondaryInCurrentStep();
    if (sec) {
      for (auto t : *sec) {
        auto d = t->GetDefinition();
        if (trk->GetTrackID() == 1 && d->GetAtomicNumber() == 28 && d->GetAtomicMass() == 60) gThisEvent = true;
        if (d->GetParticleName() == "gamma") {
          const double e = t->GetKineticEnergy() / keV;
          if (std::fabs(e - 1173.228) < 1.) g1173 = true;
          if (std::fabs(e - 1332.492) < 1.) g1332 = true;
        }
      }
    }
    if (trk->GetDefinition()->GetAtomicMass() == 0 || trk->GetDefinition()->GetParticleName() == "e-")
      trk->SetTrackStatus(fStopAndKill);
  }
};

struct Events : G4UserEventAction {
  void BeginOfEventAction(const G4Event*) override { gThisEvent = g1173 = g1332 = false; }
  void EndOfEventAction(const G4Event*) override {
    ++gEvents;
    if (gThisEvent) ++gReacted;
    if (g1173 && g1332) ++gCascade;
  }
};

struct Actions : G4VUserActionInitialization {
  void Build() const override {
    SetUserAction(new Generator);
    SetUserAction(new Stepping);
    SetUserAction(new Events);
  }
};

struct Physics : G4VModularPhysicsList {
  explicit Physics(double thresholdYears) {
    RegisterPhysics(new G4EmStandardPhysics);
    RegisterPhysics(new G4DecayPhysics);
    if (gMode == "he3") {
      RegisterPhysics(new G4HadronElasticPhysicsHP);
      RegisterPhysics(new G4HadronPhysicsQGSP_BIC_HP);
    } else {
      // Must be set BEFORE the physics is constructed.
      if (thresholdYears > 0)
        G4HadronicParameters::Instance()->SetTimeThresholdForRadioactiveDecay(thresholdYears * year);
      RegisterPhysics(new G4RadioactiveDecayPhysics);
    }
  }
};

int main(int argc, char** argv) {
  if (argc < 4) {
    std::fprintf(stderr, "usage: g4bench he3 NEV SEED | g4bench co60 NEV SEED THRESHOLD_YEARS\n");
    return 2;
  }
  gMode = argv[1];
  if (gMode != "he3" && gMode != "co60") { std::fprintf(stderr, "unknown mode %s\n", argv[1]); return 2; }
  const long nev = std::atol(argv[2]);
  const long seed = std::atol(argv[3]);
  const double thr = (gMode == "co60" && argc > 4) ? std::atof(argv[4]) : 0.;
  G4Random::setTheSeed(seed);

  auto rm = new G4RunManager;  // sequential: one seed, reproducible
  rm->SetUserInitialization(new Detector);
  rm->SetUserInitialization(new Physics(thr));
  rm->SetUserInitialization(new Actions);
  rm->Initialize();
  // the threshold the decay process really uses (-1: no radioactive decay in this mode)
  double eff = -1.;
  if (gMode == "co60") {
    auto pv = G4GenericIon::GenericIon()->GetProcessManager()->GetProcessList();
    for (size_t i = 0; i < pv->size(); ++i)
      if (auto rd = dynamic_cast<G4VRadioactiveDecay*>((*pv)[i])) eff = rd->GetThresholdForVeryLongDecayTime() / year;
    if (eff < 0) { std::fprintf(stderr, "g4bench: no radioactive-decay process on GenericIon\n"); return 3; }
  }
  rm->BeamOn(nev);
  // integers only; the verifier recomputes the fraction and its error from them
  std::printf("G4BENCH mode=%s g4version=%d nev=%ld seed=%ld threshold_years=%g "
              "effective_threshold_years=%g reacted=%ld cascade=%ld\n",
              gMode.c_str(), G4VERSION_NUMBER, gEvents, seed, thr, eff, gReacted, gCascade);
  delete rm;
  return 0;
}
