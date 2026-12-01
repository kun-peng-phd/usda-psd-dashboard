#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download USDA PSD bulk CSV with resume + change detection.

Usage: python fetch_psd.py --dest <dir> [--state <state.json>]

Prints a JSON result: {"changed": true|false, ...}. Exit 0 always on success;
when unchanged, the existing CSV is kept and "changed" is false so callers can
skip rebuild/publish.
"""
import argparse, hashlib, json, os, subprocess, sys, time, zipfile

URL = "https://apps.fas.usda.gov/psdonline/downloads/psd_alldata_csv.zip"
CSV_NAME = "psd_alldata.csv"


def shasum(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(chunk), b""):
            h.update(blk)
    return h.hexdigest()


def head_meta():
    r = subprocess.run(
        ["curl", "-s", "-m", "30", "-I", URL], capture_output=True, text=True
    )
    meta = {}
    for line in r.stdout.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    return meta


def download(dest_zip):
    # resume until complete; curl -C - continues a partial file
    for attempt in range(6):
        r = subprocess.run(
            ["curl", "-s", "-m", "280", "-C", "-", "-o", dest_zip, URL],
            capture_output=True, text=True,
        )
        if r.returncode == 0 and zipfile.is_zipfile(dest_zip):
            return True
        time.sleep(5 * (attempt + 1))
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True, help="directory for zip + csv")
    ap.add_argument("--state", default=None, help="state json path")
    a = ap.parse_args()
    os.makedirs(a.dest, exist_ok=True)
    state_path = a.state or os.path.join(a.dest, "psd_state.json")
    state = {}
    if os.path.exists(state_path):
        state = json.load(open(state_path, encoding="utf-8"))

    dest_zip = os.path.join(a.dest, "psd_alldata_csv.zip")
    dest_csv = os.path.join(a.dest, CSV_NAME)

    remote = head_meta()
    etag = remote.get("etag", "")
    lastmod = remote.get("last-modified", "")

    if (state.get("etag") and state.get("etag") == etag
            and os.path.exists(dest_csv)):
        print(json.dumps({"changed": False, "etag": etag,
                          "lastModified": lastmod,
                          "csv": dest_csv}, ensure_ascii=False))
        return

    if not download(dest_zip):
        print(json.dumps({"error": "download failed after retries"}))
        sys.exit(1)

    with zipfile.ZipFile(dest_zip) as z:
        z.extractall(a.dest)
    if not os.path.exists(dest_csv):
        # archive may name the csv differently
        for f in os.listdir(a.dest):
            if f.lower().endswith(".csv"):
                os.replace(os.path.join(a.dest, f), dest_csv)
                break

    rows = sum(1 for _ in open(dest_csv, "rb")) - 1
    state.update({
        "etag": etag, "lastModified": lastmod,
        "sha256": shasum(dest_csv), "rows": rows,
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
    })
    json.dump(state, open(state_path, "w", encoding="utf-8"), indent=1)
    print(json.dumps({"changed": True, "etag": etag, "lastModified": lastmod,
                      "rows": rows, "csv": dest_csv,
                      "state": state_path}, ensure_ascii=False))


if __name__ == "__main__":
    main()
