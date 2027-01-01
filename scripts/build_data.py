#!/usr/bin/env python3
"""Refreshes the data files behind The Weight of Nations.

    python3 scripts/build_data.py           download fresh figures, rebuild data/, then check the result
    python3 scripts/build_data.py --check   only check the data files that are already in data/

It needs nothing beyond the Python standard library. Sources:
  World Bank World Development Indicators (API)      population, GDP, growth, indicators, country groups
  IMF World Economic Outlook (DataMapper API)        Taiwan, years the World Bank has not published, projections, public debt
  UNDP Human Development Report (CSV)                Human Development Index
  United Nations Protocol and Liaison Service (PDF)  heads of state and government (needs the pdftotext program)
  ISO 4217 maintenance agency, SIX (XML)             currencies
  Wikidata (SPARQL)                                  Wikipedia and Wikivoyage article titles, driving side
  Maddison Project Database 2023 (sources/)          population and GDP at purchasing power, 1820 to 2022
  Natural Earth 1:50m, world-countries (sources/)    country shapes and basic facts
If the World Bank cannot be reached the script stops and the old files stay in place. If any other source
cannot be reached or read, the last good copy in sources/cache/ is used instead.
"""
import csv                                                        # standard library: reads comma-separated files row by row
import datetime                                                   # standard library: today's date for the build stamp
import json                                                       # standard library: turns JSON text into Python objects and back
import math                                                       # standard library: floor() and log10() for rounding to significant figures
import re                                                         # standard library: regular expressions for picking text apart
import subprocess                                                 # standard library: run() starts another program (here curl) and collects its output
import sys                                                        # standard library: command-line arguments and the exit code
import tempfile                                                   # standard library: a throwaway folder for the downloaded PDF
import time                                                       # standard library: sleep() waits a number of seconds
import unicodedata                                                # standard library: normalize() separates letters from their accents
import xml.etree.ElementTree as ET                                # standard library: reads XML documents as a tree of elements
import urllib.parse                                               # standard library: quote() makes text safe to put in a web address
from collections import defaultdict                               # standard library: a dict that creates missing entries on first use
from pathlib import Path                                          # standard library: file paths as objects with read_text() and write_text()
from urllib.parse import unquote                                  # standard library: turns %C3%BC back into ü in article titles

ROOT = Path(__file__).resolve().parent.parent                     # __file__ is this script; .resolve() makes it absolute; .parent twice climbs out of scripts/
SRC = ROOT / "sources"                                            # the / operator on a Path joins folder names
CACHE = SRC / "cache"                                             # last good copies of the sources that are allowed to fail
OUT = ROOT / "data"                                               # the folder the web page reads
TODAY = datetime.date.today()                                     # date.today() is the build machine's current date
AGENT = "weight-of-nations/1.0 (static atlas; daily open-data refresh)"   # Wikimedia asks automated clients to name themselves like this
FIRST_YEAR = 1960                                                 # the World Bank series begin in 1960
FETCHED = {}                                                      # filled by with_cache(): source name -> date its copy was downloaded
WB_TRIES = 4                                                      # how often one World Bank request is tried before the build gives up

SERIES = {                                                        # short key -> World Bank indicator code, downloaded for every year
    "pop": "SP.POP.TOTL",                                         # total population
    "gdp": "NY.GDP.MKTP.CD",                                      # GDP in current US dollars
    "gr": "NY.GDP.MKTP.KD.ZG",                                    # real GDP growth, per cent a year
    "le": "SP.DYN.LE00.IN",                                       # life expectancy at birth, years
    "ppp": "NY.GDP.PCAP.PP.CD",                                   # GDP per person at purchasing power, current international dollars (from 1990)
}                                                                 # the closing bracket ends the literal
LATEST = {                                                        # short key -> World Bank indicator code, only the most recent value is kept
    "ppp": "NY.GDP.PCAP.PP.CD",                                   # GDP per person at purchasing power, current international dollars
    "infl": "FP.CPI.TOTL.ZG",                                     # consumer price inflation, per cent
    "unemp": "SL.UEM.TOTL.ZS",                                    # unemployment, per cent of the labour force (ILO model)
    "trade": "NE.TRD.GNFS.ZS",                                    # exports plus imports, per cent of GDP
    "rd": "GB.XPD.RSDV.GD.ZS",                                    # research and development spending, per cent of GDP
    "agr": "NV.AGR.TOTL.ZS",                                      # agriculture value added, per cent of GDP
    "ind": "NV.IND.TOTL.ZS",                                      # industry value added, per cent of GDP
    "srv": "NV.SRV.TOTL.ZS",                                      # services value added, per cent of GDP
    "fert": "SP.DYN.TFRT.IN",                                     # births per woman
    "urb": "SP.URB.TOTL.IN.ZS",                                   # urban population, per cent
    "a65": "SP.POP.65UP.TO.ZS",                                   # people aged 65 and over, per cent
    "net": "IT.NET.USER.ZS",                                      # people using the internet, per cent
    "gini": "SI.POV.GINI",                                        # Gini index of income inequality
    "health": "SH.XPD.CHEX.GD.ZS",                                # health spending, per cent of GDP
    "mil": "MS.MIL.XPND.GD.ZS",                                   # military spending, per cent of GDP (SIPRI)
    "co2": "EN.GHG.CO2.PC.CE.AR5",                                # carbon dioxide emissions, tonnes per person
    "renew": "EG.FEC.RNEW.ZS",                                    # renewables, per cent of final energy use
    "forest": "AG.LND.FRST.ZS",                                   # forest, per cent of land area
    "land": "AG.LND.TOTL.K2",                                     # land area in square kilometres (used for density)
    "surf": "AG.SRF.TOTL.K2",                                     # surface area in square kilometres
}                                                                 # the closing bracket ends the literal
OLDEST_ALLOWED = {"gini": 2010, "rd": 2012, "land": 2000, "surf": 2000}  # indicators that are surveyed rarely may be older than the default of 2015
IMF_CODE = {"XKX": "UVK", "PSE": "WBG"}                           # the IMF's own codes where they differ from ISO: Kosovo, West Bank and Gaza

