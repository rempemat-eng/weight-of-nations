#!/usr/bin/env python3
"""Check data/estimates.json, the hand-entered estimates for economies without official GDP.

The file cannot be refreshed automatically (its sources are reports and papers),
so this script only guards against mistakes when it is edited by hand.

    python3 scripts/check_estimates.py
"""
import json                                                                  # standard library: read the JSON files
import pathlib                                                               # standard library: file paths
import sys                                                                   # standard library: exit with an error code

ROOT = pathlib.Path(__file__).resolve().parent.parent                        # the repository folder (this file sits in scripts/)


def main():                                                                  # defined here: run every check
    est = json.loads((ROOT / "data" / "estimates.json").read_text())         # json.loads parses the estimates file
    data = json.loads((ROOT / "data" / "countries.json").read_text())        # the main data file, for country codes and years
    world, places = data[0], {c["iso"]: c for c in data[1:]}                 # first record is the world; index the rest by code
    first, last = world["years"]                                             # the first and last year on the atlas's slider
    problems = []                                                            # every failed check is collected here
    for iso, e in est["countries"].items():                                  # dict.items yields each country code with its entry
        if iso not in places:                                                # the code must be one the atlas knows
            problems.append(f"{iso}: not a country in countries.json")       # list.append adds the message
            continue                                                         # nothing more can be checked for it
        low, high = e["gdp"]                                                 # the two ends of the range, in millions of dollars
        if not 0 < low <= high:                                              # both positive and in order
            problems.append(f"{iso}: range {low} to {high} is not ordered")  # record the problem
        if high > 6 * low:                                                   # a range wider than sixfold says nothing useful
            problems.append(f"{iso}: range is wider than sixfold")           # record the problem
        if not last - 5 <= e["year"] <= last:                                # the estimate must be recent enough to show
            problems.append(f"{iso}: year {e['year']} is outside {last - 5} to {last}")
        people = places[iso]["pop"][e["year"] - first]                       # population in the estimate's year
        if not people:                                                       # needed to work out income per person
            problems.append(f"{iso}: no population for {e['year']}")         # record the problem
        elif not (100 < low * 1e6 / people and high * 1e6 / people < 100000):  # income per person must be plausible
            problems.append(f"{iso}: implausible income per person")         # record the problem
        if len(e["sources"]) < 2:                                            # a range needs at least two sources
            problems.append(f"{iso}: fewer than two sources")                # record the problem
        for s in e["sources"]:                                               # every source needs a name, a finding and a link
            if not (s.get("who") and s.get("what") and str(s.get("url", "")).startswith("https://")):
                problems.append(f"{iso}: incomplete source {s.get('who')}")  # record the problem
        if not e.get("why"):                                                 # the explanation of the uncertainty is required
            problems.append(f"{iso}: no explanation of the uncertainty")     # record the problem
    if problems:                                                             # anything wrong stops the workflow
        print("\n".join(problems))                                           # str.join puts one problem per line
        sys.exit(1)                                                          # a non-zero exit code marks the step as failed
    print(f"data/estimates.json passes every check ({len(est['countries'])} countries)")


if __name__ == "__main__":                                                   # true only when the file is run as a script
    main()                                                                   # do the work
