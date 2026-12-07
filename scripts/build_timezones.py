#!/usr/bin/env python3
"""Refreshes data/timezones.json: which time zones each country uses.

    python3 scripts/build_timezones.py           download the current list, rebuild the file, then check it
    python3 scripts/build_timezones.py --check   only check the file that is already there

It needs nothing beyond the Python standard library. Source: the IANA Time Zone Database (zone1970.tab), the
public-domain reference that phones and computers use. The file only records zone names such as "Europe/London";
the clock time and daylight saving are worked out by the visitor's own device, so they are always current.
If IANA cannot be reached, the existing file stays in place.
"""
import datetime                                                   # standard library: dates, and datetime objects that carry a time zone
import json                                                       # standard library: turns JSON text into Python objects and back
import subprocess                                                 # standard library: run() starts another program (here curl) and collects its output
import sys                                                        # standard library: command-line arguments and the exit code
from pathlib import Path                                          # standard library: file paths as objects with read_text() and write_text()
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError              # standard library (Python 3.9+): the time zone rules installed on this machine

ROOT = Path(__file__).resolve().parent.parent                     # __file__ is this script; .parent twice climbs out of scripts/
OUT = ROOT / "data" / "timezones.json"                            # the file the web page reads
BASE = "https://data.iana.org/time-zones/tzdb/"                   # IANA's copy of the current database
TODAY = datetime.date.today()                                     # date.today() is the build machine's current date

# The zone a country's capital keeps, for countries whose zones differ by clock time. The map colours a country by this
# zone and lists the others. Checked by hand; the script stops if a country with several clock times is missing here.
MAIN = {                                                          # ISO 3166 two-letter code -> zone of the capital
    "US": "America/New_York", "CA": "America/Toronto", "MX": "America/Mexico_City", "BR": "America/Sao_Paulo",
    "RU": "Europe/Moscow", "AU": "Australia/Sydney", "ID": "Asia/Jakarta", "MN": "Asia/Ulaanbaatar", "CD": "Africa/Lagos",
    "CL": "America/Santiago", "EC": "America/Guayaquil", "ES": "Europe/Madrid", "PT": "Europe/Lisbon", "GL": "America/Nuuk",
    "KI": "Pacific/Tarawa", "FM": "Pacific/Guadalcanal", "PF": "Pacific/Tahiti", "NZ": "Pacific/Auckland",
    "PG": "Pacific/Port_Moresby", "CN": "Asia/Shanghai", "TF": "Indian/Maldives", "UM": "Pacific/Pago_Pago", "KZ": "Asia/Almaty",
    "UA": "Europe/Kyiv",
}                                                                 # the closing bracket ends the literal
EXTRA = {"XK": ["Europe/Belgrade"]}                               # Kosovo has no entry of its own in the database and keeps Belgrade's clock
SKIP = {"AQ"}                                                     # Antarctica has no clock of its own: each station keeps its home country's time


def fetch(name):                                                  # defined here: download one small text file from IANA
    done = subprocess.run(["curl", "-sS", "-f", "-L", "--max-time", "120", BASE + name], capture_output=True, check=True)  # raises CalledProcessError if curl fails
    return done.stdout.decode("utf-8")                            # bytes.decode: the reply as text


def offset(zone, month):                                          # defined here: a zone's distance from UTC in minutes, in the middle of a given month
    moment = datetime.datetime(TODAY.year, month, 15, 12, tzinfo=ZoneInfo(zone))        # noon on the 15th in that zone
    return moment.utcoffset().total_seconds() / 60                # utcoffset() is a timedelta; total_seconds() makes it a number


def build():                                                      # defined here: download the list and write data/timezones.json
    table, version = fetch("zone1970.tab"), fetch("version").strip()                    # the zone list and the database's release name
    known = {c["iso2"]: c["iso"] for c in json.loads((ROOT / "data" / "countries.json").read_text())[1:] if c.get("iso2")}  # two-letter -> three-letter codes of the atlas
    by_country = {code: list(zones) for code, zones in EXTRA.items()}                   # start with the hand-made additions
    for line in table.splitlines():                               # str.splitlines: one row per zone
        if line.startswith("#") or not line.strip():              # comments and blank lines
            continue                                              # skip them
        codes, _, zone = line.split("\t")[:3]                     # tab-separated: country codes, coordinates, zone name
        for code in codes.split(","):                             # a zone can serve several countries
            by_country.setdefault(code, []).append(zone)          # dict.setdefault: create the list on first use, then add to it
    zones = {}                                                    # three-letter code -> zones, the capital's first
    for code, names in sorted(by_country.items()):                # every country in the list, alphabetically
        if code in SKIP or code not in known:                     # places the atlas does not show
            continue                                              # skip them
        try:                                                      # a zone name newer than this machine's rules raises ZoneInfoNotFoundError
            clocks = {name: (offset(name, 1), offset(name, 7)) for name in names}       # winter and summer offsets of each zone
        except ZoneInfoNotFoundError:                             # cannot compare, so require a hand entry below
            clocks = {name: (index, index) for index, name in enumerate(names)}         # pretend every zone differs
        if len(set(clocks.values())) > 1:                         # set(): the country keeps more than one clock time
            if MAIN.get(code) not in names:                       # no hand-checked capital zone, or one that no longer exists
                raise ValueError(f"{code} has several clock times {names} but no valid entry in MAIN")
            names = [MAIN[code]] + [n for n in names if n != MAIN[code]]                # capital first, the rest in IANA's order
        zones[known[code]] = names                                # keep the country under the atlas's code
    doc = {"built": TODAY.isoformat(), "tzdb": version, "source": "IANA Time Zone Database", "zones": zones}
    OUT.write_text(json.dumps(doc, separators=(",", ":")))        # json.dumps with compact separators keeps the file small
    print(f"  wrote {len(zones)} countries to {OUT.relative_to(ROOT)} (tzdb {version})")


def check():                                                      # defined here: refuse a file that looks wrong
    problems = []                                                 # every complaint is collected, then reported together
    zones = json.loads(OUT.read_text())["zones"]                  # the file as written
    if len(zones) < 230:                                          # about 245 places are expected
        problems.append(f"only {len(zones)} countries")           # a big drop means a broken download
    for iso, expect in (("GBR", "Europe/London"), ("USA", "America/New_York"), ("IND", "Asia/Kolkata"), ("RUS", "Europe/Moscow"), ("AUS", "Australia/Sydney"), ("JPN", "Asia/Tokyo")):
        if zones.get(iso, [None])[0] != expect:                   # the capital's zone must come first
            problems.append(f"{iso}: main zone is {zones.get(iso)}, expected {expect}")
    if len(zones.get("RUS", [])) < 9 or len(zones.get("USA", [])) < 6:                  # the two widest countries
        problems.append("Russia or the United States lost zones")
    for p in problems:                                            # report everything found
        print("  PROBLEM:", p)                                    # one line each
    if not problems:                                              # nothing found
        print(f"  data/timezones.json passes every check ({len(zones)} countries)")
    return not problems                                           # True when clean


if __name__ == "__main__":                                        # only when run as a script, not when imported
    if "--check" not in sys.argv:                                 # a normal run refreshes first
        try:                                                      # a failed download or an unexpected list must leave the old file in place
            build()                                               # fetch and write
        except (subprocess.CalledProcessError, ValueError, KeyError) as err:            # curl failed, or a country needs a new hand entry
            print(f"  time zone refresh skipped, old file kept: {err}")
    sys.exit(0 if check() else 1)                                 # exit code 1 makes the workflow stop before publishing a bad file
