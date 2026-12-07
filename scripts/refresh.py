#!/usr/bin/env python3
"""Refreshes or checks every data file the atlas reads, in one go.

    python3 scripts/refresh.py                 download every source, rebuild every file, check each one
    python3 scripts/refresh.py --check         only check the files that are already there (no network)
    python3 scripts/refresh.py trade regions   only the named data sets (names are listed in STEPS below)

This is the one place that knows which data sets exist. The GitHub workflow runs it, so a new data set needs
one new line in STEPS and nothing else. Each build script can also be run on its own; all of them accept --check
and exit with code 1 when their file looks wrong, which stops the site from being published with bad data.
"""
import os                                                         # standard library: environment variables (to detect GitHub Actions)
import subprocess                                                 # standard library: run() starts another program and waits for it
import sys                                                        # standard library: command-line arguments, the Python in use, the exit code
from pathlib import Path                                          # standard library: file paths as objects

HERE = Path(__file__).resolve().parent                            # the scripts/ folder this file sits in

STEPS = [                                                         # (name, script, what it writes), in the order they must run
    ("data", "build_data.py", "data/countries.json: population, GDP, growth, buying power and the facts in each profile"),
    ("indicators", "build_indicators.py", "data/indicators.json: the health, people, development and environment series in the More menu"),
    ("regions", "build_regions.py", "data/regions/: figures for the regions inside 42 countries"),
    ("trade", "build_trade.py", "data/trade.json: each country's largest trading partners"),
    ("timezones", "build_timezones.py", "data/timezones.json: the time zones each country keeps"),
    ("estimates", "build_estimates.py", "data/estimates.json: hand-entered GDP ranges, copied from sources/estimates.json"),
]


def main():                                                       # defined here: run the chosen steps and report
    args = sys.argv[1:]                                           # everything typed after the script's name
    only_check = "--check" in args                                # True when no downloading is wanted
    wanted = [a for a in args if not a.startswith("--")]          # list comprehension: the data set names, if any were given
    known = [name for name, _, _ in STEPS]                        # every valid name
    for name in wanted:                                           # catch typing mistakes early
        if name not in known:                                     # an unknown data set
            sys.exit(f"unknown data set '{name}'; choose from: {', '.join(known)}")  # sys.exit with text prints it and stops
    grouped = os.environ.get("GITHUB_ACTIONS") == "true"          # GitHub folds log lines between ::group:: and ::endgroup::
    failed = []                                                   # names of the steps whose check did not pass
    for name, script, writes in STEPS:                            # one data set at a time, in order
        if wanted and name not in wanted:                         # skip the ones that were not asked for
            continue                                              # on to the next step
        print(f"::group::{name}" if grouped else f"\n== {name}: {writes}", flush=True)  # a heading; flush so it appears before the child's output
        command = [sys.executable, str(HERE / script)]            # the same Python that runs this file, then the script
        if only_check:                                            # pass the flag on
            command.append("--check")                             # list.append adds one item
        done = subprocess.run(command)                            # run it; its output goes straight to the screen
        if grouped:                                               # close the fold in the GitHub log
            print("::endgroup::", flush=True)                     # must match the ::group:: above
        if done.returncode != 0:                                  # the script reported a problem
            failed.append(name)                                   # remember which one
    if failed:                                                    # at least one file is not fit to publish
        sys.exit(f"FAILED: {', '.join(failed)}")                  # a non-zero exit stops the workflow
    print("\nevery data set passes its checks")                   # built-in print: the good news


if __name__ == "__main__":                                        # only when run as a script, not when imported
    main()                                                        # do the work
