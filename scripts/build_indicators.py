#!/usr/bin/env python3
"""Refreshes data/indicators.json: the yearly series behind the atlas's "More" menu.

    python3 scripts/build_indicators.py           download fresh figures, rebuild the file, then check it
    python3 scripts/build_indicators.py --check   only check the file that is already there

It needs nothing beyond the Python standard library. Which indicators exist, what they are called, how they are
coloured and where they come from is written down once, in sources/indicators.json; this script downloads the
series named there (World Bank open data, and UNDP for the Human Development Index) and puts figures and
descriptions together in one file for the web page. To add an indicator, add an entry to that file and run this
script: the menu entry, legend, ranking and links follow by themselves. If a source cannot be reached, the
existing file stays in place.
"""
import csv                                                        # standard library: reads comma-separated text row by row
import json                                                       # standard library: turns JSON text into Python objects and back
import sys                                                        # standard library: command-line arguments and the exit code
from pathlib import Path                                          # standard library: file paths as objects with read_text() and write_text()

from build_data import FIRST_YEAR, TODAY, fetch, wb_series        # defined in scripts/build_data.py: 1960, today's date, the curl download, one World Bank series

ROOT = Path(__file__).resolve().parent.parent                     # __file__ is this script; .parent twice climbs out of scripts/
SRC = ROOT / "sources" / "indicators.json"                        # the hand-kept list of indicators
OUT = ROOT / "data" / "indicators.json"                           # the file the web page reads
MAIN = ROOT / "data" / "countries.json"                           # the main data file, for the country codes and the last year
RAMPS = {"m", "p", "b", "g"}                                      # colour ramps that exist in styles.css
SHOWN = ("key", "group", "name", "short", "unit", "dec", "breaks", "ramp", "top", "what", "note", "source", "url")  # the fields the web page needs
MIN_PLACES = 150                                                  # an indicator must cover at least this many countries in recent years
RECENT = 6                                                        # "recent" means within this many years of the last year


def hdi_series():                                                 # defined here: {country code: {year: index}} from UNDP's time-series table
    for report in range(TODAY.year + 1, 2024, -1):                # range() counting down: next year's report first, back to the 2025 report
        url = f"https://hdr.undp.org/sites/default/files/{report}_HDR/HDR{report % 100}_Composite_indices_complete_time_series.csv"  # % 100 keeps the last two digits
        try:                                                      # most candidate years do not exist yet
            text = fetch(url).decode("utf-8-sig", errors="replace")  # bytes.decode() to text; utf-8-sig drops a leading marker if present
        except RuntimeError:                                      # fetch() raises this when curl reports a missing file
            continue                                              # try the previous year's report
        rows = list(csv.DictReader(text.splitlines()))            # DictReader gives one dict per row, keyed by the header line
        if not rows or "iso3" not in rows[0]:                     # not the expected table
            continue                                              # try the previous year's report
        years = [int(k[4:]) for k in rows[0] if k.startswith("hdi_") and k[4:].isdigit()]  # header names like hdi_2023 -> 2023
        table = {}                                                # code -> {year: value}
        for row in rows:                                          # one row per country or group
            code = "WLD" if row["iso3"] == "ZZK.WORLD" else row["iso3"]  # UNDP's own code for the world total
            table[code] = {y: float(row[f"hdi_{y}"]) for y in years if row[f"hdi_{y}"]}  # dict comprehension: skip the empty cells
        return table                                              # the first report that works is the newest
    raise RuntimeError("no UNDP Human Development Report table found")  # every candidate failed


def column(by_year, first, last, places):                         # defined here: {year: value} -> a list starting at 'first', rounded, without trailing gaps
    values = [by_year.get(y) for y in range(first, last + 1)]     # dict.get gives None for a missing year
    values = [None if v is None else round(v, places) for v in values]  # built-in round to the wanted number of decimals
    while values and values[-1] is None:                          # trailing gaps carry no information
        values.pop()                                              # list.pop removes the last item
    return values                                                 # e.g. [None, 71.2, 71.4]