UNIONS = {                                                        # states that Maddison reports as one unit until its parts have figures of their own
    "SUN": {"name": "Former USSR", "wiki": "Soviet_Union", "members": ["ARM", "AZE", "BLR", "EST", "GEO", "KAZ", "KGZ", "LVA", "LTU", "MDA", "RUS", "TJK", "TKM", "UKR", "UZB"], "also": []},  # the fifteen Soviet republics
    "YUG": {"name": "Former Yugoslavia", "wiki": "Yugoslavia", "members": ["BIH", "HRV", "MKD", "MNE", "SRB", "SVN"], "also": ["XKX"]},  # Kosovo is drawn with it but has no series of its own
    "CSK": {"name": "Czechoslovakia", "wiki": "Czechoslovakia", "members": ["CZE", "SVK"], "also": []},  # split into two states in 1993
    "XIN": {"name": "India before partition", "wiki": "Partition_of_India", "members": ["IND", "PAK", "BGD"], "also": []},  # Maddison's "India" before 1947 covers all three
}                                                                 # the closing bracket ends the literal
ALIASES = {                                                       # official UN and ISO spellings (lower case, no accents) -> ISO code, where the plain name does not match
    "bolivia plurinational state of": "BOL", "bolivia plurinational stat of": "BOL", "brunei darussalam": "BRN", "cabo verde": "CPV",  # more official long forms
    "congo": "COG", "congo the democratic republic of": "COD", "democratic republic of the congo": "COD", "cote d ivoire": "CIV",  # more official long forms
    "democratic people s republic of korea": "PRK", "korea the democratic people s republic of": "PRK", "republic of korea": "KOR", "korea the republic of": "KOR",  # more official long forms
    "holy see": "VAT", "iran islamic republic of": "IRN", "lao people s democratic republic": "LAO", "micronesia federated states of": "FSM",  # more official long forms
    "republic of moldova": "MDA", "moldova the republic of": "MDA", "netherlands kingdom of": "NLD", "russian federation": "RUS",  # more official long forms
    "state of palestine": "PSE", "palestine state of": "PSE", "syrian arab republic": "SYR", "united kingdom": "GBR",  # more official long forms
    "united kingdom of great britain and northern ireland": "GBR", "united republic of tanzania": "TZA", "tanzania united republic of": "TZA",  # more official long forms
    "united states of america": "USA", "venezuela bolivarian republic of": "VEN", "viet nam": "VNM", "naoero": "NRU",  # more official long forms
    "taiwan province of china": "TWN", "macao": "MAC", "sint maarten dutch part": "SXM", "saint martin french part": "MAF",  # more official long forms
    "virgin islands u s": "VIR", "virgin islands british": "VGB", "falkland islands the malvinas": "FLK", "pitcairn": "PCN",  # more official long forms
    "south georgia and the south sandwich islands": "SGS", "french southern territories": "ATF",  # more official long forms
}                                                                 # the closing bracket ends the literal
CAPITALS = {                                                      # countries whose seat of government is split or disputed; wording checked by hand
    "BOL": "Sucre (constitutional); the government sits in La Paz", "SWZ": "Mbabane (administrative), Lobamba (royal and legislative)",  # ISO code -> the text shown as the capital
    "ZAF": "Pretoria (executive), Cape Town (legislative), Bloemfontein (judicial)", "NLD": "Amsterdam; the government sits in The Hague",  # ISO code -> the text shown as the capital
    "MYS": "Kuala Lumpur; the government sits in Putrajaya", "LKA": "Sri Jayawardenepura Kotte (legislative), Colombo (executive)",  # ISO code -> the text shown as the capital
    "CIV": "Yamoussoukro; the government sits in Abidjan", "BEN": "Porto-Novo; the government sits in Cotonou",  # ISO code -> the text shown as the capital
    "BDI": "Gitega (political), Bujumbura (economic)", "MNG": "Ulaanbaatar", "USA": "Washington, D.C.",  # ISO code -> the text shown as the capital
    "ISR": "Jerusalem (designated by Israel; its status is disputed)", "PSE": "Ramallah (administrative centre)",  # ISO code -> the text shown as the capital
}                                                                 # the closing bracket ends the literal
RANKS = {"Roi": "King", "Grand-Duc": "Grand Duke", "Général d'Armée": "General", "Général de Division": "General", "Capitaine": "Captain", "Maréchal": "Marshal"}  # French ranks in the UN list -> English
EXTRA_MONEY = {"XKX": [{"code": "EUR", "name": "Euro"}]}          # Kosovo uses the euro but has no entry in ISO 4217
NOT_MONEY = {"BOV", "CLF", "COU", "MXV", "UYI", "UYW", "USN", "CHE", "CHW", "VED"}  # ISO 4217 codes for accounting units and funds, not money people carry
NO_LEADERS = {"MMR"}                                              # the UN list still names Myanmar's pre-2021 officials, so nothing is shown
EARLY_STOPS = [1820, 1850, 1870, 1900, 1920, 1940]                # the years before 1950 for which Maddison publishes a world total
NEAREST_WITHIN = 10                                               # before 1950 an estimate up to this many years from a stop may stand in for it


def fetch(url, accept=None, agent=None):                          # defined here: download one address with curl and return its bytes
    command = ["curl", "--silent", "--show-error", "--fail", "--location", "--compressed",  # --fail turns an HTTP error into an exit code; --location follows redirects
               "--retry", "3", "--retry-delay", "5", "--max-time", "240", url]  # curl itself retries timeouts and server errors, up to three times
    if accept:                                                    # only some servers need to be told which format is wanted
        command += ["--header", f"Accept: {accept}"]              # += on a list appends the new items
    if agent:                                                     # Wikidata and the UN ask automated clients to name themselves
        command += ["--user-agent", agent]                        # otherwise curl introduces itself as curl
    done = subprocess.run(command, capture_output=True)           # run() waits for curl to finish; capture_output keeps what it printed
    if done.returncode != 0:                                      # curl exits with 0 only when the download worked
        raise RuntimeError(f"download failed: {done.stderr.decode(errors='replace').strip()[:160]} <- {url[:90]}")  # bytes.decode() turns curl's message into text
    return done.stdout                                            # the downloaded bytes


def with_cache(name, loader):                                     # defined here: run loader(); on failure fall back to the last good copy
    path = CACHE / f"{name}.json"                                 # where this source's copy is kept
    try:                                                          # first try the live source
        text = json.dumps({"fetched": str(TODAY), "data": loader()}, ensure_ascii=False, separators=(",", ":"))  # dumps() writes an object as JSON text
        path.write_text(text, encoding="utf-8")                   # Path.write_text() creates or replaces the file
    except Exception as error:                                    # the source could not be reached or parsed
        if not path.exists():                                     # Path.exists() is False when no earlier copy was saved
            raise                                                 # nothing to fall back on, so stop the build
        print(f"WARNING {name}: {error!r}; using the copy in sources/cache")  # !r prints the error with its type
    saved = json.loads(path.read_text(encoding="utf-8"))          # loads() turns the JSON text back into dicts and lists
    FETCHED[name] = saved["fetched"]                              # remember how old this copy is
    return saved["data"]                                          # reading back from the file gives the same shapes whether fresh or cached


def wb_page(url):                                                 # defined here: one page of a World Bank API answer, asked for again when the API stumbles
    for attempt in range(WB_TRIES):                               # range(4) counts 0, 1, 2, 3: one number per attempt
        if attempt:                                               # 0 is false: no pause before the first attempt
            time.sleep(20 * attempt)                              # time.sleep() waits 20, then 40, then 60 seconds, so a short outage can pass
        try:                                                      # now and then the API answers a sound request with "400" or with half an answer
            answer = json.loads(fetch(url))                       # fetch() raises RuntimeError on an HTTP error; json.loads() raises ValueError on broken JSON
            if len(answer) == 2:                                  # a proper answer has two parts: paging information and rows
                return answer                                     # done
            problem = RuntimeError(f"World Bank API error: {str(answer)[:200]} <- {url[:90]}")  # an error comes back as a one-item list
        except (RuntimeError, ValueError) as error:               # a tuple of types catches either kind of failure
            problem = error                                       # keep it: "error" itself is cleared when the except block ends
        print(f"  World Bank attempt {attempt + 1} of {WB_TRIES} failed: {str(problem)[:150]}")  # leave a trace in the Actions log
    raise problem                                                 # every attempt failed, so stop: World Bank data is essential


def wb_rows(path, query):                                         # defined here: yield every row of a World Bank API answer, page by page
    page, pages = 1, 1                                            # tuple assignment sets both names at once
    while page <= pages:                                          # keep going until the last page has been read
        url = f"https://api.worldbank.org/v2/{path}?format=json&per_page=20000&page={page}&{query}"  # the API's address pattern
        answer = wb_page(url)                                     # a list: [paging information, rows]
        pages = answer[0]["pages"]                                # how many pages this query has
        if answer[0].get("lastupdated"):                          # dict.get() returns None when the key is missing
            FETCHED["wb"] = answer[0]["lastupdated"]              # the date of the World Bank's own release
        yield from answer[1] or []                                # "yield from" hands each row to the caller; "or []" guards against None
        page += 1                                                 # move on to the next page


def wb_series(code):                                              # defined here: {country code: {year: value}} for one indicator
    table = defaultdict(dict)                                     # a missing country starts as an empty dict
    for row in wb_rows(f"country/all/indicator/{code}", f"date={FIRST_YEAR}:{TODAY.year}"):  # every country and aggregate, every year
        if row["value"] is not None and row["countryiso3code"]:   # skip empty cells and rows without a code
            table[row["countryiso3code"]][int(row["date"])] = row["value"]  # int() turns the text "2024" into the number 2024
    return table                                                  # e.g. table["DEU"][2024]


