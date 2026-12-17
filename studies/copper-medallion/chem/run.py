"""Batch equilibrium of a prescribed pure Cu dose in aerated NaCl water.
Run from this directory with Python 3.12 and phreeqc 1.1.1. No downloads.
"""
from __future__ import annotations

import csv
import hashlib
import math
from importlib.metadata import version
from pathlib import Path

from phreeqc import Phreeqc

HERE = Path(__file__).resolve().parent
DB = HERE / "wateq4f.dat"
DB_SHA256 = "7816c92eadd28f7e4703efa467a038a197748cd38f410d81aa7909fde1c8912f"
F = 96485.33212331002
AREA_CM2, FILM_MM, HOURS = 1.0, 1.0, 24.0
FILM_KG = AREA_CM2 * (FILM_MM / 10) * 1e-3  # assume 1 g of solvent per cm3
CU, O, H, C, CL = 63.546, 15.999, 1.008, 12.011, 35.45
OH = O + H
CO3 = C + 3 * O
UG_FACTOR = FILM_KG * 1e6 / AREA_CM2  # mol/kg initial water x g/mol -> ug/cm2
# PHREEQC name: formula, total Cu, Cu(I), Cl, C, molar mass of whole mineral
SOLIDS = {
    "Tenorite": ("CuO", 1, 0, 0, 0, CU + O),
    "Malachite": ("Cu2(OH)2CO3", 2, 0, 0, 1, 2 * CU + 2 * OH + CO3),
    "Azurite": ("Cu3(OH)2(CO3)2", 3, 0, 0, 2, 3 * CU + 2 * OH + 2 * CO3),
    "Atacamite": ("Cu2(OH)3Cl", 2, 0, 1, 0, 2 * CU + 3 * OH + CL),
    "Cuprite": ("Cu2O", 2, 2, 0, 0, 2 * CU + O),
    "Nantokite": ("CuCl", 1, 1, 1, 0, CU + CL),
    "Cu(OH)2": ("Cu(OH)2", 1, 0, 0, 0, CU + 2 * OH),
    "CuCO3": ("CuCO3", 1, 0, 0, 1, CU + CO3),
    "Melanothallite": ("CuCl2", 1, 0, 2, 0, CU + 2 * CL),
}
CU_I = ("Cu+", "CuCl2-", "CuCl3-2")
SPECIES = CU_I + ("Cu+2", "CuOH+", "Cu(OH)2", "Cu(OH)3-", "Cu(OH)4-2",
                  "Cu2(OH)2+2", "CuCl+", "CuCl2", "CuCl3-", "CuCl4-2",
                  "CuCO3", "Cu(CO3)2-2", "CuHCO3+")
SOLID_NAMES = " ".join(SOLIDS)


def cases():
    for pco2 in (0.00042, 0.01):
        for chloride in (0.1, 1.0, 10.0, 100.0):
            for j in (0.01, 0.1, 1.0):
                code = f"C{pco2 * 1e6:05.0f}_Cl{chloride * 10:04.0f}_J{j * 100:03.0f}"
                charge = j * 1e-6 * AREA_CM2 * HOURS * 3600
                mol = charge / (2 * F)
                yield dict(case_id=code, j_uA_cm2=j, NaCl_mmol_kgw=chloride,
                           pCO2_atm=pco2, pO2_atm=0.20946, temp_C=25, area_cm2=AREA_CM2,
                           film_mm=FILM_MM, wet_h=HOURS, water_kg=FILM_KG, charge_C=charge,
                           Cu_feed_mol=mol, Cu_feed_mol_kgw=mol / FILM_KG,
                           Cu_feed_ug_cm2=mol * CU * 1e6 / AREA_CM2)


def deck(case, mode, water=1.0):
    """Neutral CuMetal input, no artificial counter-ion. Gases are in excess."""
    salts = case["NaCl_mmol_kgw"] / 1000
    solids = "\n".join(f" {name} 0 0" for name in SOLIDS) if mode == "eq" else ""
    return f"""TITLE {case['case_id']} / {mode} / initial kg water {water}
SOLUTION 1
 temp {case['temp_C']}
 units mol/kgw
 -water {water}
 pH 7 charge
 Na {salts}
 Cl {salts}
EQUILIBRIUM_PHASES 1
 O2(g) {math.log10(case['pO2_atm'])} {10 * water}
 CO2(g) {math.log10(case['pCO2_atm'])} {10 * water}
{solids}
REACTION 1
 CuMetal 1
 {case['Cu_feed_mol_kgw'] * water} moles
SELECTED_OUTPUT 1
 -reset false
 -high_precision true
 -pH true
 -pe true
 -water true
 -charge_balance true
 -percent_error true
 -ionic_strength true
 -totals Cu Cu(1) Cu(2) Cl C O(0) Na
 -molalities {' '.join(SPECIES)} Cl- HCO3- CO3-2 CO2 O2
 -activities Cu+2 H+ HCO3- Cl- H2O
 -saturation_indices {SOLID_NAMES} CuMetal O2(g) CO2(g)
 -equilibrium_phases {SOLID_NAMES} O2(g) CO2(g)
END
"""


