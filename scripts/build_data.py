#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build dashboard data files from the USDA PSD bulk CSV.

Usage: python build_data.py <psd_alldata.csv> <out_data_dir>

Writes <out_data_dir>/_index.js and one <commodity>.js per commodity
(window.PSD_DATA), including a double-count-safe 'WORLD' aggregate.
"""
import csv, json, os, sys
from collections import defaultdict

NON_SUMMABLE = {"184", "181", "194", "024"}  # Yield, Extraction Rate, SME, Ratio

# successor chains: for a given year keep the FIRST member that has data, drop
# the rest (EU aggregates, Yugoslavia/USSR/Czechoslovakia successor states)
SUCCESSOR_CHAINS = [
    ["E4", "E3", "E2"],
    ["RB", "SR", "YU", "YO"],
    ["RS", "UR"],
    ["SK", "EZ", "CZ"],
]
# Soviet republics listed separately while USSR still exists (checked: only BY overlaps)
SSR_CODES = {"BY"}

GROUPS = {
    "谷物": ["0410000", "0440000", "0422110", "0430000", "0459200", "0459100", "0452000", "0451000", "0459900"],
    "油籽": ["2222000", "2222001", "2226000", "2224000", "2221000", "2223000", "2231000", "2232000"],
    "蛋白粕": ["0813100", "0813101", "0813600", "0813500", "0813200", "0813300", "0813700", "0813800", "0814200"],
    "植物油": ["4232000", "4232001", "4243000", "4239100", "4236000", "4234000", "4233000", "4242000", "4244000", "4235000"],
    "糖·咖啡·棉花": ["0612000", "0711100", "2631000"],
    "畜牧·乳品": ["0111000", "0113000", "0115000", "0114200", "0011000", "0013000",
                "0230000", "0240000", "0224400", "0223000", "0224200"],
    "果蔬·坚果": ["0574000", "0571120", "0572120", "0572220", "0575100", "0577901", "0577907",
                "0579220", "0579305", "0579309", "0571220", "0577400", "0585100"],
}
COMM_CN = {
    "0410000": "小麦", "0440000": "玉米", "0422110": "大米", "0430000": "大麦", "0459200": "高粱",
    "0459100": "小米", "0452000": "燕麦", "0451000": "黑麦", "0459900": "混合谷物",
    "2222000": "大豆", "2222001": "大豆(本地)", "2226000": "油菜籽", "2224000": "葵花籽",
    "2221000": "花生", "2223000": "棉籽", "2231000": "椰干", "2232000": "棕榈仁",
    "0813100": "豆粕", "0813101": "豆粕(本地)", "0813600": "菜粕", "0813500": "葵粕",
    "0813200": "花生粕", "0813300": "棉籽粕", "0813700": "椰粕", "0813800": "棕榈仁粕", "0814200": "鱼粉",
    "4232000": "豆油", "4232001": "豆油(本地)", "4243000": "棕榈油", "4239100": "菜籽油",
    "4236000": "葵花籽油", "4234000": "花生油", "4233000": "棉籽油", "4242000": "椰子油",
    "4244000": "棕榈仁油", "4235000": "橄榄油",
    "0612000": "糖", "0711100": "咖啡", "2631000": "棉花",
    "0111000": "牛肉", "0113000": "猪肉", "0115000": "鸡肉", "0114200": "肉鸡",
    "0011000": "牛存栏", "0013000": "猪存栏",
    "0230000": "黄油", "0240000": "奶酪", "0224400": "全脂奶粉", "0223000": "液态奶", "0224200": "脱脂奶粉",
    "0574000": "苹果", "0571120": "橙子", "0572120": "柠檬/青柠", "0572220": "葡萄柚",
    "0575100": "鲜食葡萄", "0577901": "核桃", "0577907": "开心果", "0579220": "梨",
    "0579305": "樱桃", "0579309": "桃/油桃", "0571220": "柑橘", "0577400": "杏仁", "0585100": "橙汁",
}
ATTR_CN = {
    "028": "产量", "004": "收获面积", "184": "单产", "020": "期初库存", "057": "进口",
    "086": "总供给", "088": "出口", "125": "国内消费", "176": "期末库存", "178": "总分配",
    "007": "压榨量", "130": "饲料消费", "140": "工业消费", "149": "食用消费",
    "161": "饲用及损耗", "192": "FSI消费", "181": "出粕/出油率", "174": "总使用",
    "113": "贸易年出口", "081": "贸易年进口", "084": "自美国进口(贸易年)",
    "030": "甜菜糖产量", "043": "甘蔗糖产量", "139": "人食消费", "151": "其他消耗",
    "089": "原糖出口", "064": "原糖进口", "099": "精炼糖出口(原糖值)", "074": "精炼糖进口(原糖值)",
}
COUNTRY_CN = {
    "US": "美国", "BR": "巴西", "AR": "阿根廷", "CH": "中国", "IN": "印度", "E4": "欧盟",
    "RS": "俄罗斯", "CA": "加拿大", "AS": "澳大利亚", "UP": "乌克兰", "MX": "墨西哥",
    "ID": "印度尼西亚", "MY": "马来西亚", "TH": "泰国", "VM": "越南", "RP": "菲律宾",
    "JA": "日本", "KS": "韩国", "PK": "巴基斯坦", "BG": "孟加拉国", "TU": "土耳其",
    "EG": "埃及", "NI": "尼日利亚", "SF": "南非", "CI": "智利", "PE": "秘鲁", "CO": "哥伦比亚",
    "PA": "巴拉圭", "UY": "乌拉圭", "BL": "玻利维亚", "KZ": "哈萨克斯坦", "UZ": "乌兹别克斯坦",
    "NZ": "新西兰", "UK": "英国", "NO": "挪威", "SZ": "瑞士", "IC": "冰岛",
    "TW": "中国台湾", "HK": "中国香港", "SN": "新加坡", "SA": "沙特阿拉伯",
    "IR": "伊朗", "IZ": "伊拉克", "IS": "以色列", "ET": "埃塞俄比亚", "KE": "肯尼亚",
    "MO": "摩洛哥", "AG": "阿尔及利亚", "GH": "加纳",
    "FR": "法国", "GM": "德国", "IT": "意大利", "SP": "西班牙", "PL": "波兰",
    "RO": "罗马尼亚", "NL": "荷兰", "BE": "比利时-卢森堡",
}


def world_exclusions(cdict, year):
    have = {kc for kc, yv in cdict.items() if year in yv}
    excl = set()
    for chain in SUCCESSOR_CHAINS:
        for i, code in enumerate(chain):
            if code in have:
                excl.update(chain[i + 1:])
                if code == "UR":
                    excl.update(SSR_CODES)
                break
    return excl


def main():
    csv_path, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    data = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    unit_counter = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    comm_meta, comm_size = {}, defaultdict(int)
    country_names, attr_names = {}, {}
    last_rev = defaultdict(lambda: (0, 0))

    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if len(row) < 12:
                continue
            cc, cname, kc, kname, my, cy, mo, aid, aname, uid, uname, val = row[:12]
            try:
                v, y = float(val), int(my)
            except ValueError:
                continue
            data[cc][aid][kc][y] = v
            comm_meta[cc] = cname
            comm_size[cc] += 1
            country_names[kc] = kname
            attr_names[aid] = aname
            unit_counter[cc][aid][uname] += 1
            stamp = (int(cy), int(mo))
            if stamp > last_rev[cc]:
                last_rev[cc] = stamp

    units = {cc: {aid: max(cnts.items(), key=lambda kv: kv[1])[0]
                  for aid, cnts in unit_counter[cc].items()}
             for cc in unit_counter}
    code_group = {c: g for g, codes in GROUPS.items() for c in codes}
    index = {"commodities": [], "attributes": attr_names, "attrCN": ATTR_CN,
             "countries": country_names, "countryCN": COUNTRY_CN}

    files = 0
    for cc, attrs in data.items():
        out_attrs = {}
        all_countries = set()
        for aid, cdict in attrs.items():
            series = {}
            for kc, yvals in cdict.items():
                series[kc] = [[y, round(yvals[y], 3)] for y in sorted(yvals)]
                all_countries.add(kc)
            if aid not in NON_SUMMABLE and len(cdict) > 5:
                wsum = defaultdict(float)
                for y in {yy for yv in cdict.values() for yy in yv}:
                    excl = world_exclusions(cdict, y)
                    for kc, yvals in cdict.items():
                        if kc not in excl and y in yvals:
                            wsum[y] += yvals[y]
                series["WORLD"] = [[y, round(wsum[y], 3)] for y in sorted(wsum)]
            out_attrs[aid] = series
        if "028" in out_attrs and "004" in out_attrs and "184" in out_attrs:
            prod = dict(out_attrs["028"].get("WORLD", []))
            area = dict(out_attrs["004"].get("WORLD", []))
            wy = [[y, round(prod[y] * 1000 / area[y], 3)] for y in sorted(prod)
                  if y in area and area[y] > 0]
            if wy:
                out_attrs["184"]["WORLD"] = wy
        obj = {
            "code": cc, "name": comm_meta[cc], "nameCN": COMM_CN.get(cc, ""),
            "group": code_group.get(cc, "其他"),
            "units": units[cc],
            "countries": sorted(all_countries, key=lambda k: country_names.get(k, k)),
            "lastRevision": f"{last_rev[cc][0]}-{last_rev[cc][1]:02d}",
            "data": out_attrs,
        }
        with open(os.path.join(out_dir, f"{cc}.js"), "w", encoding="utf-8") as f:
            f.write(f'window.PSD_DATA=window.PSD_DATA||{{}};window.PSD_DATA["{cc}"]=')
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";")
        files += 1
        index["commodities"].append({
            "code": cc, "name": comm_meta[cc], "nameCN": COMM_CN.get(cc, ""),
            "group": code_group.get(cc, "其他"),
            "attrs": sorted(out_attrs.keys(), key=lambda a: int(a)),
            "lastRevision": obj["lastRevision"],
        })

    index["commodities"].sort(key=lambda c: -comm_size.get(c["code"], 0))
    with open(os.path.join(out_dir, "_index.js"), "w", encoding="utf-8") as f:
        f.write("window.PSD_INDEX=")
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print(json.dumps({"commodities": files, "countries": len(country_names),
                      "attributes": len(attr_names), "outDir": out_dir},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
