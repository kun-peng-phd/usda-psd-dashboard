#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""USDA PSD 网站内部 API 客户端（无需 key）。

用法:
  python psd_api.py next-release
  python psd_api.py query --commodities 2222000 --attrs 176,28 --countries US,BR --years 2023,2024,2025
  python psd_api.py spot-check <psd_alldata.csv> [--n 5] [--seed 42]

RunQuery 负载格式由网站前端逆向确认（2026-11）：commodities/attributes/marketYears
必须是数组，且必须带齐全部布尔开关字段，否则服务端 500。
"""
import argparse, csv, json, random, sys, urllib.request

BASE = "https://apps.fas.usda.gov/PSDOnlineApi/api"

CRITERIA_DEFAULTS = {
    "queryId": 0, "commodityGroupCode": None,
    "chkCommoditySummary": False, "chkAttribSummary": False,
    "chkCountrySummary": False, "commoditySummaryText": "",
    "attribSummaryText": "", "countrySummaryText": "",
    "optionColumn": "year", "chkTopCountry": False, "topCountryCount": "",
    "chkfileFormat": False, "chkPrevMonth": False, "chkMonthChange": False,
    "chkCodes": False, "chkYearChange": False, "queryName": "",
    "sortOrder": "Commodity/Attribute/Country", "topCountryState": False,
}


def _post(path, payload, timeout=60):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _get(path, timeout=30):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode())


def next_release():
    return _get("/downloadableData/GetNextRelease").strip()


def run_query(commodities, attrs, countries, years):
    payload = dict(CRITERIA_DEFAULTS)
    payload.update({
        "commodities": list(commodities),
        "attributes": [str(a) for a in attrs],
        "countries": list(countries),
        "marketYears": [int(y) for y in years],
    })
    res = _post("/query/RunQuery", payload)
    # 展开成 { (commodity, attribute, country): {market_year: value} }
    out = {}
    cur_comm = cur_attr = None
    for row in res.get("queryResult", []):
        cur_comm = row.get("commodity") or cur_comm
        cur_attr = row.get("attribute") or cur_attr
        country = row.get("country")
        for k, v in row.items():
            if "/" in str(k) and v is not None:
                my = int(str(k).split("/")[0])
                out.setdefault((cur_comm, cur_attr, country), {})[my] = float(v)
    return out


def spot_check(csv_path, n=5, seed=None):
    """随机抽 n 个 (品类,国家,属性,年份)，用网站 API 交叉核验 CSV 值。"""
    rows = []
    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        next(reader)
        for r in reader:
            if len(r) >= 12:
                rows.append(r)
    rng = random.Random(seed)
    sample = rng.sample(rows, min(n, len(rows)))
    # 按品类聚合，逐年查询
    report = {"checked": 0, "mismatches": [], "ok": True}
    # attr id -> name 需要反查；API 返回的是名称。建映射。
    attr_names = {}
    for r in rows:
        attr_names[r[8].strip()] = r[7]
    for r in sample:
        cc, cname, kc, kname, my, aid, aname = r[0], r[1], r[2], r[3], int(r[4]), r[7], r[8].strip()
        csv_val = float(r[11])
        try:
            res = run_query([cc], [aid], [kc], [my])
        except Exception as e:
            report["mismatches"].append({"item": f"{cname}/{kname}/{aname}/{my}",
                                         "error": str(e)})
            report["ok"] = False
            continue
        vals = res.get((cname, aname, kname), {})
        api_val = vals.get(my)
        report["checked"] += 1
        if api_val is None or abs(api_val - csv_val) > max(1.0, abs(csv_val) * 0.001):
            report["mismatches"].append({
                "item": f"{cname}/{kname}/{aname}/{my}",
                "csv": csv_val, "api": api_val})
            report["ok"] = False
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("next-release")
    q = sub.add_parser("query")
    q.add_argument("--commodities", required=True)
    q.add_argument("--attrs", required=True)
    q.add_argument("--countries", required=True)
    q.add_argument("--years", required=True)
    s = sub.add_parser("spot-check")
    s.add_argument("csv")
    s.add_argument("--n", type=int, default=5)
    s.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()

    if a.cmd == "next-release":
        print(next_release())
    elif a.cmd == "query":
        res = run_query(a.commodities.split(","), a.attrs.split(","),
                        a.countries.split(","), a.years.split(","))
        print(json.dumps({str(k): v for k, v in res.items()},
                         ensure_ascii=False, indent=1))
    else:
        sys.exit(spot_check(a.csv, a.n, a.seed))


if __name__ == "__main__":
    main()
