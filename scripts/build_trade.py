#!/usr/bin/env python3
"""Refreshes data/trade.json: every country's largest partners in goods trade.

    python3 scripts/build_trade.py           download fresh figures, rebuild data/trade.json, then check it
    python3 scripts/build_trade.py --check   only check the file that is already there

It needs nothing beyond the Python standard library. Source: IMF, International Trade in Goods by partner country
(IMTS, formerly the Direction of Trade Statistics), annual figures in US dollars. Exports are valued free on board,
imports including cost, insurance and freight. Where a country does not report, the IMF estimates its trade from its
partners' records. If the IMF cannot be reached, the existing file stays in place.
"""
import csv                                                        # standard library: reads comma-separated text row by row
import datetime                                                   # standard library: today's date for the build stamp
import io                                                         # standard library: StringIO lets csv read from text held in memory
import json                                                       # standard library: turns JSON text into Python objects and back
import subprocess                                                 # standard library: run() starts another program (here curl) and collects its output
import sys                                                        # standard library: command-line arguments and the exit code
from collections import defaultdict                               # standard library: a dict that creates missing entries on first use
from pathlib import Path                                          # standard library: file paths as objects with read_text() and write_text()

ROOT = Path(__file__).resolve().parent.parent                     # __file__ is this script; .parent twice climbs out of scripts/
OUT = ROOT / "data" / "trade.json"                                # the file the web page reads
TODAY = datetime.date.today()                                     # date.today() is the build machine's current date
URL = ("https://api.imf.org/external/sdmx/2.1/data/IMF.STA,IMTS/"  # the IMF's partner-country trade table
       ".XG_FOB_USD+MG_CIF_USD..A"                                # key: all countries . exports and imports . all partners . annual
       f"?startPeriod={TODAY.year - 3}&detail=dataonly")          # the last few years, without the descriptive columns
FLOW = {"XG_FOB_USD": "x", "MG_CIF_USD": "m"}                     # IMF indicator code -> our short name: x for exports, m for imports
WORLD = "G001"                                                    # the IMF's code for "all partners together"
RECODE = {"KOS": "XKX", "WBG": "PSE"}                             # the two places where the IMF's code differs from the one used in countries.json
TOP = 10                                                          # how many partners to keep in each direction


def build():                                                      # defined here: download the table and write data/trade.json
    cmd = ["curl", "-sS", "-f", "-L", "--max-time", "900", "--retry", "2",              # -f makes curl fail on an error page; --retry tries again twice
           "-H", "Accept: application/vnd.sdmx.data+csv", URL]                          # ask the API for comma-separated text
    text = subprocess.run(cmd, capture_output=True, check=True).stdout.decode("utf-8")  # subprocess.run raises CalledProcessError if curl fails; decode turns bytes into text
    known = {c["iso"] for c in json.loads((ROOT / "data" / "countries.json").read_text())[1:] if not c.get("union")}  # set comprehension: the codes the atlas knows
    flows = defaultdict(lambda: defaultdict(dict))                # (reporter, year) -> flow -> partner -> value
    for r in csv.DictReader(io.StringIO(text)):                   # csv.DictReader: each row becomes a dict keyed by the header line
        try:                                                      # float() raises ValueError on an empty cell
            value = float(r["OBS_VALUE"])                         # built-in float: the trade value in US dollars
            year = int(r["TIME_PERIOD"])                          # built-in int: the year
        except ValueError:                                        # rows without a value or a year
            continue                                              # skip them
        who = RECODE.get(r["COUNTRY"], r["COUNTRY"])              # dict.get: recode the two exceptions, keep everything else
        partner = RECODE.get(r["COUNTERPART_COUNTRY"], r["COUNTERPART_COUNTRY"])        # the same for the partner
        if who not in known or value <= 0:                        # country groups, and empty flows
            continue                                              # skip them
        if partner == WORLD or (partner in known and partner != who):                   # keep the world total and real partner countries
            flows[(who, year)][FLOW[r["INDICATOR"]]][partner] = value                   # file the value

    countries = {}                                                # the finished entries
    for iso in sorted({who for who, _ in flows}):                 # set comprehension: every reporter, alphabetically
        years = sorted((y for who, y in flows if who == iso and y < TODAY.year), reverse=True)  # completed years, newest first
        year = next((y for y in years if WORLD in flows[(iso, y)]["x"] and WORLD in flows[(iso, y)]["m"]), None)  # built-in next: the newest year with both totals
        if year is None:                                          # no usable year
            continue                                              # leave the country out
        entry = {"y": year}                                       # start with the year the figures refer to
        for f in ("x", "m"):                                      # exports, then imports
            table = flows[(iso, year)][f]                         # partner -> value for this flow
            entry[f + "t"] = round(table[WORLD] / 1e6, 1)         # the total in millions of dollars, one decimal
            ranked = sorted(((v, p) for p, v in table.items() if p != WORLD), reverse=True)[:TOP]  # built-in sorted on (value, partner) pairs: largest first
            entry[f] = [[p, round(v / 1e6, 1)] for v, p in ranked]                      # list comprehension: [partner, millions] pairs
        countries[iso] = entry                                    # keep the country
    doc = {"built": TODAY.isoformat(), "source": "IMF, International Trade in Goods by partner country", "countries": countries}
    OUT.write_text(json.dumps(doc, separators=(",", ":")))        # json.dumps with compact separators keeps the file small
    print(f"  wrote {len(countries)} countries to {OUT.relative_to(ROOT)}")


