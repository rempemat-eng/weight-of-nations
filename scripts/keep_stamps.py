#!/usr/bin/env python3
"""Undo a refresh that changed nothing but its date stamps.

The workflow downloads every source each day. Most days the figures are the
same as yesterday, and only the "built" and "fetched" dates inside the files
differ. Committing that would publish a "new" data set with no new numbers, so
this script compares each refreshed file with the committed one, ignoring the
stamps, and restores the committed files when nothing real has changed. Once
the committed stamp is a month old the new one is let through, which records
that the sources were checked and keeps the repository's schedule active.

    python3 scripts/keep_stamps.py
"""
import datetime                                                              # standard library: dates, to measure the age of the committed stamp
import json                                                                  # standard library: read the JSON data files
import pathlib                                                               # standard library: file paths
import subprocess                                                            # standard library: run git

ROOT = pathlib.Path(__file__).resolve().parent.parent                        # the repository folder (this file sits in scripts/)
STAMPS = {"built", "fetched"}                                                # keys that only say when a file was made
MAX_AGE = 30                                                                 # days after which a fresh stamp is published anyway


def git(*args):                                                              # defined here: run one git command in the repository
    done = subprocess.run(["git", *args],                                    # subprocess.run starts the program and waits for it
                          cwd=ROOT, capture_output=True, text=True)          # in the repository folder, keeping its output as text
    return done.stdout if done.returncode == 0 else None                     # the output, or None when git reports a failure


def bare(value):                                                             # defined here: a copy of parsed JSON without its date stamps
    if isinstance(value, dict):                                              # built-in isinstance: is this a JSON object?
        return {k: bare(v) for k, v in value.items() if k not in STAMPS}     # keep every key except the stamps, cleaning the values too
    if isinstance(value, list):                                              # a JSON array
        return [bare(v) for v in value]                                      # clean each item
    return value                                                             # numbers, strings and nulls pass through unchanged


def real_change(path):                                                       # defined here: does this file differ beyond its stamps?
    before = git("show", "HEAD:" + path)                                     # the committed text of the file
    if before is None or not (ROOT / path).exists():                         # a file that is new, or one that has been deleted
        return True                                                          # either is a real change
    if not path.endswith(".json"):                                           # anything that is not JSON cannot be compared key by key
        return True                                                          # so treat it as changed
    after = (ROOT / path).read_text()                                        # pathlib read_text: the refreshed file
    return bare(json.loads(before)) != bare(json.loads(after))               # json.loads parses both; compare them without stamps


def stamp_age():                                                             # defined here: days since the committed data were built
    text = git("show", "HEAD:data/countries.json")                           # the committed main data file
    built = json.loads(text)[0]["built"]                                     # its first record is the world, which carries the date
    then = datetime.date.fromisoformat(built)                                # date.fromisoformat turns "2026-12-07" into a date
    return (datetime.date.today() - then).days                               # subtracting dates gives a timedelta; .days is its length


def main():                                                                  # defined here: decide whether to keep the refresh
    listing = git("status", "--porcelain", "--", "data") or ""               # one line per changed file under data/
    changed = [line[3:].strip() for line in listing.splitlines()]            # drop git's two status letters and the space after them
    if not changed:                                                          # nothing was rewritten at all
        git("checkout", "--", "sources/cache")                               # drop cache copies that differ only in their download date
        print("keep_stamps: no data file changed")                           # built-in print: say so in the workflow log
        return                                                               # and stop
    real = [p for p in changed if real_change(p)]                            # the files whose figures actually differ
    if real:                                                                 # new numbers have arrived
        print(f"keep_stamps: new figures in {len(real)} file(s): "           # report how many files
              + ", ".join(real[:8]))                                         # and name the first few
        return                                                               # leave everything for the commit step
    age = stamp_age()                                                        # how old the published stamp is
    if age >= MAX_AGE:                                                       # a month without change
        print(f"keep_stamps: figures unchanged for {age} days, "             # report it
              "publishing the new check date")                               # and let the new stamp be committed
        return                                                               # leave everything for the commit step
    git("checkout", "--", "data", "sources/cache")                           # put the committed files back, stamps and all
    print(f"keep_stamps: only the date stamps changed in {len(changed)} "    # report what was undone
          "file(s), keeping the published files")                            # so the log explains the missing commit


if __name__ == "__main__":                                                   # true only when the file is run as a script
    main()                                                                   # do the work
