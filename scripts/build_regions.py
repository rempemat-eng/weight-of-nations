#!/usr/bin/env python3
"""Refreshes the regional files (states, provinces, Länder) behind The Weight of Nations.

    python3 scripts/build_regions.py           download fresh figures, rebuild data/regions/, then check the result
    python3 scripts/build_regions.py --check   only check the files that are already in data/regions/

It needs nothing beyond the Python standard library. Source: OECD Regional Database (SDMX API), large regions
("territorial level 2"): population, GDP, life expectancy, unemployment, education and household income.
The region outlines in sources/regions/shapes/ are derived from Natural Earth (public domain); how each
OECD region was linked to them is recorded in sources/regions/index.json and described in the README.
If the OECD cannot be reached, the files already in data/regions/ stay in place.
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
SRC = ROOT / "sources" / "regions"                                # the hand-checked index and the outline files
OUT = ROOT / "data" / "regions"                                   # the folder the web page reads
TODAY = datetime.date.today()                                     # date.today() is the build machine's current date
API = "https://sdmx.oecd.org/public/rest/data/OECD.CFE.EDS,"      # every OECD regional table starts with this address
FIRST_YEAR = 1995                                                 # regional accounts rarely go back further

# Each entry: short key -> (table, filter key). The key lists one value per dimension, in the table's own order;
# an empty slot means "all values"; "+" joins alternatives. TL2 are large regions, CTRY whole countries.
TABLES = {                                                        # the five downloads
    "gdp": ("DSD_REG_ECO@DF_GDP,2.4", "A.TL2+CTRY.._Z.GDP+POP._T.V+Q+_Z.USD+USD_PPP+PS"),  # GDP at current and constant prices, and population
    "le": ("DSD_REG_DEMO@DF_LIFE_EXP,2.4", "A.TL2+CTRY.._Z.LFEXP.Y0._T.Y"),               # life expectancy at birth, both sexes, years
    "un": ("DSD_REG_LAB@DF_RATES,2.4", "A.TL2+CTRY.._Z.UNE_RATE.Y15T64._T.PT_LF_SUB"),    # unemployment, per cent of the labour force aged 15 to 64
    "edu": ("DSD_REG_EDU@DF_ATTAIN,2.5", "A.TL2+CTRY.._Z.NEAC_SHARE_EA.Y25T64._T.ISCED11_5T8.MEAN.PT_POP_SEX_AGE"),  # adults 25 to 64 with a tertiary degree, per cent
    "inc": ("DSD_REG_ECO@DF_INC,2.4", "A.TL2+CTRY.._Z.B6N._T.V.USD_PPP_PS"),              # household disposable income per person, US dollars at purchasing power
}                                                                 # the closing bracket ends the literal
FACTS = ("le", "un", "edu", "inc")                                # the tables from which only the latest value is kept


def fetch(table, key, start):                                     # defined here: download one filtered table as rows
    url = f"{API}{table}/{key}?startPeriod={start}&dimensionAtObservation=AllDimensions"  # f-string: builds the request address
    cmd = ["curl", "-sS", "-f", "-L", "--max-time", "600", "--retry", "2",                # -f makes curl fail on an error page; --retry tries again twice
           "-H", "Accept: application/vnd.sdmx.data+csv; charset=utf-8", url]             # ask the API for comma-separated text
    done = subprocess.run(cmd, capture_output=True, check=True)   # subprocess.run: raises CalledProcessError if curl reports failure
    text = done.stdout.decode("utf-8")                            # bytes.decode: the reply as text
    rows = list(csv.DictReader(io.StringIO(text)))                # csv.DictReader: each row becomes a dict keyed by the header line
    if not rows or "OBS_VALUE" not in rows[0]:                    # an empty or malformed reply must not pass for data
        raise ValueError(f"unexpected reply for {table}")         # stop this refresh; the old files stay
    return rows                                                   # hand the rows back


def num(text):                                                    # defined here: text to number, or None when the cell is empty
    try:                                                          # float() raises ValueError on "" or "NaN"-like junk
        v = float(text)                                           # built-in float: parse the number
    except (TypeError, ValueError):                               # empty cells and missing columns end up here
        return None                                               # no value
    return v if v == v else None                                  # NaN is the only number unequal to itself; treat it as missing


def tidy(v, digits):                                              # defined here: round, and store whole numbers without ".0"
    if v is None:                                                 # nothing to round
        return None                                               # keep the gap
    r = round(v, digits)                                          # built-in round
    return int(r) if r == int(r) else r                           # int for whole values keeps the files small


def build():                                                      # defined here: download everything and write data/regions/
    index = json.loads((SRC / "index.json").read_text())          # which regions exist and which OECD codes feed each of them
    raw = {k: fetch(t, key, FIRST_YEAR if k == "gdp" else TODAY.year - 12) for k, (t, key) in TABLES.items()}  # dict comprehension: one download per table

    series = defaultdict(lambda: defaultdict(dict))               # code -> measure -> year -> value
    for r in raw["gdp"]:                                          # one observation per row
        v, year = num(r["OBS_VALUE"]), int(r["TIME_PERIOD"])      # the value and its year
        if v is None or year > TODAY.year:                        # skip gaps and population projections
            continue                                              # next row
        what = (r["MEASURE"], r["PRICES"], r["UNIT_MEASURE"])     # tuple: which of the series this row belongs to
        name = {("POP", "_Z", "PS"): "pop", ("GDP", "V", "USD"): "gdp", ("GDP", "Q", "USD_PPP"): "real"}.get(what)  # dict.get: None for series we do not use
        if name:                                                  # only the three series above are kept
            series[r["REF_AREA"]][name][year] = v                 # file the value under its code, series and year
    latest = defaultdict(dict)                                    # code -> fact -> (value, year)
    for k in FACTS:                                               # the four "latest value" tables
        for r in raw[k]:                                          # one observation per row
            v, year = num(r["OBS_VALUE"]), int(r["TIME_PERIOD"])  # the value and its year
            if v is None or year > TODAY.year:                    # skip gaps and anything dated in the future
                continue                                          # next row
            if k not in latest[r["REF_AREA"]] or year > latest[r["REF_AREA"]][k][1]:  # keep the most recent year only
                latest[r["REF_AREA"]][k] = (v, year)              # store value and year together

    OUT.mkdir(parents=True, exist_ok=True)                        # Path.mkdir: create data/regions/ if it is missing
    summary = {}                                                  # the small index the page loads at start
    for iso, meta in index.items():                               # one country at a time
        codes = [c for reg in meta["regions"] for c in reg["tl2"]]                    # every OECD code used by this country
        years = sorted({y for c in codes for y in series[c]["gdp"]})                  # set comprehension: years in which any region reports GDP
        years = [y for y in years if sum(y in series[c]["gdp"] for c in codes) >= len(codes) / 2]  # keep years covered by at least half the regions
        if not years:                                             # a country without usable years is left out
            print(f"  {iso}: no regional GDP, skipped")           # say so in the build log
            continue                                              # next country
        span = list(range(years[0], years[-1] + 1))               # built-in range: every year from first to last, gaps included
        regions = []                                              # this country's finished regions
        for reg in meta["regions"]:                               # one region at a time
            def total(name, y):                                   # defined here: add up the codes behind a region for one year
                vals = [series[c][name].get(y) for c in reg["tl2"]]                   # one value per code, None where missing
                return None if any(v is None for v in vals) else sum(vals)            # a gap in any part leaves the whole undefined
            item = {"id": reg["id"], "name": reg["name"],                             # identity
                    "pop": [tidy(total("pop", y), 0) for y in span],                  # people
                    "gdp": [tidy(total("gdp", y), 1) for y in span],                  # GDP, millions of current US dollars
                    "real": [tidy(total("real", y), 1) for y in span]}                # GDP at constant prices, for growth rates
            if len(reg["tl2"]) == 1:                              # rates cannot be added up, so merged regions carry no extra facts
                for k in FACTS:                                   # each of the four facts
                    if k in latest[reg["tl2"][0]]:                # present for this region?
                        v, y = latest[reg["tl2"][0]][k]           # unpack value and year
                        item[k] = [tidy(v, 0 if k == "inc" else 1), y]                # income in whole dollars, the rest to one decimal
            regions.append(item)                                  # keep the region
        nat = {"pop": [tidy(series[iso]["pop"].get(y), 0) for y in span],             # the OECD's own national figures, same table
               "gdp": [tidy(series[iso]["gdp"].get(y), 1) for y in span],             # used to show how much of the country the regions cover
               "real": [tidy(series[iso]["real"].get(y), 1) for y in span]}           # national GDP at constant prices
        for k in FACTS:                                           # national comparison values for the four facts
            if k in latest[iso]:                                  # present for this country?
                nat[k] = [tidy(latest[iso][k][0], 0 if k == "inc" else 1), latest[iso][k][1]]
        doc = {"iso": iso, "level": meta["level"], "years": span, "nat": nat, "regions": regions,  # everything the page needs for one country
               "source": "OECD Regional Database", "built": TODAY.isoformat(),
               "topo": json.loads((SRC / "shapes" / f"{iso}.json").read_text())}      # the outlines travel in the same file
        if meta.get("hide_cover"):                                # the OECD national figure is not a usable yardstick here
            doc["hide_cover"] = True                              # the page then leaves out the "regions add up to" line
        if "note" in meta:                                        # a caveat recorded in the index
            doc["note"] = meta["note"]                            # show it with the regions
        (OUT / f"{iso}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))  # compact JSON
        summary[iso] = {"n": len(regions), "level": meta["level"], "first": span[0], "last": span[-1]}
    (OUT / "index.json").write_text(json.dumps({"built": TODAY.isoformat(), "countries": summary}, ensure_ascii=False, separators=(",", ":")))
    print(f"  wrote {len(summary)} countries to {OUT.relative_to(ROOT)}/")


def check():                                                      # defined here: refuse files that look wrong
    problems = []                                                 # every complaint is collected, then reported together
    index = json.loads((SRC / "index.json").read_text())          # the hand-checked list of regions
    summary = json.loads((OUT / "index.json").read_text())["countries"]               # what the last build wrote
    if len(summary) < 35:                                         # 42 countries are expected; a big drop means a broken download
        problems.append(f"only {len(summary)} countries have regional files")
    for iso, info in summary.items():                             # one country at a time
        doc = json.loads((OUT / f"{iso}.json").read_text())       # its data file
        ids = [r["id"] for r in doc["regions"]]                   # the regions it carries
        shapes = sorted(g["properties"]["id"] for g in doc["topo"]["objects"]["regions"]["geometries"])  # the regions that have an outline
        if sorted(ids) != shapes:                                 # every region needs an outline and the other way round
            problems.append(f"{iso}: regions and outlines differ")
        if sorted(ids) != sorted(r["id"] for r in index[iso]["regions"]):             # nothing may go missing from the index
            problems.append(f"{iso}: regions differ from the index")
        j = len(doc["years"]) - 1                                 # position of the latest year
        pops = [r["pop"][j] for r in doc["regions"]]              # regional populations in the latest year
        gdps = [r["gdp"][j] for r in doc["regions"]]              # regional GDP in the latest year
        if sum(v is None for v in gdps) > len(gdps) / 2:          # most regions must report in the latest year
            problems.append(f"{iso}: latest year {doc['years'][j]} is mostly empty")
        for name, vals, lo in (("population", pops, min(0.97, index[iso].get("min_cover", 1))), ("GDP", gdps, index[iso].get("min_cover", 0.93))):  # regions should add up to roughly the national figure; the index records the known exceptions
            nat = doc["nat"]["pop" if name == "population" else "gdp"][j]             # the national figure from the same table
            if nat and all(v is not None for v in vals) and not lo <= sum(vals) / nat <= 1.03:
                problems.append(f"{iso}: regional {name} adds up to {sum(vals) / nat:.3f} of the national figure")
        for r in doc["regions"]:                                  # per-region sanity
            if not any(v for v in r["pop"]) or not any(v for v in r["gdp"]):          # a region with no figures at all
                problems.append(f"{iso} {r['name']}: no figures")
                continue                                          # nothing more to test for it
            pairs = [(g, p) for g, p in zip(r["gdp"], r["pop"]) if g and p]           # years with both figures
            if pairs and not 150 < pairs[-1][0] * 1e6 / pairs[-1][1] < 600000:        # GDP per person outside any plausible range means a unit slip
                problems.append(f"{iso} {r['name']}: GDP per person {pairs[-1][0] * 1e6 / pairs[-1][1]:,.0f}")
    for p in problems:                                            # report everything found
        print("  PROBLEM:", p)                                    # one line each
    if not problems:                                              # nothing found
        print(f"  data/regions passes every check ({len(summary)} countries)")
    return not problems                                           # True when clean


if __name__ == "__main__":                                        # only when run as a script, not when imported
    if "--check" not in sys.argv:                                 # a normal run refreshes first
        try:                                                      # any download or parsing error must leave the old files in place
            build()                                               # fetch and write
        except (subprocess.CalledProcessError, ValueError, KeyError) as err:          # curl failed, or the reply was not what we expect
            print(f"  regional refresh skipped, old files kept: {err}")
    sys.exit(0 if check() else 1)                                 # exit code 1 makes the workflow stop before publishing bad files