def solve(text):
    engine = Phreeqc()
    if engine.GetVersionString() != "3.8.6-17100":
        raise RuntimeError("Unexpected IPhreeqc build " + engine.GetVersionString())
    if engine.LoadDatabase(str(DB)) or engine.RunString(text):
        raise RuntimeError(engine.GetErrorString())
    if engine.GetWarningString():
        raise RuntimeError(engine.GetWarningString())
    columns = engine.GetSelectedOutput()
    if not columns or any(len(values) != 2 for values in columns.values()):
        raise RuntimeError("Expected initial speciation followed by a batch endpoint")
    row = {key: values[-1] for key, values in columns.items()}
    if not all(math.isfinite(value) for value in row.values()):
        raise RuntimeError("Non-finite selected output")
    return row


def save(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    if version("phreeqc") != "1.1.1" or hashlib.sha256(DB.read_bytes()).hexdigest() != DB_SHA256:
        raise RuntimeError("Check requirements.txt and wateq4f.dat")
    (HERE / "decks").mkdir(exist_ok=True)
    inputs = list(cases())
    results, species, phases, states = [], [], [], []
    for case in inputs:
        code, feed = case["case_id"], case["Cu_feed_mol_kgw"]
        for mode in ("aq", "eq"):
            path = HERE / "decks" / f"{code}_{mode}.pqi"
            path.write_text(deck(case, mode), encoding="ascii")
            raw = solve(path.read_text(encoding="ascii"))
            meta = dict(case_id=code, mode=mode)
            states.append({**meta, **raw})
            water = raw["mass_H2O"]
            dissolved = raw["Cu(mol/kgw)"] * water
            solid = 0.0
            for name, (formula, ncu, ncu1, ncl, nc, mw) in SOLIDS.items():
                mol = raw[name]  # all included solids started at zero
                solid += ncu * mol
                phases.append(dict(**meta, phase=name, formula=formula, SI=raw["si_" + name],
                                   mineral_mol_per_initial_kgw=mol, mineral_ug_cm2=mol * mw * UG_FACTOR,
                                   Cu_ug_cm2=mol * ncu * CU * UG_FACTOR,
                                   Cu_pct_feed=100 * mol * ncu / feed))
            for name in SPECIES:
                ncu = 2 if name == "Cu2(OH)2+2" else 1
                amount = raw["m_" + name + "(mol/kgw)"]
                species.append(dict(**meta, species=name, oxidation_state=1 if name in CU_I else 2,
                                    Cu_atoms=ncu, mol_kgw=amount,
                                    Cu_pct_dissolved=100 * amount * ncu * water / dissolved))
            if mode == "aq":
                continue
            balance = dissolved + solid - feed
            result = dict(case_id=code, j_uA_cm2=case["j_uA_cm2"], NaCl_mmol_kgw=case["NaCl_mmol_kgw"],
                          pCO2_atm=case["pCO2_atm"], Cu_feed_ug_cm2=case["Cu_feed_ug_cm2"],
                          pH=raw["pH"], pe=raw["pe"], ionic_strength_mol_kgw=raw["mu"],
                          Cu_aq_umol_kgw=raw["Cu(mol/kgw)"] * 1e6,
                          free_Cu2_umol_kgw=raw["m_Cu+2(mol/kgw)"] * 1e6,
                          Cu_aq_ug_cm2=dissolved * CU * UG_FACTOR,
                          Cu_solid_ug_cm2=solid * CU * UG_FACTOR, Cu_solid_pct=100 * solid / feed,
                          Cu_balance_error_ug_cm2=balance * CU * UG_FACTOR,
                          Cu_balance_rel=balance / feed, charge_balance_eq_per_initial_kgw=raw["charge(eq)"],
                          precipitates="+".join(name for name in SOLIDS if raw[name] > 1e-12) or "none")
            for name, data in SOLIDS.items():
                result[name + "_ug_cm2"] = raw[name] * data[-1] * UG_FACTOR
            results.append(result)
    for file, rows in (("inputs.csv", inputs), ("results.csv", results), ("species.csv", species),
                       ("phases.csv", phases), ("states.csv", states)):
        save(file, rows)
        print(f"{file}: {len(rows)} rows")


if __name__ == "__main__":
    main()