def wb_latest(code):                                              # defined here: {country code: (value, year)} with the most recent value
    table = {}                                                    # a plain dict
    for row in wb_rows(f"country/all/indicator/{code}", "mrnev=1"):  # mrnev=1 asks the API for the most recent non-empty value
        if row["value"] is not None and row["countryiso3code"]:   # skip empty cells
            table[row["countryiso3code"]] = (row["value"], int(row["date"]))  # a tuple of value and year
    return table                                                  # e.g. table["DEU"] == (80.8, 2024)


def imf_table(code):                                              # defined here: {IMF country code: {"2024": value}} for one indicator
    answer = json.loads(fetch(f"https://www.imf.org/external/datamapper/api/v1/{code}"))  # the DataMapper API returns the whole table at once
    return answer["values"][code]                                 # the table sits under values -> indicator code


def load_imf():                                                   # defined here: the four IMF tables the atlas uses
    return {code: imf_table(code) for code in ("NGDPD", "LP", "NGDP_RPCH", "GGXWDG_NGDP", "PPPPC")}  # a dict comprehension: GDP, population, growth, public debt, GDP per person at purchasing power


def sparql(query):                                                # defined here: run one Wikidata query and return its rows as plain dicts
    url = "https://query.wikidata.org/sparql?query=" + urllib.parse.quote(query)  # quote() escapes spaces and symbols for the address
    answer = json.loads(fetch(url, accept="application/sparql-results+json", agent=AGENT))  # Wikidata's JSON result format
    return [{key: cell["value"] for key, cell in row.items()} for row in answer["results"]["bindings"]]  # keep just the value of every cell


def plain(text):                                                  # defined here: "Côte d'Ivoire (the)" -> "cote d ivoire" for matching names
    ascii_text = unicodedata.normalize("NFKD", re.sub(r"[’'`]", " ", text)).encode("ascii", "ignore").decode()  # apostrophes become spaces; NFKD splits é into e + accent, which encode/ignore drops
    words = re.sub(r"[^a-z]+", " ", ascii_text.lower()).split()   # re.sub() replaces every run of non-letters with a space; split() cuts at spaces
    if words and words[-1] == "the":                              # ISO writes "Bahamas (the)"
        words = words[:-1]                                        # [:-1] is everything except the last item
    return " ".join(words)                                        # back to one string


def load_wikidata():                                              # defined here: article titles and driving side
    name_of = lambda v: (f'OPTIONAL {{ ?{v} rdfs:label ?en FILTER(LANG(?en) = "en") }} OPTIONAL {{ ?{v} rdfs:label ?mul FILTER(LANG(?mul) = "mul") }} '  # a query fragment built with an f-string; {{ and }} are literal braces
                         f'BIND(COALESCE(?en, ?mul) AS ?{v}Label) FILTER(BOUND(?{v}Label))')  # the item's English name, or its language-neutral name
    title = lambda link: unquote(link.split("/wiki/")[1])         # a small inline function: article address -> article title
    main, out = {}, {"wiki": {}, "voy": {}, "econ": {}, "drive": {}}  # main: ISO code -> the country's Wikidata item
    rows = sparql("SELECT ?iso ?c ?links ?enwiki ?voy WHERE { ?c wdt:P298 ?iso ; wikibase:sitelinks ?links . "  # the query text continues on the next line
                  "OPTIONAL { ?enwiki schema:about ?c ; schema:isPartOf <https://en.wikipedia.org/> . } "  # the query text continues on the next line
                  "OPTIONAL { ?voy schema:about ?c ; schema:isPartOf <https://en.wikivoyage.org/> . } }")  # P298 is the ISO three-letter code
    for row in sorted(rows, key=lambda r: -int(r["links"])):      # sorted() with a key: items with the most language editions first
        if row["iso"] not in main:                                # the first, best-linked item for a code is the country itself
            main[row["iso"]] = row["c"]                           # remember it so former states with the same code are ignored
            if "enwiki" in row:                                   # not every item has an English Wikipedia article
                out["wiki"][row["iso"]] = title(row["enwiki"])    # store the article title
            if "voy" in row:                                      # nor a Wikivoyage guide
                out["voy"][row["iso"]] = title(row["voy"])        # store the guide title
    is_main = lambda row: main.get(row["iso"]) == row["c"]        # True when a row belongs to the chosen item
    for row in sparql("SELECT ?iso ?c ?econEn WHERE { ?c wdt:P298 ?iso ; wdt:P8744 ?e . ?econEn schema:about ?e ; schema:isPartOf <https://en.wikipedia.org/> . }"):  # one query per fact keeps every answer small
        if is_main(row):                                          # P8744 links a country to its "Economy of …" topic
            out["econ"][row["iso"]] = title(row["econEn"])        # store the article title
    for row in sparql("SELECT ?iso ?c ?sideLabel WHERE { ?c wdt:P298 ?iso ; wdt:P1622 ?side . " + name_of("side") + " }"):  # P1622 is the driving side
        if is_main(row) and row["sideLabel"] in ("left", "right"):  # ignore anything else
            out["drive"][row["iso"]] = row["sideLabel"]           # store "left" or "right"
    out["wiki"].update({"XKX": "Kosovo", "CHI": "Channel_Islands"})  # two places without an official ISO code in Wikidata
    out["econ"]["XKX"], out["voy"]["XKX"] = "Economy_of_Kosovo", "Kosovo"  # Kosovo's articles, checked by hand
    if len(out["wiki"]) < 200 or len(out["drive"]) < 180:         # a partial answer must not replace a good cache
        raise RuntimeError("Wikidata answer looks incomplete")    # with_cache() then falls back to the saved copy
    return out                                                    # plain dicts only, so it survives the JSON round trip


def load_currencies():                                            # defined here: ISO 4217 currencies, keyed by the country name as ISO writes it
    root = ET.fromstring(fetch("https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml"))  # fromstring() parses XML bytes
    table = defaultdict(list)                                     # plain country name -> list of {"code", "name"}
    for entry in root.iter("CcyNtry"):                            # .iter() walks every <CcyNtry> element: one country-currency pair
        code = entry.findtext("Ccy")                              # findtext() returns the text of a child element, or None
        if code and code not in NOT_MONEY and not (code[0] == "X" and code not in ("XAF", "XOF", "XCD", "XPF", "XCG")):  # skip funds, metals and test codes
            table[plain(entry.findtext("CtryNm"))].append({"code": code, "name": entry.findtext("CcyNm")})  # e.g. table["germany"]
    if len(table) < 200:                                          # the list normally has about 250 places
        raise RuntimeError("ISO 4217 list looks incomplete")      # with_cache() then falls back to the saved copy
    return {"published": root.get("Pblshd"), "by_name": table}    # .get() on an element reads an attribute: the list's publication date