def check():                                                      # defined here: refuse a file that looks wrong
    problems = []                                                 # every complaint is collected, then reported together
    doc = json.loads(OUT.read_text())                             # the file as written
    c = doc["countries"]                                          # country code -> entry
    if len(c) < 180:                                              # about 205 are expected
        problems.append(f"only {len(c)} countries")               # a big drop means a broken download
    newest = max(e["y"] for e in c.values())                      # built-in max over a generator: the latest year in the file
    if newest < TODAY.year - 3:                                   # figures should be at most a few years old
        problems.append(f"newest year is {newest}")               # stale data
    for iso, e in c.items():                                      # one country at a time
        for f in ("x", "m"):                                      # both directions
            if not e[f]:                                          # no partners at all
                problems.append(f"{iso}: no partners for {f}")    # report it
                continue                                          # nothing more to test for this flow
            if sum(v for _, v in e[f]) > e[f + "t"] * 1.02:       # the top partners cannot add up to more than the total
                problems.append(f"{iso}: partners exceed the total for {f}")
            if any(p == iso for p, _ in e[f]):                    # a country cannot be its own partner
                problems.append(f"{iso}: lists itself as a partner")
    for iso, flow, expect in (("MEX", "x", "USA"), ("CAN", "x", "USA"), ("AUS", "x", "CHN"), ("USA", "m", "MEX")):  # well-known relationships that would only change slowly
        if iso in c and c[iso][flow][0][0] != expect and expect not in [p for p, _ in c[iso][flow][:3]]:
            problems.append(f"{iso}: {expect} is no longer among its top three for {flow}; check the download")
    exports = sum(e["xt"] for e in c.values())                    # the world's exports, added up
    imports = sum(e["mt"] for e in c.values())                    # the world's imports, added up
    if not 0.85 < exports / imports < 1.15:                       # one country's export is another's import
        problems.append(f"world exports are {exports / imports:.2f} times world imports")
    for p in problems:                                            # report everything found
        print("  PROBLEM:", p)                                    # one line each
    if not problems:                                              # nothing found
        print(f"  data/trade.json passes every check ({len(c)} countries, newest year {newest})")
    return not problems                                           # True when clean


if __name__ == "__main__":                                        # only when run as a script, not when imported
    if "--check" not in sys.argv:                                 # a normal run refreshes first
        try:                                                      # any download or parsing error must leave the old file in place
            build()                                               # fetch and write
        except (subprocess.CalledProcessError, ValueError, KeyError) as err:            # curl failed, or the reply was not what we expect
            print(f"  trade refresh skipped, old file kept: {err}")
    sys.exit(0 if check() else 1)                                 # exit code 1 makes the workflow stop before publishing a bad file
