#!/usr/bin/env python3
"""Reference values for verify_nptool.sh, computed without NPTool (standard library only).

    reference.py alpha [ENERGYLOSS_DIR]     hit fraction of the alpha case (analytic) and, with
                                            the directory, the mean energy an alpha deposits
                                            (He4_Al.SRIM, He4_Si.SRIM)
    reference.py dp [NPHI]                  hit fraction of the (d,p) case (kinematics, quadrature)
    reference.py eloss SRIM_TABLE           residual energies of the eloss case (table integration)
    reference.py closure DUMP               missing-mass excitation energy of 133Sn, event by
                                            event, from count.C's kinematics dump
Each prints one line "REF mode=... key=value ...".

Geometry, read from NPSimulation/Detectors/SSSD at the pinned commit: the silicon is a 50 x 50
mm square, 20 um thick, centred in its frame; the frame centre is placed at R + 1 mm along the
detector axis (SSSD.cc adds the unit axis vector, 1 mm in Geant4 units, to R). The front face
is therefore at R + 1 - 0.01 mm. Edges: along y, and along (-cos theta, 0, sin theta) for a
detector at polar angle theta and PHI 0.
"""
import math
import re
import sys

HALF = 25.0                       # mm, half side of the silicon
FRONT_OFFSET = 1.0 - 0.010        # mm, front face relative to R


def square_fraction(d, a=HALF):
    """Fraction of an isotropic point source hitting a square of half side a, centred on the
    axis at distance d: Omega/(4 pi), Omega = 4 atan(a^2 / (d sqrt(d^2 + 2 a^2)))."""
    return math.atan(a * a / (d * math.sqrt(d * d + 2 * a * a))) / math.pi


def srim(path):
    E, S = [], []
    for line in open(path):
        m = re.match(r"\s*([\d.]+)\s+(eV|keV|MeV)\s+([\d.E+-]+)\s+([\d.E+-]+)\s", line)
        if m:
            E.append(float(m.group(1)) * {"eV": 1e-6, "keV": 1e-3, "MeV": 1.0}[m.group(2)])
            S.append(float(m.group(3)) + float(m.group(4)))      # electronic + nuclear, keV/um
    lE, lS = [math.log(e) for e in E], [math.log(s) for s in S]

    def stop(e):                                                  # log-log interpolation
        x = math.log(e)
        k = max(1, min(len(lE) - 1, next((i for i, v in enumerate(lE) if v >= x), len(lE) - 1)))
        f = (x - lE[k - 1]) / (lE[k] - lE[k - 1])
        return math.exp(lS[k - 1] + f * (lS[k] - lS[k - 1]))
    return stop, len(E)


def through(e, stop, um, n=2000):
    """Energy after um micrometres (RK2 in path length); 0 if the particle stops."""
    h = um / n
    for _ in range(n):
        if e <= 0.01:
            return 0.0
        e1 = e - 0.5 * h * stop(e) / 1000
        e -= h * stop(max(e1, 0.005)) / 1000
    return max(e, 0.0)


def alpha(eloss_dir=None):
    R = 100.0
    d = R + FRONT_OFFSET
    out = f"REF mode=alpha d_mm={d:.3f} frac={square_fraction(d):.8f} frac_at_R={square_fraction(R):.8f}"
    if eloss_dir:
        # mean deposit in the 20 um silicon behind 0.4 um of aluminium, averaged over the face
        # with the solid-angle weight of each point (cos theta / r^2 = d / r^3)
        sAl, _ = srim(eloss_dir.rstrip("/") + "/He4_Al.SRIM")
        sSi, _ = srim(eloss_dir.rstrip("/") + "/He4_Si.SRIM")
        num = den = 0.0
        N = 40
        for i in range(N):
            for j in range(N):
                x = -HALF + (i + 0.5) * 2 * HALF / N
                y = -HALF + (j + 0.5) * 2 * HALF / N
                r = math.sqrt(d * d + x * x + y * y)
                c, w = d / r, d / r ** 3
                e = through(5.486, sAl, 0.4 / c)
                num += w * (e - through(e, sSi, 20.0 / c))
                den += w
        out += f" dep_mev={num / den:.5f}"
    print(out)


# ---- 132Sn(d,p)133Sn(g.s.), 1320 MeV total, protons isotropic in the CM
U, ME = 931.49410242, 0.51099895          # MeV; AME2020 mass excesses below (keV)
def nuclear_mass(A, Z, excess_keV):
    return A * U + excess_keV / 1e3 - Z * ME