def load_leaders():                                               # defined here: heads of state and government from the UN Protocol list
    honorific = re.compile(r"\b(excellency|excellence|majesty|majest[eé]|majestad|highness|altesse|eminence|holiness|saintet[eé]|excelencia|honourable)\b|^excelent[ií]sim[oa]\b", re.I)  # lines such as "His Excellency"
    courtesy = re.compile(r"^((mr|mrs|ms|miss|monsieur|madame|mme|se[ñn]or|se[ñn]ora|sr|sra)\.?\s+|(le|la)\s+(?=(roi|reine|grand-duc|g[ée]n[ée]ral|prince)\b)|the custodian of the two holy mosques\s+)", re.I)  # courtesy titles, the French article before a rank, the Saudi king's style
    nobody = re.compile(r"no prime minister|same as .*|none|[.… ]+", re.I)  # what the list writes where an office is empty or shared
    tag = "{http://www.w3.org/1999/xhtml}"                        # pdftotext writes XHTML, so ElementTree puts this namespace in front of every tag name
    with tempfile.TemporaryDirectory() as folder:                 # a folder that is deleted again when the block ends
        pdf = Path(folder) / "list.pdf"                           # where the download is saved
        pdf.write_bytes(fetch("https://www.un.org/dgacm/sites/www.un.org.dgacm/files/Documents_Protocol/hspmfmlist.pdf", agent=AGENT))  # write_bytes() saves raw bytes; the UN site wants a named client
        boxes = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, check=True).stdout  # -bbox lists every word with its position on the page; "-" prints to stdout
    rows = []                                                     # every printed line of the document, top to bottom: a list of (left edge, right edge, word)
    for page in ET.fromstring(boxes).iter(tag + "page"):          # fromstring() parses the XHTML bytes; .iter() walks the pages in order
        words = sorted((float(w.get("yMin")), float(w.get("xMin")), float(w.get("xMax")), w.text or "") for w in page.iter(tag + "word"))  # sorted() orders the tuples by height on the page first
        top = None                                                # the height of the line being collected
        for y, x_min, x_max, word in words:                       # one word at a time, from the top of the page down
            if top is None or y - top > 3:                        # lines are 11 points apart, so more than 3 points lower means a new line
                rows.append([])                                   # start that line
                top = y                                           # and remember its height
            rows[-1].append((x_min, x_max, word))                 # add the word to the current line
    dated, blocks = None, []                                      # the list's own date; one dict per country: its column edges and the lines down to "Full Title"
    for row in rows:                                              # go through the document line by line
        row.sort()                                                # list.sort() puts the words of a line in order from left to right
        line = " ".join(word for _, _, word in row)               # the line as plain text
        dated = dated or re.search(r"Date:\s*(\d\d)/(\d\d)/(\d{4})", line)  # re.search() finds a match; the groups are day, month, year; "or" keeps the first one found
        if re.search(r"COUNTRY HEAD OF STATE HEAD OF GOVERNMENT", line):  # every country's table starts with this header
            heads = [i for i, (_, _, word) in enumerate(row) if word == "HEAD"]  # enumerate() numbers the words: where the two "HEAD OF ..." headings begin
            state = (row[heads[0]][0] + row[heads[0] + 2][1]) / 2  # the middle of "HEAD OF STATE": left edge of HEAD and right edge of STATE, halved
            gov = (row[heads[1]][0] + row[heads[1] + 2][1]) / 2   # the middle of "HEAD OF GOVERNMENT", found the same way
            half = (gov - state) / 2 + 2                          # each heading is centred over its column, so a column begins half a column left of it; 2 points of slack
            blocks.append({"edges": (state - half, gov - half, 2 * gov - state - half), "body": [], "open": True})  # where the three name columns begin
        elif blocks and blocks[-1]["open"]:                       # inside a block, above its "Full Title" row
            if "Full Title" in line:                              # the names end here; titles and dates follow
                blocks[-1]["open"] = False                        # stop collecting lines for this block
            else:                                                 # still in the names part
                blocks[-1]["body"].append(row)                    # keep the line
    people = {}                                                   # plain country name -> {"hos": [...], "hog": [...]}
    for block in blocks:                                          # read one country's table
        hos_at, hog_at, fm_at = block["edges"]                    # unpack the three column edges
        found = {}                                                # the names read from this block
        for col, left, right in (("hos", hos_at, hog_at), ("hog", hog_at, fm_at)):  # the two columns that are used; foreign ministers are not
            names, fresh = [], True                               # the people in this column; fresh: the next text starts a new person
            for row in block["body"]:                             # top to bottom
                cell = " ".join(word for x_min, _, word in row if left <= x_min < right)  # the words of this line that begin inside the column
                if not cell:                                      # nothing in this column on this line
                    continue                                      # skip to the next line
                if honorific.search(cell):                        # "His Excellency" and the like stand above every name
                    fresh = True                                  # so the next line begins a new person
                elif fresh:                                       # the first line of a name
                    names.append(cell)                            # start the new person
                    fresh = False                                 # further lines belong to the same person
                else:                                             # a long name continues on the following lines
                    names[-1] += " " + cell                       # join the continuation to the last person
            found[col] = []                                       # the tidied names of this column
            for name in names:                                    # tidy one name
                name = " ".join(name.split()).split(",")[0].strip()  # tidy spaces; cut honours such as ", GCMG" after the comma
                name = re.sub(r"\b([A-Z]) (?=[a-z])", r"\1", name).replace("- ", "-")  # repair "R odrigo" and "Al- Burhan", artefacts of the PDF
                name = re.sub(r"\s+[A-Z]\.[A-Z]\.$", "", name)    # drop a trailing "T.D." or "M.P."; $ anchors the pattern at the end
                while courtesy.match(name):                       # .match() tests only the start of the string
                    name = courtesy.sub("", name)                 # drop "Mr.", "Madame", "le" and so on
                for french, english in RANKS.items():             # the list is partly in French
                    name = english + name[len(french):] if name.startswith(french + " ") else name  # str.startswith() tests the beginning; the slice keeps the rest
                muddled = re.search(r"\b(mr|mrs|ms|monsieur|madame|excellency|excellence)\b", name, re.I)  # a title in the middle means two entries ran together
                if name and not muddled and not nobody.fullmatch(name):  # fullmatch(): the whole text says that nobody holds the office
                    found[col].append(name)                       # keep the name; a muddled or empty entry is left out
        country = plain(" ".join(word for row in block["body"] for x_min, _, word in row if x_min < hos_at))  # the words left of the names, cleaned for matching
        people[country] = found                                   # store this country's names
    if len(people) < 185 or not dated:                            # the list has 195 entries when it is read correctly
        raise RuntimeError("UN leaders list could not be read")   # with_cache() then falls back to the saved copy
    if sum(1 for found in people.values() if found["hos"]) < 180:  # nearly every entry names a head of state
        raise RuntimeError("UN leaders list was read without its names")  # a changed layout must not stop the whole refresh: the saved copy is used
    return {"date": f"{dated.group(3)}-{dated.group(2)}-{dated.group(1)}", "by_name": people}  # the list's own date, as year-month-day


def load_hdi():                                                   # defined here: the newest Human Development Index table from UNDP
    for report in range(TODAY.year + 1, 2024, -1):                # range() counting down: next year's report first, back to the 2025 report
        url = f"https://hdr.undp.org/sites/default/files/{report}_HDR/HDR{report % 100}_Composite_indices_complete_time_series.csv"  # % 100 keeps the last two digits
        try:                                                      # most candidate years do not exist yet
            text = fetch(url).decode("utf-8-sig", errors="replace")  # bytes.decode() to text; utf-8-sig drops a leading marker if present
        except Exception:                                         # a missing report answers with an error
            continue                                              # try the previous year's report
        rows = list(csv.DictReader(text.splitlines()))            # DictReader gives one dict per row, keyed by the header line
        if not rows or "iso3" not in rows[0]:                     # not the expected table
            continue                                              # try the previous year's report
        years = sorted(int(k[4:]) for k in rows[0] if k.startswith("hdi_") and k[4:].isdigit())  # header names like hdi_2024 -> 2024
        year = max(y for y in years if sum(1 for r in rows if r[f"hdi_{y}"]) > 150)  # the latest year that most countries have a value for
        values = {}                                               # code -> [index value, rank]
        for row in rows:                                          # one row per country or group
            if row[f"hdi_{year}"]:                                # an empty string means no value
                code = "WLD" if row["iso3"] == "ZZK.WORLD" else row["iso3"]  # UNDP's own code for the world total
                rank = row.get(f"hdi_rank_{year}") or ""          # the rank column, when UNDP provides one for this year
                values[code] = [round(float(row[f"hdi_{year}"]), 3), int(rank) if rank.isdigit() else None]  # str.isdigit() is True for whole numbers
        return {"report": report, "year": year, "values": values}  # the first report that works is the newest
    raise RuntimeError("no UNDP Human Development Report table found")  # with_cache() then falls back to the saved copy


