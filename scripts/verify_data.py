#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Accuracy verification for the USDA PSD bulk CSV.

Usage: python verify_data.py <psd_alldata.csv> [--prev-rows N]

Checks (FAIL = exit 1):
  1. schema: exact 12-column header
  2. uniqueness: no duplicate (commodity, country, market_year, attribute)
  3. sanity: numeric values, market year within 1900..2100, non-negative
  4. balance identities (sampled, 1% tolerance; fail if >0.5% violate):
     Total Supply = BegStocks + Production + Imports;
     Total Supply = Total Distribution;
     Total Distribution = Exports + DomConsumption + Ending Stocks
  5. anchors: known USDA values guard against structural corruption
  6. volume: row count > 1.5M, and within ±15% of --prev-rows when given

Prints a JSON report.
"""
import csv, json, sys
from collections import defaultdict

EXPECTED_HEADER = ["Commodity_Code", "Commodity_Description", "Country_Code",
                   "Country_Name", "Market_Year", "Calendar_Year", "Month",
                   "Attribute_ID", "Attribute_Description", "Unit_ID",
                   "Unit_Description", "Value"]

# verified against USDA PSD 2026-11 release during skill creation
ANCHORS = [
    # (commodity, country, market_year, attribute_id, expected, label)
    ("2222000", "US", 2013, "176", 2504.0, "美国大豆2013/14期末库存(千吨)"),
    ("2222000", "US", 2018, "176", 25176.0, "美国大豆2018/19期末库存(千吨)"),
    ("2222000", "US", 2024, "028", 119047.0, "美国大豆2024/25产量(千吨)"),
    ("0410000", "CH", 2024, "028", 140099.0, "中国小麦2024/25产量(千吨)"),
]


def close(a, b, rel=0.01, absol=2.0):
    return abs(a - b) <= max(absol, abs(b) * rel)


def main():
    csv_path = sys.argv[1]
    prev_rows = None
    if "--prev-rows" in sys.argv:
        prev_rows = int(sys.argv[sys.argv.index("--prev-rows") + 1])

    report = {"file": csv_path, "checks": [], "ok": True}

    def check(name, ok, detail=""):
        report["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            report["ok"] = False

    keys = set()
    dup = 0
    bad_rows = 0
    n = 0
    # (comm,country,year) -> {attr: value} for identity checks
    bal = defaultdict(dict)
    anchors_found = {}

    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader)
        check("schema", header == EXPECTED_HEADER,
              "header ok" if header == EXPECTED_HEADER else f"header={header}")
        for row in reader:
            if len(row) < 12:
                bad_rows += 1
                continue
            cc, kc, my, cy, mo, aid, val = row[0], row[2], row[4], row[5], row[6], row[7], row[11]
            try:
                v, y = float(val), int(my)
                if y < 1900 or y > 2100 or v < 0:
                    bad_rows += 1
            except ValueError:
                bad_rows += 1
                continue
            k = (cc, kc, my, aid)
            if k in keys:
                dup += 1
            else:
                keys.add(k)
            n += 1
            if aid in ("020", "028", "057", "086", "088", "125", "176", "178"):
                bal[(cc, kc, y)][aid] = v
            for i, (ac, ak, ay, aa, ev, label) in enumerate(ANCHORS):
                if (cc, kc, y, aid) == (ac, ak, ay, aa):
                    anchors_found[i] = (v, label, ev)

    check("uniqueness", dup == 0, f"duplicates={dup}")
    check("row-sanity", bad_rows <= n * 0.001, f"badRows={bad_rows} of {n}")
    check("volume", n > 1_500_000, f"rows={n}")
    if prev_rows:
        dev = abs(n - prev_rows) / prev_rows
        check("volume-vs-previous", dev <= 0.15,
              f"rows={n} prev={prev_rows} dev={dev:.2%}")

    # balance identities
    viol_s = viol_d = viol_c = checked = 0
    examples = []
    for (cc, kc, y), d in bal.items():
        if all(a in d for a in ("020", "028", "057", "086")):
            checked += 1
            if not close(d["020"] + d["028"] + d["057"], d["086"]):
                viol_s += 1
                if len(examples) < 3:
                    examples.append(f"supply {cc}/{kc}/{y}")
        if "086" in d and "178" in d:
            checked += 1
            if not close(d["086"], d["178"]):
                viol_d += 1
                if len(examples) < 3:
                    examples.append(f"sup=dist {cc}/{kc}/{y}")
        if all(a in d for a in ("088", "125", "176", "178")):
            checked += 1
            if not close(d["088"] + d["125"] + d["176"], d["178"]):
                viol_c += 1
                if len(examples) < 3:
                    examples.append(f"distComp {cc}/{kc}/{y}")
    total_viol = viol_s + viol_d + viol_c
    check("balance-identities",
          checked > 0 and total_viol <= checked * 0.005,
          f"checked={checked} supplyViol={viol_s} supDistViol={viol_d} distCompViol={viol_c} {';'.join(examples)}")

    # anchors
    missing = [(i, *ANCHORS[i][5:]) for i in range(len(ANCHORS)) if i not in anchors_found]
    wrong = [(label, v, ev) for i, (v, label, ev) in anchors_found.items()
             if not close(v, ev, rel=0.02, absol=1.0)]
    check("anchors", not missing and not wrong,
          f"matched={len(anchors_found)}/{len(ANCHORS)} missing={len(missing)} wrong={wrong}")

    print(json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
