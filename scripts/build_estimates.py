#!/usr/bin/env python3
"""Builds data/estimates.json from sources/estimates.json: GDP ranges for economies without official figures.

    python3 scripts/build_estimates.py           check the hand-kept file, then write the copy the web page reads
    python3 scripts/build_estimates.py --check   only check the file that is already in data/

It needs nothing beyond the Python standard library and downloads nothing. The figures come from reports and
papers (the Bank of Korea, the UN, ECLAC, the World Bank and others), so they are typed into sources/estimates.json
by hand, about once a year. This script guards against slips when that file is edited: a range in the wrong order,
a missing source, a year the atlas cannot show.
"""
import json                                                       # standard library: turns JSON text into Python objects and back
import sys                                                        # standard library: command-line arguments and the exit code
from pathlib import Path                                          # standard library: file paths as objects with read_text() and write_text()

ROOT = Path(__file__).resolve().parent.parent                     # __file__ is this script; .parent twice climbs out of scripts/
SRC = ROOT / "sources" / "estimates.json"                         # the file a person edits
OUT = ROOT / "data" / "estimates.json"                            # the file the web page reads
MAIN = ROOT / "data" / "countries.json"                           # the main data file, for country codes, years and population
WIDEST = 6                                                        # a range wider than sixfold says nothing useful
OLDEST = 5                                                        # the atlas carries a figure forward at most this many years


def problems_in(countries):                                       # defined here: every fault found in a set of estimates
    data = json.loads(MAIN.read_text())                           # json.loads parses the main data file
    world, places = data[0], {c["iso"]: c for c in data[1:]}      # first record is the world; dict comprehension indexes the rest by code
    first, last = world["years"]                                  # the first and last year on the atlas's slider
    found = []                                                    # complaints are collected, then reported together
    for iso, e in countries.items():                              # dict.items yields each country code with its entry
        if iso not in places:                                     # the code must be one the atlas knows
            found.append(f"{iso}: not a country in countries.json")  # list.append adds the message
            continue                                              # nothing more can be tested for it
        low, high = e["gdp"]                                      # the two ends of the range, in millions of dollars
        if not 0 < low <= high:                                   # both positive, and in order
            found.append(f"{iso}: range {low} to {high} is not ordered")
        if high > WIDEST * low:                                   # too wide to be worth showing
            found.append(f"{iso}: range is wider than {WIDEST}-fold")
        if not last - OLDEST <= e["year"] <= last:                # recent enough for the atlas to show
            found.append(f"{iso}: year {e['year']} is outside {last - OLDEST} to {last}")
            continue                                              # the population lookup below needs a valid year
        people = places[iso]["pop"][e["year"] - first]            # population in the estimate's year
        if not people:                                            # needed to work out income per person
            found.append(f"{iso}: no population for {e['year']}")
        elif not (100 < low * 1e6 / people and high * 1e6 / people < 100000):  # income per person must be plausible
            found.append(f"{iso}: implausible income per person")
        if len(e["sources"]) < 2:                                 # a range needs at least two sources
            found.append(f"{iso}: fewer than two sources")
        for s in e["sources"]:                                    # every source needs a name, a finding and a link
            complete = s.get("who") and s.get("what")             # both pieces of text are present
            linked = str(s.get("url", "")).startswith("https://")  # str.startswith tests the beginning of the link
            if not (complete and linked):                         # anything missing
                found.append(f"{iso}: incomplete source {s.get('who')}")
        if not e.get("why"):                                      # the explanation of the uncertainty is required
            found.append(f"{iso}: no explanation of the uncertainty")
    return found                                                  # an empty list means all is well


def build():                                                      # defined here: check the hand-kept file and publish it
    doc = json.loads(SRC.read_text())                             # the file a person edited
    found = problems_in(doc["countries"])                         # test it before anything is written
    if found:                                                     # a faulty file must not replace a good one
        raise ValueError("; ".join(found))                        # str.join puts the complaints into one message
    out = {"built": doc["reviewed"], "countries": doc["countries"]}  # the page needs only the review date and the entries
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))  # compact, and keep accented letters readable
    print(f"  wrote {len(out['countries'])} countries to {OUT.relative_to(ROOT)}")


def check():                                                      # defined here: refuse a published file that looks wrong
    doc = json.loads(OUT.read_text())                             # the file as written
    found = problems_in(doc["countries"])                         # the same tests as before publishing
    source = json.loads(SRC.read_text())                          # the hand-kept file
    if doc["countries"] != source["countries"]:                   # the two must say the same thing
        found.append("data/estimates.json differs from sources/estimates.json; run scripts/build_estimates.py")
    for p in found:                                               # report everything found
        print("  PROBLEM:", p)                                    # one line each
    if not found:                                                 # nothing found
        print(f"  data/estimates.json passes every check ({len(doc['countries'])} countries, reviewed {doc['built']})")
    return not found                                              # True when clean


if __name__ == "__main__":                                        # only when run as a script, not when imported
    if "--check" not in sys.argv:                                 # a normal run publishes first
        try:                                                      # a fault must leave the published file in place
            build()                                               # check the source and write the copy
        except (ValueError, KeyError) as err:                     # the hand-kept file has a problem
            print(f"  estimates not rebuilt, old file kept: {err}")
            sys.exit(1)                                           # stop here: a person has to fix the file
    sys.exit(0 if check() else 1)                                 # exit code 1 makes the workflow stop before publishing a bad file