def sig(value, digits=4):                                         # defined here: round to a number of significant figures
    if value is None or value == 0:                               # nothing to round
        return value                                              # None stays None, 0 stays 0
    places = digits - 1 - int(math.floor(math.log10(abs(value))))  # log10 gives the magnitude; floor() rounds it down
    rounded = round(value, places)                                # the built-in round() accepts negative places too
    return int(rounded) if places <= 0 else rounded               # whole numbers are stored without ".0"


def load_json(path):                                              # defined here: read one JSON file
    return json.loads(Path(path).read_text(encoding="utf-8"))     # read_text() returns the file as one string


def build_history(names):                                         # defined here: the 1820-2022 series from the Maddison Project Database
    series = defaultdict(dict)                                    # code -> {year: (GDP per person, population in thousands)}
    region_of = {}                                                # code -> Maddison's name for its world region
    with open(SRC / "maddison-2023.csv", newline="") as handle:   # open() with "with" closes the file afterwards
        for row in csv.DictReader(handle):                        # each row: code, year, gdppc_2011usd, pop_thousands, region
            series[row["code"]][int(row["year"])] = (float(row["gdppc_2011usd"]), float(row["pop_thousands"]))  # store both numbers as a tuple
            region_of[row["code"]] = row["region"]                # the same on every row of a country
    region_of["XIN"] = region_of["IND"]                           # undivided India sits in the same region as India
    published = defaultdict(dict)                                 # region -> {year: (GDP per person or None, population in thousands)}
    with open(SRC / "maddison-2023-regions.csv", newline="") as handle:  # Maddison's own regional totals for benchmark years
        for row in csv.DictReader(handle):                        # each row: region, year, gdppc_2011usd, pop_thousands
            published[row["region"]][int(row["year"])] = (float(row["gdppc_2011usd"]) if row["gdppc_2011usd"] else None, float(row["pop_thousands"]))  # an empty cell becomes None
    with open(SRC / "maddison-2023-world.csv", newline="") as handle:  # Maddison's own world totals for benchmark years
        world = {int(r["year"]): (float(r["world_gdppc_2011usd"]), float(r["world_pop_thousands"])) for r in csv.DictReader(handle)}  # year -> the same tuple
    series["XIN"] = {y: v for y, v in series["IND"].items() if y < 1947}  # until 1946 Maddison's "India" is undivided India
    series["IND"] = {y: v for y, v in series["IND"].items() if y >= 1947}  # present-day India begins in 1947
    last = max(max(s) for s in series.values() if s)              # the latest year anywhere in the file (2022)
    stops = EARLY_STOPS + list(range(1950, last + 1))             # six benchmark years, then every year from 1950

    def value(code, year):                                        # defined inside build_history: (GDP per person, population, year used) or None
        own = series.get(code, {})                                # this code's estimates
        if year in own:                                           # an estimate for exactly this year
            return own[year] + (year,)                            # tuple + tuple makes a longer tuple
        near = [y for y in own if y < 1950 and abs(y - year) <= NEAREST_WITHIN] if year < 1950 else []  # early years may borrow a nearby estimate
        if not near:                                              # nothing close enough
            return None                                           # shown as "no data"
        best = min(near, key=lambda y: (abs(y - year), y))        # min() with a key: the closest year, the earlier one on a tie
        return own[best] + (best,)                                # the estimate and the year it really belongs to

    via = defaultdict(dict)                                       # member code -> {stop index: union code} where the union is the reporting unit
    active = defaultdict(set)                                     # union code -> the stop indexes at which it is shown
    for code, union in UNIONS.items():                            # decide, for every former state, until when it is shown as one unit
        complete = [all(value(m, year) is not None for m in union["members"]) for year in stops]  # all() is True when every member has its own figure that year
        handover = next((i for i in range(len(stops)) if all(complete[i:])), len(stops))  # next() takes the first stop from which the members are complete for good
        for index, year in enumerate(stops[:handover]):           # enumerate() gives position and value together; [:handover] is every stop before it
            if value(code, year) is not None:                     # the union has a figure for this stop
                active[code].add(index)                           # show the union as one unit this year
                for member in union["members"] + union["also"]:   # list + list joins them
                    via[member][index] = code                     # the member is drawn with the union's figures

    def arrays(code, only=None):                                  # defined inside build_history: the stop-by-stop lists for one code
        pop, gdp, used = [], [], {}                               # population, GDP in millions, and {index: year} where a nearby year was borrowed
        for index, year in enumerate(stops):                      # one entry per stop
            found = value(code, year) if only is None or index in only else None  # unions are blank when they are not active
            if found and found[2] != year and via.get(code, {}).get(index):  # a member shown through a union keeps only its exact-year figures
                found = None                                      # so a later estimate is never back-dated into the union years
            pop.append(round(found[1] * 1000) if found else None)  # thousands -> people
            gdp.append(sig(found[0] * found[1] / 1000) if found else None)  # dollars per person x thousands of people / 1000 = millions of dollars
            if found and found[2] != year:                        # the estimate belongs to a different year
                used[str(index)] = found[2]                       # JSON object keys are always text, hence str()
        return pop, gdp, used                                     # three values returned as a tuple

    history, world_pop, world_gdp = {}, [], []                    # code -> its history block; then the world totals
    for code in sorted(set(series) - set(UNIONS)):                # set difference: every Maddison code that is not a union
        if code not in names:                                     # a code the atlas has no country for
            print(f"  Maddison code {code} is not on the map; skipped")  # tell the person running the build
            continue                                              # move on to the next code
        pop, gdp, used = arrays(code)                             # unpack the returned tuple
        history[code] = {"pop": pop, "gdp": gdp, "reg": region_of[code]}  # the block stored on the country's record
        if used:                                                  # an empty dict is False
            history[code]["hy"] = used                            # which stops use a nearby year
    for member, at in via.items():                                # members shown through a union
        history.setdefault(member, {"pop": [None] * len(stops), "gdp": [None] * len(stops), "reg": "Eastern Europe"})["via"] = [at.get(i) for i in range(len(stops))]  # setdefault() adds the block if missing (only Kosovo)
    unions = []                                                   # extra records for the former states
    for code, union in UNIONS.items():                            # build one record per union
        pop, gdp, used = arrays(code, only=active[code])          # blank outside the years it is shown
        block = {"pop": pop, "gdp": gdp, "reg": region_of[code]}  # the same shape as a country's block
        if used:                                                  # borrowed years, if any
            block["hy"] = used                                    # stored the same way
        unions.append({"iso": code, "name": union["name"], "union": True, "members": union["members"] + union["also"], "wiki": union["wiki"], "h": block})  # one finished record
    for index, year in enumerate(stops):                          # the world totals, stop by stop
        if year < 1950:                                           # before 1950 country coverage is partial
            world_pop.append(round(world[year][1] * 1000))        # so Maddison's published world total is used
            world_gdp.append(sig(world[year][0] * world[year][1] / 1000, 5))  # world GDP per person x world population
        else:                                                     # from 1950 the database covers almost everyone
            units = [h for c, h in history.items() if not (h.get("via") or [None] * len(stops))[index]] + [u["h"] for u in unions]  # countries not inside a union, plus the unions
            world_pop.append(sum(h["pop"][index] or 0 for h in units))  # sum() over a generator; "or 0" treats None as zero
            world_gdp.append(sig(sum(h["gdp"][index] or 0 for h in units), 5))  # GDP of all units, in millions
    regions = []                                                  # one entry per Maddison region, with stop-by-stop totals
    for name in sorted(published):                                # the eight regions in alphabetical order
        pop, gdp = [], []                                         # this region's totals
        for index, year in enumerate(stops):                      # one entry per stop
            if year < 1950:                                       # early years: Maddison's published regional totals
                found = published[name].get(year)                 # None when the region has no total for this year
                pop.append(round(found[1] * 1000) if found else None)  # thousands -> people
                gdp.append(sig(found[0] * found[1] / 1000) if found and found[0] else None)  # blank when GDP per person is not published
            else:                                                 # from 1950: add up the units that belong to the region
                units = [h for c, h in history.items() if h["reg"] == name and not (h.get("via") or [None] * len(stops))[index]] + [u["h"] for u in unions if u["h"]["reg"] == name]  # countries outside a union, plus unions
                pop.append(sum(h["pop"][index] or 0 for h in units))  # people in the region
                gdp.append(sig(sum(h["gdp"][index] or 0 for h in units)))  # the region's GDP in millions
        regions.append({"name": name, "pop": pop, "gdp": gdp})    # one finished region
    return {"years": stops, "pop": world_pop, "gdp": world_gdp, "regions": regions}, history, unions  # the world block, the per-country blocks, the union records


