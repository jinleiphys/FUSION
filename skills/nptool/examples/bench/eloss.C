// eloss.C: residual energy of a 12 MeV proton after 300 um of silicon at 45 deg and at 0 deg,
// with NPTool's own energy-loss class and the SRIM table it ships.
//   root -l -b -q eloss.C
void eloss() {
  gSystem->Load("libNPPhysics");
  NPL::EnergyLoss a("proton_Si.SRIM", "SRIM", 100);
  printf("NPBENCH mode=eloss e45=%.6f e0=%.6f\n", a.Slow(12., 300 * NPUNITS::micrometer, 45 * NPUNITS::deg),
         a.Slow(12., 300 * NPUNITS::micrometer, 0.));
  gSystem->Exit(0);
}
