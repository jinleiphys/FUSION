# Simulated annealing

**PhySH lineage:** [Monte Carlo methods](monte-carlo-methods.md) > Simulated annealing

**Broader:** [Monte Carlo methods](monte-carlo-methods.md)

## Landscape

Simulated annealing is a stochastic optimization algorithm adapted in nuclear physics to navigate complex, high-dimensional parameter spaces and identify global minima, particularly for the chi-square function used in fitting effective interactions and for cluster identification in heavy-ion collisions. Its importance stems from the need to accurately model nuclear structure and reaction dynamics, from the ground-state properties of exotic nuclei to the multifragmentation of spectator matter, where traditional deterministic methods often fail due to the ruggedness of the energy hypersurface.

The main methodological threads are parameter optimization and clusterization. For parameter fitting, the simulated annealing method was first implemented to determine Skyrme-type effective nucleon-nucleon interactions by minimizing chi-square against extensive experimental data on nuclear radii and ground-state properties. This approach was later extended to construct parameter sets for extended Skyrme interactions, including additional momentum and density-dependent forces, and to fit Gogny-type forces for hypernuclei. For clusterization, the Simulated Annealing Clusterization Algorithm (SACA) was developed to identify fragments in heavy-ion reactions, using binding energy criteria that were later refined with a modified Bethe-Weizsäcker mass formula. This algorithm has been applied within quantum molecular dynamics models to study spectator fragmentation and has been adapted into new approaches like FRIGA for identifying isotopes and hypernuclei in n-body transport simulations.

Open questions and active directions include the sensitivity of cluster formation to the parameters governing the simulated annealing algorithm, as demonstrated by the FRIGA approach and studies of spectator fragmentation at low incident energies. The development of a common clusterization library (CCL) aims to standardize comparisons between methods like SACA, minimum spanning tree, and coalescence. Furthermore, the extension of these techniques to hypernuclei production and the exploration of hybrid quantum-classical schemes, such as hybrid quantum annealing via molecular dynamics, represent emerging frontiers that seek to improve computational efficiency and accuracy for large-scale nuclear many-body problems.

**Papers:** 21

- [2611.27402](../papers/2611.27402.md) (2026) [2] Quantum computing for gearing down complex many-fermion problems
- [2512.02084](../papers/2512.02084.md) (2025) [1] Modifications in clusterization procedures for heavy-ion collisions: minimum spanning tree, simulated annealing, coalesc...
- [2312.15534](../papers/2312.15534.md) (2023) [2] The imprint of conservation laws on correlated particle production
- [2312.09648](../papers/2312.09648.md) (2023) [2] Structure of single $Λ$-hypernuclei with Gogny-type $Λ$-nucleon forces
- [2004.03972](../papers/2004.03972.md) (2020) [2] Hybrid Quantum Annealing via Molecular Dynamics
- [1911.11892](../papers/1911.11892.md) (2019) [2] Parton Hadron Quantum Molecular Dynamics (PHQMD) -- a Novel Microscopic N-Body Transport Approach for Heavy-Ion Dynamics...
- [1907.03860](../papers/1907.03860.md) (2019) [2] Parton-Hadron-Quantum-Molecular Dynamics (PHQMD) -- A Novel Microscopic N-Body Transport Approach for Heavy-Ion Collisio...
- [1906.06162](../papers/1906.06162.md) (2019) [2] FRIGA, A New Approach To Identify Isotopes and Hyper-nuclei In N-Body Transport Models
- [1809.05587](../papers/1809.05587.md) (2018) [2] Parameter Optimization and Uncertainty Analysis of FREYA for Spontaneous Fission
- [1510.06459](../papers/1510.06459.md) (2015) [2] Extended Skyrme interactions for nuclear matter, finite nuclei and neutron stars
- [1509.06648](../papers/1509.06648.md) (2015) [2] FRIGA, A New Approach To Identify Isotopes and Hypernuclei In N-Body Transport Models
- [1108.1454](../papers/1108.1454.md) (2011) [2] Spectator matter fragmentation in Au+Au reactions: Phase space analysis
- [1104.2120](../papers/1104.2120.md) (2011) [2] Optimal design of measurement network for neutronic activity field reconstruction by data assimilation
- [1009.5220](../papers/1009.5220.md) (2010) [2] Dynamical Study of Multifragmentation and Related Phenomena in Heavy-Ion Collisions
- [1009.2886](../papers/1009.2886.md) (2010) [2] Dynamical approach to spectator fragmentation in Au+Au reactions at 35 MeV/A
- [0912.5126](../papers/0912.5126.md) (2009) [2] Microscopic approach to the spectator matter fragmentation from 400 to 1000 AMeV
- [0912.5130](../papers/0912.5130.md) (2009) [2] Study of fragmentation using clusterization algorithm with realistic binding energies
- [nucl-th/0505071](../papers/nucl-th_0505071.md) (0000) [1] nucl-th/0505071
- [nucl-th/9305002](../papers/nucl-th_9305002.md) (0000) [1] nucl-th/9305002
- [nucl-th/9306023](../papers/nucl-th_9306023.md) (0000) [2] nucl-th/9306023
- [nucl-th/9811018](../papers/nucl-th_9811018.md) (0000) [1] nucl-th/9811018