def build():                                                      # defined here: download everything and write the data files
    print("World Bank …")                                         # progress messages help when reading the Actions log
    meta = list(wb_rows("country", ""))                           # list() collects the generator's rows; the API's list of countries and groups
    economies = {m["id"]: m for m in meta if m["region"]["value"] != "Aggregates"}  # drop regions and income groups, keep the 217 economies
    series = {key: wb_series(code) for key, code in SERIES.items()}  # five big tables
    latest = {key: wb_latest(code) for key, code in LATEST.items()}  # twenty small ones
    latest["le"] = {iso: (s[max(s)], max(s)) for iso, s in series["le"].items() if s}  # the latest life expectancy comes from the yearly table
    print("IMF, UNDP, Wikidata …")                                # the three sources that may fall back to a saved copy
    imf = with_cache("imf", load_imf)                             # functions are passed without () so with_cache can call them
    hdi = with_cache("hdi", load_hdi)                             # {"report", "year", "values"}
    wd = with_cache("wikidata", load_wikidata)                    # {"wiki", "voy", "econ", "drive"}
    money = with_cache("currencies", load_currencies)             # {"published", "by_name"}
    leaders = with_cache("leaders", load_leaders)                 # {"date", "by_name"}

    world_gdp, world_pop = series["gdp"]["WLD"], series["pop"]["WLD"]  # the World Bank's own world aggregates
    last_year = max(y for y in world_gdp if y in world_pop)       # the newest year the World Bank has closed for the world as a whole
    years = list(range(FIRST_YEAR, last_year + 1))                # every year the page's slider can show

    def imf_years(table, iso, scale=1.0, upto=last_year):         # defined inside build: one country's IMF figures as {year: value}
        rows = imf.get(table, {}).get(IMF_CODE.get(iso, iso), {})  # look the country up under the IMF's code; an older saved copy may lack a table
        return {int(y): v * scale for y, v in rows.items() if v is not None and FIRST_YEAR <= int(y) <= upto}  # keep the requested years, converted to numbers

    def column(values, shape):                                    # defined inside build: {year: value} -> a list with one entry per year
        return [shape(values[y]) if y in values else None for y in years]  # None marks a missing year

    facts = {}                                                    # ISO code -> the country's entry in sources/world-countries.json
    for entry in load_json(SRC / "world-countries.json"):         # a list of dicts
        entry["cca3"] = "XKX" if entry["cca3"] == "UNK" else entry["cca3"]  # the file's Kosovo code -> the World Bank's
        entry["borders"] = ["XKX" if b == "UNK" else b for b in entry["borders"]]  # the same replacement inside neighbour lists
        facts[entry["cca3"]] = entry                              # index by code
    by_number = {f["ccn3"]: iso for iso, f in facts.items() if f["ccn3"]}  # numeric ISO code -> letter code, for the map file
    by_name = {plain(f[key]): iso for iso, f in facts.items() for key in ("official", "name")}  # plain name -> code; the common name is written last so it wins a clash
    by_name.update(ALIASES)                                       # official UN and ISO spellings that differ from both
    for iso, fact in facts.items():                               # tidy the neighbour lists
        fact["borders"] = ["FRA" if b == "GUF" else b for b in fact["borders"]]  # French Guiana is part of France, so Brazil and Suriname border France
    for iso in ("BRA", "SUR"):                                    # and France borders them in return
        facts["FRA"]["borders"].append(iso)                       # list.append() adds one item
    for iso, fact in facts.items():                               # keep a land border only when both countries list each other
        fact["mutual"] = [b for b in fact["borders"] if b in facts and iso in facts[b]["borders"]]  # this drops one-sided entries such as Sri Lanka -> India
    currency_of = {by_name[name]: found for name, found in money["by_name"].items() if name in by_name}  # ISO code -> its ISO 4217 currencies
    leaders_of = {by_name[name]: found for name, found in leaders["by_name"].items() if name in by_name}  # ISO code -> its UN-listed office holders
    owid = load_json(SRC / "owid-slugs.json")                     # verified Our World in Data page names

    topo = load_json(SRC / "natural-earth-countries-50m.topo.json")  # the map shapes
    on_map = set()                                                # every code that has a shape
    for shape in topo["objects"]["countries"]["geometries"]:      # one geometry per country or territory
        name = shape["properties"]["name"]                        # Natural Earth's short name
        iso = by_number.get(shape.get("id")) or {"Kosovo": "XKX"}.get(name)  # Kosovo has no numeric code, so match it by name
        iso = {"JEY": "CHI", "GGY": "CHI"}.get(iso, iso)          # Jersey and Guernsey are reported together as the Channel Islands
        shape["properties"] = {"iso": iso, "name": name}          # the page only needs these two
        shape.pop("id", None)                                     # dict.pop() removes a key; None stops an error if it is absent
        if iso:                                                   # a few disputed areas have no code
            on_map.add(iso)                                       # remember it

    def record(iso):                                              # defined inside build: assemble everything known about one place
        fact, economy = facts.get(iso, {}), economies.get(iso)    # either may be missing
        pop, gdp, growth = dict(series["pop"].get(iso, {})), dict(series["gdp"].get(iso, {})), dict(series["gr"].get(iso, {}))  # dict() copies, so the originals stay untouched
        buying = dict(series["ppp"].get(iso, {}))                 # GDP per person at purchasing power, by year
        estimates = {}                                            # which series switch to IMF estimates, and from which year
        if iso == "TWN":                                          # the World Bank publishes nothing separate for Taiwan
            pop, gdp, growth = imf_years("LP", iso, 1e6), imf_years("NGDPD", iso, 1e9), imf_years("NGDP_RPCH", iso)  # IMF units: millions of people, billions of dollars
            buying = imf_years("PPPPC", iso)                      # the IMF's purchasing-power figure, already per person
            estimates = {"pop": min(pop), "gdp": min(gdp), "gr": min(growth)}  # min() of a dict is its smallest key, here the first year
        elif economy:                                             # a World Bank economy: fill only the years after its last published figure
            for key, own, table, scale in (("gdp", gdp, "NGDPD", 1e9), ("gr", growth, "NGDP_RPCH", 1.0), ("ppp", buying, "PPPPC", 1.0)):  # loop over three (name, series, IMF table, unit) tuples
                extra = {y: v for y, v in imf_years(table, iso, scale).items() if own and y > max(own)}  # IMF years newer than the World Bank's newest
                if extra:                                         # there is something to add
                    own.update(extra)                             # dict.update() merges the extra years in
                    estimates[key] = min(extra)                   # the first IMF year
        rec = {"iso": iso, "iso2": fact.get("cca2") or (economy and economy["iso2Code"]) or None, "name": fact.get("name") or (economy and economy["name"]) or iso}  # "a or b" takes b when a is empty
        if fact:                                                  # basic facts from the world-countries dataset
            dial = fact["idd"]                                    # {"root": "+4", "suffixes": ["9"]}
            suffixes = dial.get("suffixes") or []                 # countries sharing +1 or +7 list many suffixes
            rec.update({                                          # add several keys at once
                "official": fact["official"],                     # the formal name
                "sub": fact["subregion"] or fact["region"],       # UN-style subregion
                "capital": CAPITALS.get(iso) or ", ".join(fact["capital"]) or None,  # the hand-checked wording, else the dataset's; str.join() glues a list together
                "lat": fact["latlng"][0] if fact["latlng"] else None,  # a rough centre point, used to place small islands
                "lng": fact["latlng"][1] if fact["latlng"] else None,  # longitude of the same point
                "area": fact["area"] if (fact["area"] or 0) > 0 else None,  # square kilometres; the file marks unknown as -1
                "landlocked": fact["landlocked"],                 # True or False
                "un": "observer" if iso in ("VAT", "PSE") else "member" if fact["unMember"] else None,  # the UN has 193 members and two observer states
                "independent": fact["independent"],               # sovereign state
                "langs": fact["languages"],                       # a list of language names
                "cur": sorted(currency_of.get(iso) or EXTRA_MONEY.get(iso, []), key=lambda c: c["code"][:2] != fact["cca2"]),  # ISO 4217; sorted() puts the country's own currency first (False sorts before True)
                "tld": (fact["tld"] or [None])[0],                # the first internet domain
                "idd": (dial.get("root", "") + (suffixes[0] if len(suffixes) == 1 else "")) or None,  # the calling code
                "borders": fact["mutual"],                        # codes of neighbouring countries
            })                                                    # the closing bracket ends the literal
        if iso == "CHI":                                          # the Channel Islands have no entry of their own in that dataset
            rec.update({"name": "Channel Islands", "official": "Bailiwicks of Jersey and Guernsey", "sub": "Northern Europe", "capital": "Saint Helier, Saint Peter Port", "lat": 49.35, "lng": -2.35, "area": 194, "borders": []})  # a hand-made entry
        if economy:                                               # World Bank classification
            rec["region"] = economy["region"]["value"].strip()    # str.strip() removes stray spaces
            rec["income"] = economy["incomeLevel"]["value"].strip()  # this year's income group
            rec["capital"] = rec.get("capital") or economy["capitalCity"] or None  # fall back to the World Bank's capital
        elif iso == "TWN":                                        # so Taiwan is ranked with its neighbours
            rec["region"] = "East Asia & Pacific"                 # the World Bank's name for the region
        for key in ("wiki", "econ", "voy", "drive"):              # single values from Wikidata
            if iso in wd[key]:                                    # not every place has every fact
                rec[key] = wd[key][iso]                           # copy it across
        listed = leaders_of.get(iso) if iso not in NO_LEADERS else None  # the UN list covers member and observer states
        if listed and listed["hos"]:                              # a head of state is named
            names = listed["hos"]                                 # usually one name, sometimes two or three
            realm = len(names) == 2 and names[0] == "King Charles III" and iso != "GBR"  # Commonwealth realms list the King, then the Governor-General
            rec["hos"] = f"{names[0]}; Governor-General {names[1]}" if realm else " / ".join(names)  # co-holders are joined with a slash
        if listed and listed["hog"]:                              # a separate head of government is named
            rec["hog"] = " / ".join(listed["hog"])                # usually one name
        if iso in owid:                                           # a verified Our World in Data page
            rec["owid"] = owid[iso]                               # its page name
        if IMF_CODE.get(iso, iso) in imf["NGDPD"]:                # the IMF has a profile for this economy
            rec["imf"] = IMF_CODE.get(iso, iso)                   # its code in IMF web addresses
        indicators = {}                                           # short key -> [value, year]
        for key, table in latest.items():                         # every "latest value" indicator
            if iso in table and table[iso][1] >= OLDEST_ALLOWED.get(key, 2015):  # ignore figures that are too old to call current
                indicators[key] = [sig(table[iso][0]), table[iso][1]]  # rounded to four significant figures
        debt = {y: v for y, v in imf_years("GGXWDG_NGDP", iso).items() if y >= last_year - 2}  # public debt from the IMF, recent years only
        if debt:                                                  # available for most IMF members
            indicators["debt"] = [sig(debt[max(debt)]), max(debt)]  # the newest of them
        if iso in hdi["values"]:                                  # Human Development Index
            indicators["hdi"] = [hdi["values"][iso][0], hdi["year"]] + ([hdi["values"][iso][1]] if hdi["values"][iso][1] else [])  # value, year and rank if given
        if indicators:                                            # skip places with none
            rec["ind"] = indicators                               # attach them
        if pop or gdp:                                            # places with any figures at all
            rec["pop"] = column(pop, lambda v: int(round(v)))     # whole people
            rec["gdp"] = column(gdp, lambda v: sig(v / 1e6))      # millions of US dollars
            rec["gr"] = column(growth, lambda v: round(v, 1))     # one decimal place
            rec["le"] = column(series["le"].get(iso, {}), lambda v: round(v, 1))  # life expectancy, one decimal place
            if buying:                                            # purchasing-power figures exist for most economies from 1990
                rec["ppp"] = column(buying, lambda v: int(round(v)))  # whole international dollars per person
            outlook = imf_years("NGDP_RPCH", iso, upto=last_year + 5)  # IMF growth figures including its projections
            ahead = [outlook.get(y) for y in range(last_year + 1, last_year + 6)]  # the five years after the last closed year
            if ahead[0] is not None:                              # only when the IMF projects this economy
                rec["fc"] = {"from": last_year + 1, "g": [None if v is None else round(v, 1) for v in ahead]}  # stored as a start year and five values
        if estimates:                                             # note where IMF estimates begin
            rec["src"] = estimates                                # e.g. {"gdp": 2025}
        return rec                                                # one finished record

    codes = sorted(set(economies) | {"TWN"} | on_map)             # the | operator joins sets; sorted() returns an alphabetical list
    records = [record(iso) for iso in codes]                      # a list comprehension calling record() for every code
    hist_world, history, unions = build_history({r["iso"] for r in records})  # a set comprehension of all codes on the atlas
    for rec in records:                                           # attach the long-run series
        if rec["iso"] in history:                                 # 169 economies have one
            rec["h"] = history[rec["iso"]]                        # population and GDP from 1820
    outlook = {int(y): v for y, v in imf["NGDP_RPCH"].get("WEOWORLD", {}).items()}  # the IMF's projection for the world economy
    world = {                                                     # a dict literal spread over several lines: the first record of the file
        "iso": "WLD", "name": "World", "built": str(TODAY), "years": [FIRST_YEAR, last_year],  # the first record describes the world and the build itself
        "pop": column(world_pop, lambda v: int(round(v))),        # world population by year
        "gdp": column(world_gdp, lambda v: sig(v / 1e6, 5)),      # world GDP by year, millions of dollars
        "gr": column(series["gr"]["WLD"], lambda v: round(v, 1)),  # world growth by year
        "le": column(series["le"]["WLD"], lambda v: round(v, 1)),  # world life expectancy by year
        "ppp": column(series["ppp"]["WLD"], lambda v: int(round(v))),  # world GDP per person at purchasing power by year
        "ind": {k: [sig(t["WLD"][0]), t["WLD"][1]] for k, t in latest.items() if "WLD" in t},  # world values of the indicators
        "fc": {"from": last_year + 1, "g": [None if outlook.get(y) is None else round(outlook[y], 1) for y in range(last_year + 1, last_year + 6)]},  # world growth projections
        "hist": hist_world,                                       # Maddison's years, world totals and regional totals
        "regions": [{"name": name, "pop": column(series["pop"][code], lambda v: int(round(v))), "gdp": column(series["gdp"][code], lambda v: sig(v / 1e6, 5))}  # the World Bank's own regional totals
                    for code, name in sorted({(e["region"]["id"], e["region"]["value"].strip()) for e in economies.values()})],  # a set of (code, name) pairs gives the seven regions once each
        "fetched": {**FETCHED, "hdi_report": hdi["report"], "leaders_list": leaders["date"], "currency_list": money["published"]},  # ** unpacks one dict into another: when each source was read or published
    }                                                             # the closing bracket ends the literal
    if "WLD" in hdi["values"]:                                    # UNDP's world average
        world["ind"]["hdi"] = [hdi["values"]["WLD"][0], hdi["year"]]  # shown as the world tick on the index
    everything = [world] + records + unions                       # the full list written to the file
    problems = check(everything, previous=load_json(OUT / "countries.json") if (OUT / "countries.json").exists() else None)  # compare with the last build when there is one
    if problems:                                                  # a non-empty list is True
        sys.exit("Build stopped, nothing was written:\n  " + "\n  ".join(problems))  # sys.exit() with text prints it and returns a failing exit code
    OUT.mkdir(exist_ok=True)                                      # create data/ if it is missing
    lines = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in everything)  # one record per line keeps git diffs readable
    (OUT / "countries.json").write_text("[\n" + lines + "\n]\n", encoding="utf-8")  # a JSON array
    (OUT / "world.json").write_text(json.dumps(topo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # the tagged map shapes
    with_data = sum(1 for r in records if "pop" in r)             # count the records that carry figures
    print(f"Wrote {len(everything)} records, {with_data} with figures, {FIRST_YEAR}-{last_year}; sources read: {world['fetched']}")  # a summary line


def check(everything, previous=None):                             # defined here: return a list of problems; an empty list means the data looks sound
    problems = []                                                 # collected as text
    world, records = everything[0], everything[1:]                # the world record comes first
    first, last = world["years"]                                  # unpack the two-item list
    count = last - first + 1                                      # how many yearly values every series must have
    with_data = [r for r in records if "pop" in r and not r.get("union")]  # economies that carry World Bank or IMF figures
    codes = [r["iso"] for r in everything]                        # every code in the file
    if len(codes) != len(set(codes)):                             # a set has no duplicates, so the lengths differ if any code repeats
        problems.append("duplicate country codes")  # list.append() adds this message to the list of problems
    if not 205 <= len(with_data) <= 230:                          # chained comparison: 205 <= n and n <= 230
        problems.append(f"{len(with_data)} economies have figures; expected about 218")  # list.append() adds this message to the list of problems
    if not 7.5e9 < world["pop"][-1] < 1.1e10:                     # [-1] is the last item: the latest year
        problems.append(f"world population {world['pop'][-1]} is outside the plausible range")  # list.append() adds this message to the list of problems
    if not 8e7 < world["gdp"][-1] < 4e8:                          # stored in millions of dollars: 80 to 400 trillion
        problems.append(f"world GDP {world['gdp'][-1]} is outside the plausible range")  # list.append() adds this message to the list of problems
    covered = sum(r["pop"][-1] or 0 for r in with_data)           # the countries' populations added up
    if abs(covered / world["pop"][-1] - 1) > 0.02:                # abs() is the distance from 1; more than 2% off means missing countries
        problems.append(f"country populations sum to {covered / world['pop'][-1]:.1%} of the world total")  # :.1% formats 0.987 as 98.7%
    if sum(1 for r in with_data if r["pop"][-1] is not None) < 210:  # nearly every economy must have a latest population
        problems.append("too few economies have a population for the latest year")  # list.append() adds this message to the list of problems
    if sum(1 for r in with_data if r["gdp"][-1] is not None or r["gdp"][-2] is not None) < 185:  # GDP arrives later, so last year also counts
        problems.append("too few economies have a recent GDP figure")  # list.append() adds this message to the list of problems
    if sum(1 for r in records if r.get("hos")) < 180 or sum(1 for r in records if r.get("cur")) < 215:  # the UN list names about 190 heads of state; ISO lists a currency for nearly every place
        problems.append("too few countries have a head of state or a currency")  # list.append() adds this message to the list of problems
    if any(re.search(r"\b(mr|mrs|monsieur|madame|excellency|excellence)\b", r.get(k, ""), re.I) for r in records for k in ("hos", "hog")):  # a title left inside a name means the PDF was misread
        problems.append("a leader's name still contains a courtesy title")  # list.append() adds this message to the list of problems
    for rec in with_data:                                         # look inside every economy
        for key in ("pop", "gdp", "gr", "le"):                    # the four yearly series
            if len(rec[key]) != count:                            # every list must cover every year
                problems.append(f"{rec['iso']} {key} has {len(rec[key])} values, expected {count}")  # list.append() adds this message to the list of problems
        if any(v is not None and v <= 0 for v in rec["pop"] + rec["gdp"]):  # any() is True if at least one value fails
            problems.append(f"{rec['iso']} has a zero or negative population or GDP")  # list.append() adds this message to the list of problems
        if any(v is not None and not -70 <= v <= 160 for v in rec["gr"]):  # the wildest real cases (wars, oil booms) stay inside this band
            problems.append(f"{rec['iso']} has an implausible growth rate")  # list.append() adds this message to the list of problems
        if any(v is not None and not 150 <= v <= 400000 for v in rec.get("ppp", [])):  # dict.get with a default: places without the series pass
            problems.append(f"{rec['iso']}: purchasing-power figure out of range")  # a unit slip would land far outside this band
        if any(v is not None and not 10 <= v <= 95 for v in rec["le"]):  # life expectancy in years
            problems.append(f"{rec['iso']} has an implausible life expectancy")  # list.append() adds this message to the list of problems
        if not rec.get("name"):                                   # an empty or missing name
            problems.append(f"{rec['iso']} has no name")  # list.append() adds this message to the list of problems
    if len(world["regions"]) != 7 or abs(sum(r["pop"][-1] for r in world["regions"]) / world["pop"][-1] - 1) > 0.01:  # the seven regions must add up to the world
        problems.append("the World Bank regions are missing or do not add up to the world")  # list.append() adds this message to the list of problems
    if len(world["hist"]["regions"]) != 8:                        # Maddison divides the world into eight regions
        problems.append("the Maddison regions are missing")  # list.append() adds this message to the list of problems
    stops = world["hist"]["years"]                                # the long-run years
    if stops[:6] != EARLY_STOPS or stops[-1] < 2022:              # [:6] is the first six items
        problems.append("the long-run years are not as expected")  # list.append() adds this message to the list of problems
    long_run = [r for r in records if "h" in r]                   # everything with a Maddison series
    for index, year in enumerate(stops):                          # check every long-run year
        units = [r for r in long_run if not (r["h"].get("via") or [None] * len(stops))[index]]  # leave out members drawn through a union
        share = sum(r["h"]["pop"][index] or 0 for r in units) / world["hist"]["pop"][index]  # the part of the world total that is covered
        if not (0.55 if year < 1950 else 0.995) <= share <= 1.03:  # a conditional expression picks the lower bound by period
            problems.append(f"long-run coverage in {year} is {share:.1%}")  # list.append() adds this message to the list of problems
    if previous:                                                  # compare with the build that is being replaced
        size = lambda data: sum(1 for r in data[1:] for k in ("pop", "gdp") for v in r.get(k, []) if v is not None)  # count the filled-in cells
        if size(everything) < 0.98 * size(previous):              # a source that came back half-empty would shrink this count
            problems.append(f"the new build has {size(everything)} data points, the old one {size(previous)}")  # list.append() adds this message to the list of problems
    return problems                                               # the caller decides what to do with them


if __name__ == "__main__":                                        # true only when the file is run directly, not when it is imported
    if "--check" in sys.argv:                                     # sys.argv is the list of words typed after "python3"
        found = check(load_json(OUT / "countries.json"))          # check the files already on disk
        print("\n".join(found) if found else "data/countries.json passes every check")  # a conditional expression chooses what to print
        sys.exit(1 if found else 0)                               # exit code 1 makes the GitHub workflow stop before publishing
    build()                                                       # the normal path: download, assemble, check, write