def build():                                                      # defined here: download every series and write data/indicators.json
    spec = json.loads(SRC.read_text(encoding="utf-8"))            # the hand-kept definitions
    data = json.loads(MAIN.read_text(encoding="utf-8"))           # the main data file
    last = data[0]["years"][1]                                    # the last year on the atlas's slider
    known = {c["iso"] for c in data[1:] if not c.get("union")}    # set comprehension: the country codes the atlas knows
    out = []                                                      # one finished entry per indicator
    for ind in spec["indicators"]:                                # in the order they should appear in the menu
        table = hdi_series() if ind.get("undp") else wb_series(ind["wb"])  # {code: {year: value}} from UNDP or the World Bank
        wanted = known - set(ind.get("skip", []))                 # set difference: leave out the countries the definition excludes
        used = {iso: t for iso, t in table.items() if iso in wanted and t}  # keep the atlas's countries that have any figure
        first = max(FIRST_YEAR, min(min(t) for t in used.values()))  # the first year any country has a figure
        places = ind["dec"] + (0 if ind.get("undp") else 1)       # store one more decimal than is shown, so rankings are not decided by rounding
        entry = {k: ind[k] for k in SHOWN if k in ind}            # dict comprehension: copy the descriptive fields
        entry["from"] = first                                     # the year the lists below start at
        entry["world"] = column(table.get("WLD", {}), first, last, places)  # the world average, where the source publishes one
        entry["c"] = {iso: column(used[iso], first, last, places) for iso in sorted(used)}  # one list per country, alphabetically
        out.append(entry)                                         # list.append adds the finished entry
        print(f"  {ind['key']:7} {first}-{first + max(len(v) for v in entry['c'].values()) - 1}  {len(used)} countries")
    doc = {"built": str(TODAY), "years": [FIRST_YEAR, last], "list": out}  # the whole file
    OUT.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # compact, and keep '₂' and '²' readable
    print(f"  wrote {len(out)} indicators to {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1000} kB)")


def check():                                                      # defined here: refuse a file that looks wrong
    doc = json.loads(OUT.read_text(encoding="utf-8"))             # the file as written
    spec = json.loads(SRC.read_text(encoding="utf-8"))            # the hand-kept definitions
    data = json.loads(MAIN.read_text(encoding="utf-8"))           # the main data file
    codes = {c["iso"].lower() for c in data}                      # every code a link could contain, in lower case
    last = doc["years"][1]                                        # the last year on the slider when the file was built
    ranges = {i["key"]: i["range"] for i in spec["indicators"]}   # dict comprehension: the plausible range of each indicator
    problems = []                                                 # complaints are collected, then reported together
    if [i["key"] for i in doc["list"]] != [i["key"] for i in spec["indicators"]]:  # the two files must list the same indicators in the same order
        problems.append("data/indicators.json does not match sources/indicators.json; run scripts/build_indicators.py")
    for ind in doc["list"]:                                       # one indicator at a time
        key = ind["key"]                                          # its short name
        if not (key.isalnum() and key.islower() and key not in codes):  # str.isalnum: letters and digits only; and not a country code
            problems.append(f"{key}: not usable as a key")        # links such as #deu-2024-life would be ambiguous
        if len(ind["breaks"]) != 6 or sorted(ind["breaks"]) != ind["breaks"]:  # six limits, ascending
            problems.append(f"{key}: needs six ascending class limits")
        if ind["ramp"] not in RAMPS:                              # the colours must exist
            problems.append(f"{key}: unknown colour ramp {ind['ramp']}")
        missing = [f for f in ("group", "name", "what", "source", "url", "top") if not ind.get(f)]  # list comprehension: required text that is absent
        if missing:                                               # an empty list is false
            problems.append(f"{key}: missing {', '.join(missing)}")
        low, high = ranges.get(key, (float("-inf"), float("inf")))  # dict.get with a fallback that allows anything
        recent = 0                                                # countries with a figure in the last few years
        for iso, values in ind["c"].items():                      # every country's list
            got = [v for v in values if v is not None]            # its figures without the gaps
            if any(not low <= v <= high for v in got):            # anything outside the plausible range
                problems.append(f"{key}: {iso} has a value outside {low} to {high}")
            newest = ind["from"] + len(values) - 1                # lists have no trailing gaps, so their end is the newest figure
            if got and newest >= last - RECENT:                   # recent enough to count
                recent += 1                                       # one more country covered
        if recent < MIN_PLACES:                                   # a thinly covered indicator would leave the map mostly grey
            problems.append(f"{key}: only {recent} countries have a figure since {last - RECENT}")
    for p in problems:                                            # report everything found
        print("  PROBLEM:", p)                                    # one line each
    if not problems:                                              # nothing found
        print(f"  data/indicators.json passes every check ({len(doc['list'])} indicators, built {doc['built']})")
    return not problems                                           # True when clean


if __name__ == "__main__":                                        # only when run as a script, not when imported
    if "--check" not in sys.argv:                                 # a normal run refreshes first
        try:                                                      # any download or parsing error must leave the old file in place
            build()                                               # fetch and write
        except (RuntimeError, ValueError, KeyError) as err:       # a download failed, or a reply was not what we expect
            print(f"  indicators refresh skipped, old file kept: {err}")
    sys.exit(0 if check() else 1)                                 # exit code 1 makes the workflow stop before publishing a bad file
