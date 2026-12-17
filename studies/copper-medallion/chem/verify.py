"""Check the exported tables and replay every case with the actual 0.1 mL film."""
import csv
import hashlib
import json
import math
import platform
from collections import Counter
from importlib.metadata import version

from phreeqc import Phreeqc
from run import DB, DB_SHA256, HERE, SOLIDS, SPECIES, cases, deck, solve

TEXT = {"case_id", "mode", "phase", "formula", "species", "precipitates"}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(name, count, *index):
    table = {}
    with (HERE / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = tuple(row[k] for k in ("case_id", *index))
            require(key not in table, (name, key, "duplicate"))
            for k, v in row.items():
                if k not in TEXT:
                    row[k] = float(v)
                    require(math.isfinite(row[k]), (name, key, k, "non-finite"))
            table[key] = row
    require(len(table) == count, (name, "expected", count, "got", len(table)))
    return table


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    require(sha(DB) == DB_SHA256 and version("phreeqc") == "1.1.1", "Wrong DB or package")
    inputs = read("inputs", 24)
    results = read("results", 24)
    states = read("states", 48, "mode")
    phases = read("phases", 432, "mode", "phase")
    species = read("species", 768, "mode", "species")
    require(len(list((HERE / "decks").glob("*.pqi"))) == 48, "Expected 48 decks")
    checks = {}
    assemblages = Counter()

    def check(label, delta, tolerance):
        value = abs(delta)
        require(value <= tolerance, (code, mode, label, value, tolerance))
        metric = checks.setdefault(label, dict(max_abs=0, tolerance=tolerance))
        metric["max_abs"] = max(value, metric["max_abs"])

    for case in cases():
        code, mode = case["case_id"], "input"
        a, b = inputs[code,], results[code,]
        require(a == case, (code, "input mismatch"))
        for k in ("j_uA_cm2", "NaCl_mmol_kgw", "pCO2_atm", "Cu_feed_ug_cm2"):
            require(a[k] == b[k], (code, k, "output mismatch"))
        # Fixed defaults re-derived independently, including F = N_A e.
        dose = a["j_uA_cm2"] * 1e-6 * 86400 / (2 * 6.02214076e23 * 1.602176634e-19)
        feed = dose / 0.0001
        salt = a["NaCl_mmol_kgw"] * 1e-3
        check("input_mol_kgw_relative", a["Cu_feed_mol_kgw"] / feed - 1, 1e-12)
        check("input_ug_cm2", a["Cu_feed_ug_cm2"] - dose * 63.546e6, 1e-11)
        for mode in ("aq", "eq"):
            row = states[code, mode]
            file = HERE / "decks" / f"{code}_{mode}.pqi"
            require(file.read_text(encoding="ascii") == deck(case, mode), file)
            direct = solve(deck(case, mode, water=0.0001))
            water, cu = row["mass_H2O"], row["Cu(mol/kgw)"]
            check("scale_pH", direct["pH"] - row["pH"], 1e-8)
            check("scale_aqueous_Cu_relative", direct["Cu(mol/kgw)"] / cu - 1, 1e-8)
            check("charge_eq_per_initial_kgw", row["charge(eq)"], 1e-10)
            for gas in ("CO2", "O2"):
                require(row[gas + "(g)"] > 0, (code, mode, "gas depleted"))
                check("gas_log10_atm", row["si_" + gas + "(g)"] - math.log10(a["p" + gas + "_atm"]), 1e-8)
            # Independent IAP calculations from log10 activities and 25 C constants.
            metal, h, w = row["la_Cu+2"], row["la_H+"], row["la_H2O"]
            calculated = {"Tenorite": metal + w - 2*h - 7.62,
                          "Malachite": 2*metal + 2*w + row["la_HCO3-"] - 3*h - 5.15,
                          "Atacamite": 2*metal + 3*w + row["la_Cl-"] - 3*h - 7.34}
            for name, si in calculated.items():
                check("recomputed_SI", si - row["si_" + name], 1e-8)
            copper = {1: 0.0, 2: 0.0}
            for name in SPECIES:
                sp = species[code, mode, name]
                m = sp["mol_kgw"]
                require(m == row[f"m_{name}(mol/kgw)"] and m >= 0, (code, mode, name))
                count = 2 if name == "Cu2(OH)2+2" else 1
                require(sp["Cu_atoms"] == count, name)
                copper[sp["oxidation_state"]] += count * m
                check("species_Cu_percent", sp["Cu_pct_dissolved"] - 100*count*m/cu, 1e-8)
            for z in copper:
                check("species_sum_per_dissolved_Cu", (copper[z] - row[f"Cu({z})(mol/kgw)"]) / cu, 1e-9)
            check("valence_sum_per_dissolved_Cu", sum(copper.values()) / cu - 1, 1e-9)
            solid = solid_cu1 = solid_cl = solid_c = 0.0
            present = []
            for name, (formula, ncu, n1, ncl, nc, mw) in SOLIDS.items():
                p = phases[code, mode, name]
                n, si = p["mineral_mol_per_initial_kgw"], p["SI"]
                require(n == row[name] and n >= 0 and si == row["si_" + name] and
                        p["formula"] == formula, (code, mode, name))
                check("scale_mineral_per_feed", (direct[name]/0.0001 - n)*ncu/feed, 1e-8)
                check("phase_Cu_ug_cm2", p["Cu_ug_cm2"] - n * ncu * 6354.6, 1e-10)
                check("phase_mass_ug_cm2", p["mineral_ug_cm2"] - n * mw * 100, 1e-10)
                check("phase_Cu_percent", p["Cu_pct_feed"] - 100*n*ncu/feed, 1e-8)
                if mode == "aq":
                    require(n == 0, (code, mode, "unexpected solid"))
                else:
                    require(b[name + "_ug_cm2"] == p["mineral_ug_cm2"], name)
                    check("positive_equilibrium_SI", max(0, si), 1e-8)
                    if n > 1e-12:
                        present.append(name)
                        check("precipitate_SI", si, 1e-8)
                solid += n * ncu
                solid_cu1 += n * n1
                solid_cl += n * ncl
                solid_c += n * nc
            # Initial brine has no added carbon or O2. O(0) counts oxygen atoms.
            check("Na_mol_per_initial_kgw", row["Na(mol/kgw)"] * water - salt, 1e-10)
            check("Cl_mol_per_initial_kgw", row["Cl(mol/kgw)"] * water + solid_cl - salt, 1e-10)
            check("C_mol_per_initial_kgw", row["C(mol/kgw)"] * water + solid_c + row["d_CO2(g)"], 1e-10)
            oxygen = -row["d_O2(g)"] - 0.5 * row["O(0)(mol/kgw)"] * water
            check("redox_O2_mol_per_initial_kgw", oxygen - (2*feed - copper[1]*water - solid_cu1)/4, 1e-10)
            check("all_Cu_balance_relative", (cu*water + solid)/feed - 1, 1e-8)
            if mode == "eq":
                assemblage = "+".join(present) or "none"
                assemblages[assemblage] += 1
                require(b["precipitates"] == assemblage and b["pH"] == row["pH"], code)
                check("aqueous_Cu_ug_cm2", b["Cu_aq_ug_cm2"] - cu * water * 6354.6, 1e-10)
                check("solid_Cu_ug_cm2", b["Cu_solid_ug_cm2"] - solid * 6354.6, 1e-10)
                check("solid_Cu_percent", b["Cu_solid_pct"] - 100*solid/feed, 1e-8)
                err = b["Cu_aq_ug_cm2"] + b["Cu_solid_ug_cm2"] - b["Cu_feed_ug_cm2"]
                check("reconstructed_balance_ug_cm2", b["Cu_balance_error_ug_cm2"] - err, 1e-10)
                check("eq_Cu_balance_ug_cm2", b["Cu_balance_error_ug_cm2"], 1e-8)
                check("eq_Cu_balance_relative", b["Cu_balance_rel"], 1e-8)

    ref = "C00420_Cl0010_J010"
    require(states[ref, "aq"]["si_Malachite"] > 4 and results[ref,]["precipitates"] == "Tenorite"
            and results["C10000_Cl0010_J010",]["precipitates"] == "Malachite", "Reference regression")
    paths = [DB, HERE/"requirements.txt", HERE/"run.py", HERE/"verify.py", *sorted(HERE.glob("*.csv"))]
    report = dict(passed=True, python=platform.python_version(), phreeqc_package=version("phreeqc"),
                  solver=Phreeqc().GetVersionString(), rows={"inputs": 24, "results": 24, "states": 48,
                  "phases": 432, "species": 768}, scaled_replays=48, eq_assemblages=assemblages,
                  checks=checks, sha256={p.name: sha(p) for p in paths})
    (HERE / "checks.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"PASS: {len(checks)} checks, 24 inputs, 48 states, 48 scaled replays, {dict(assemblages)}")


if __name__ == "__main__":
    main()