def dp(nphi=720, ncos=4000):
    mb = nuclear_mass(132, 50, -76546.6)
    mt = nuclear_mass(2, 1, 13135.7)
    mp = nuclear_mass(1, 1, 7288.97)
    mr = nuclear_mass(133, 50, -70873.9)
    Eb = 1320.0 + mb
    pb = math.sqrt(Eb * Eb - mb * mb)
    s = (Eb + mt) ** 2 - pb * pb
    beta = pb / (Eb + mt)
    gam = 1 / math.sqrt(1 - beta * beta)
    E3 = (s + mp * mp - mr * mr) / (2 * math.sqrt(s))
    p3 = math.sqrt(E3 * E3 - mp * mp)
    th = math.radians(130.0)
    w = (math.sin(th), 0.0, math.cos(th))           # detector axis
    v = (-math.cos(th), 0.0, math.sin(th))          # in-plane edge directions: v and y
    d = 60.0 + FRONT_OFFSET
    hit = 0.0
    # midpoint quadrature, uniform in cos(theta_cm) and phi: each cell has equal CM solid angle
    for i in range(ncos):
        c = -1 + (i + 0.5) * 2 / ncos
        sn = math.sqrt(1 - c * c)
        pz = gam * (p3 * c + beta * E3)
        pt = p3 * sn
        for j in range(nphi):
            ph = (j + 0.5) * 2 * math.pi / nphi
            px, py = pt * math.cos(ph), pt * math.sin(ph)
            k = px * w[0] + pz * w[2]
            if k <= 0:
                continue
            t = d / k                                   # stretch to the detector plane
            x = (px * v[0] + pz * v[2]) * t
            y = py * t
            if abs(x) < HALF and abs(y) < HALF:
                hit += 1
    print(f"REF mode=dp d_mm={d:.3f} frac={hit / (ncos * nphi):.8f} ncos={ncos} nphi={nphi}")


def closure(path):
    """Ex = missing mass - m(133Sn) from the beam energy at the vertex and the proton's lab
    energy and angle; a correct ground-state simulation gives 0 in every event, up to the
    difference between NPTool's mass table and AME2020."""
    mb = nuclear_mass(132, 50, -76546.6)
    mt = nuclear_mass(2, 1, 13135.7)
    mp = nuclear_mass(1, 1, 7288.97)
    mr = nuclear_mass(133, 50, -70873.9)
    ex = []
    for line in open(path):
        tb, tp, c = (float(v) for v in line.split())
        Eb, Ep = tb + mb, tp + mp
        pb, pp = math.sqrt(Eb * Eb - mb * mb), math.sqrt(Ep * Ep - mp * mp)
        E4 = Eb + mt - Ep
        p4sq = pb * pb + pp * pp - 2 * pb * pp * c
        ex.append(math.sqrt(E4 * E4 - p4sq) - mr)
    n = len(ex)
    if n == 0:
        sys.exit("closure: empty dump")
    mean = sum(ex) / n
    rms = math.sqrt(sum((e - mean) ** 2 for e in ex) / n)
    print(f"REF mode=closure n={n} ex_mean_kev={1000 * mean:.4f} ex_rms_kev={1000 * rms:.4f} "
          f"ex_maxabs_kev={1000 * max(abs(e) for e in ex):.4f}")


def eloss(table):
    E, S = [], []
    for line in open(table):
        m = re.match(r"\s*([\d.]+)\s+(eV|keV|MeV)\s+([\d.E+-]+)\s+([\d.E+-]+)\s", line)
        if m:
            scale = {"eV": 1e-6, "keV": 1e-3, "MeV": 1.0}[m.group(2)]
            E.append(float(m.group(1)) * scale)
            S.append(float(m.group(3)) + float(m.group(4)))      # electronic + nuclear, keV/um
    lE, lS = [math.log(e) for e in E], [math.log(s) for s in S]

    def stop(e):                                                  # log-log interpolation
        x = math.log(e)
        k = max(1, min(len(lE) - 1, next((i for i, v in enumerate(lE) if v >= x), len(lE) - 1)))
        f = (x - lE[k - 1]) / (lE[k] - lE[k - 1])
        return math.exp(lS[k - 1] + f * (lS[k] - lS[k - 1]))

    def residual(e, um, n=20000):
        h = um / n
        for _ in range(n):                                        # RK2 in path length
            e1 = e - 0.5 * h * stop(e) / 1000
            e -= h * stop(e1) / 1000
        return e

    print(f"REF mode=eloss e45={residual(12.0, 300 * math.sqrt(2)):.6f} e0={residual(12.0, 300.0):.6f} "
          f"table_points={len(E)}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "alpha":
        alpha(sys.argv[2] if len(sys.argv) > 2 else None)
    elif mode == "dp":
        dp(int(sys.argv[2]) if len(sys.argv) > 2 else 720)
    elif mode == "eloss" and len(sys.argv) == 3:
        eloss(sys.argv[2])
    elif mode == "closure" and len(sys.argv) == 3:
        closure(sys.argv[2])
    else:
        sys.exit(__doc__)
