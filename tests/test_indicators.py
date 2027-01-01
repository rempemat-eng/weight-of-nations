"""The indicators in the More menu: colours, legend, ranking, profile, tooltip and table against data/indicators.json."""
import json                                                                           # standard library: read the data files
import re                                                                             # standard library: regular expressions, to pull numbers out of text
from playwright.sync_api import sync_playwright                                       # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                     # defined in tests/common.py: repository folder, page address, screenshot folder

doc = json.load(open(ROOT + 'data/indicators.json'))                                  # json.load parses the file the app reads
data = json.load(open(ROOT + 'data/countries.json'))                                  # the main data file
names = {c['iso']: c['name'] for c in data[1:]}                                       # dict comprehension: country code -> name
ranked = {c['iso'] for c in data[1:] if any(v for v in c.get('pop') or [])}           # the app ranks only places that have population figures
first = doc['years'][0]                                                               # the first year on the slider
issues, logs = [], []                                                                 # problems found, and errors the browser logged
BAD = ('NaN', 'undefined', 'null', 'Infinity', '[object')                             # text that must never reach the screen
TOL = 5                                                                               # the app carries a figure forward at most five years


def value(ind, iso, year):                                                            # defined here: (figure, its year) as the app should show it, or None
    series = ind['c'].get(iso)                                                        # dict.get gives None for a country without this indicator
    if not series:                                                                    # nothing at all
        return None                                                                   # the country stays grey
    for back in range(TOL + 1):                                                       # this year first, then up to five years earlier
        k = year - back - ind['from']                                                 # position of that year in the list
        if 0 <= k < len(series) and series[k] is not None:                            # inside the list, and not a gap
            return series[k], year - back                                             # the figure and the year it belongs to
    return None                                                                       # no figure near enough


def klass(ind, v):                                                                    # defined here: which of the seven colour classes a figure falls in
    return sum(1 for b in ind['breaks'] if v >= b)                                    # count the class limits it reaches


def close(text, v, dec):                                                              # defined here: does the first number in a text equal v to the shown decimals?
    found = re.search(r'-?[\d,]+(?:\.\d+)?', text)                                    # re.search finds the first number, with thousands commas
    if not found:                                                                     # no number at all
        return False                                                                  # so it cannot match
    shown = float(found.group(0).replace(',', ''))                                    # built-in float after removing the commas
    return abs(shown - v) <= 0.5 * 10 ** -dec + 1e-9                                  # within half a unit of the last shown digit


with sync_playwright() as p:                                                          # start playwright; it is closed when the block ends
    b = p.chromium.launch()                                                           # launch a headless Chromium
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce')  # a desktop-sized browser profile
    pg = ctx.new_page()                                                               # one tab
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None)    # collect console errors
    pg.on('pageerror', lambda e: logs.append(str(e)))                                 # and uncaught JavaScript errors
    pg.goto(URL + '#world-2025-life-wb-map')                                          # a link that asks for an indicator before its file has loaded
    pg.wait_for_selector('#lensMore')                                                 # the menu appears once data/indicators.json has arrived
    pg.wait_for_timeout(900)                                                          # let the first paint finish
    if pg.evaluate('document.querySelector("#lensMore").value') != 'life':            # the link's indicator must have been applied
        issues.append('a link to an indicator was not honoured at start-up')          # report it
    menu = pg.evaluate('[...document.querySelectorAll("#lensMore optgroup")].map(g => [g.label, [...g.children].map(o => o.value)])')  # groups and their entries
    want_menu = {}                                                                    # the same structure, from the data file
    for ind in doc['list']:                                                           # in file order
        want_menu.setdefault(ind['group'], []).append(ind['key'])                     # dict.setdefault starts a list the first time a group appears
    if [[g, ks] for g, ks in want_menu.items()] != menu:                              # the menu must mirror the file
        issues.append(f'menu is {menu}')                                              # report what it shows instead
    for ind in doc['list']:                                                           # every indicator
        key, dec = ind['key'], ind['dec']                                             # its short name and shown decimals
        for year in (2025, 2000):                                                     # the latest year and an earlier one
            if year < ind['from']:                                                    # the series had not started yet
                continue                                                              # skip that year
            pg.evaluate(f'location.hash = "#world-{year}-{key}-wb-map"')              # open the indicator and year through the address
            pg.wait_for_function('([k, y]) => document.querySelector("#lensMore").value === k && document.querySelector("#yrOut").textContent == y', arg=[key, str(year)])  # wait for both
            pg.wait_for_timeout(120)                                                  # let the map repaint
            fills = pg.evaluate('''() => { const o = {}; for (const e of document.querySelectorAll("#map .ctry[data-iso]")) o[e.dataset.iso] = e.style.fill; return o; }''')  # colour of every shape
            wrong = 0                                                                 # shapes with the wrong colour
            best = None                                                               # (figure, code) of the highest-ranked country
            for iso, fill in fills.items():                                           # every country on the map
                got = value(ind, iso, year)                                           # what the data file says
                want = 'var(--nodata)' if got is None else f'var(--{ind["ramp"]}{klass(ind, got[0])})'  # grey, or the class colour
                if fill != want:                                                      # a mismatch
                    wrong += 1                                                        # count it
                    if wrong <= 3:                                                    # report only the first few
                        issues.append(f'{key} {year} {iso}: colour {fill}, expected {want}')
            for iso in ind['c']:                                                      # find the highest figure among ranked places
                got = value(ind, iso, year)                                           # its figure, if any
                if got and iso in ranked and (best is None or got[0] > best[0]):      # larger than the best so far
                    best = (got[0], iso)                                              # remember it
            legend = pg.evaluate('document.querySelector("#legend").innerText')       # the legend's text
            panel = pg.evaluate('document.querySelector("#panel").innerText')         # the world panel's text
            if ind['name'] not in legend or ind['what'][:30] not in legend:           # the legend must name and explain the indicator
                issues.append(f'{key} {year}: legend does not describe it')           # report it
            if any(x in legend + panel for x in BAD):                                 # forbidden text anywhere
                issues.append(f'{key} {year}: bad text on screen')                    # report it
            if ind['top'][0] not in panel:                                            # the ranking's heading
                issues.append(f'{key} {year}: ranking heading missing')               # report it
            rows = pg.evaluate('[...document.querySelectorAll("#panel .rank li, #panel ol li")].slice(0, 1).map(e => e.innerText.replace(/\\n/g, " "))')  # the first ranking row
            if best and rows and not (names[best[1]] in rows[0] or close(rows[0].split(names[best[1]])[-1], best[0], dec)):  # it must be the top country
                same = [iso for iso in ind['c'] if iso in ranked and value(ind, iso, year) and value(ind, iso, year)[0] == best[0]]  # countries tied for first place
                if not any(names[i] in rows[0] for i in same):                        # a tie may list any of them first
                    issues.append(f'{key} {year}: ranking starts with "{rows[0][:50]}", expected {names[best[1]]}')
        pg.evaluate(f'location.hash = "#deu-2025-{key}-wb-map"')                      # Germany's profile under this indicator
        pg.wait_for_function('() => document.querySelector(".phead h2") && document.querySelector(".phead h2").textContent === "Germany" && document.querySelector(".tile.wide")')  # wait for it
        got = value(ind, 'DEU', 2025)                                                 # Germany's figure in the file
        tile = pg.evaluate('document.querySelector(".tile.wide").innerText')          # the wide tile at the top of the profile
        if ind['name'] not in tile or not close(tile.split(ind['name'])[-1], got[0], dec):  # its name and its figure
            issues.append(f'{key}: Germany tile shows "{tile[:60]}", expected {got[0]}')
        if got[1] != 2025 and f'in {got[1]}' not in tile:                             # an older figure must be marked with its year
            issues.append(f'{key}: Germany tile does not say the figure is from {got[1]}')
        pg.click('#zreset')                                                           # zoom out so Poland is on screen
        pg.wait_for_timeout(350)                                                      # wait for the zoom
        pg.hover('#map .ctry[data-iso="POL"]', force=True)                            # move the mouse over Poland, a compact shape whose middle is inside it
        pg.wait_for_timeout(120)                                                      # let the tooltip appear
        tip = pg.evaluate('document.querySelector("#tip").hidden ? "" : document.querySelector("#tip").innerText')  # the tooltip's text
        label = ind.get('short') or ind['name']                                       # the row's label
        pol = value(ind, "POL", 2025)                                                 # Poland's figure in the file
        if label not in tip or not close(tip.split(label)[-1], pol[0], dec):          # the row must be there with the right figure
            issues.append(f'{key}: tooltip for Poland is "{tip[-70:]}", expected {pol[0]}')
        pg.mouse.move(5, 5)                                                           # move the mouse away
    palau = pg.evaluate('''(async () => { location.hash = "#plw-2025-carbon-wb-map"; await new Promise(r => setTimeout(r, 500)); return document.querySelector(".tile.wide").innerText; })()''')  # the one excluded figure
    if 'no data' not in palau:                                                        # Palau must have no carbon figure
        issues.append('Palau shows a carbon figure although it is excluded')          # report it
    pg.evaluate('location.hash = "#world-2025-fert-wb-table"')                        # the table view under births per woman
    pg.wait_for_selector('#tablebox th:has-text("Births per woman ↓")')               # it opens sorted by the indicator, highest first
    row = pg.evaluate('document.querySelector("#tablebox tbody tr").innerText.replace(/\\s+/g, " ")')  # the first row
    fert = next(i for i in doc['list'] if i['key'] == 'fert')                         # built-in next: the indicator's entry
    top = max((value(fert, iso, 2025)[0], iso) for iso in fert['c'] if iso in ranked and value(fert, iso, 2025))  # the highest figure in the file
    if names[top[1]] not in row:                                                      # the first row must be that country
        issues.append(f'table starts with "{row[:50]}", expected {names[top[1]]}')
    pg.click('[data-view="map"]')                                                     # back to the map
    pg.click('#era [data-ds="mp"]')                                                   # switch to the period since 1820
    pg.wait_for_timeout(400)                                                          # let it repaint
    state = pg.evaluate('({off: document.querySelector("#lensMore").disabled, pressed: document.querySelector("#lens [aria-pressed=true]").dataset.lens, hash: location.hash})')  # the control's state
    if not state['off'] or state['pressed'] != 'pop' or 'fert' in state['hash']:      # the menu is unavailable there and the map falls back to population
        issues.append(f'the period since 1820 did not leave the indicator: {state}')
    pg.click('#era [data-ds="wb"]')                                                   # back to the period since 1960
    pg.wait_for_timeout(300)                                                          # let it repaint
    if pg.evaluate('document.querySelector("#lensMore").disabled'):                   # the menu must work again
        issues.append('the menu stayed disabled after returning to 1960+')
    pg.select_option('#lensMore', 'women')                                            # choose from the menu itself, as a visitor would
    pg.wait_for_timeout(300)                                                          # let it repaint
    if 'women' not in pg.evaluate('location.hash') or 'Women in parliament' not in pg.evaluate('document.querySelector("#legend").innerText'):  # address and legend follow
        issues.append('choosing from the menu did not switch the map')
    pg.click('#about')                                                                # open the Sources dialog
    pg.wait_for_selector('#sources[open]')                                            # wait for it
    dialog = pg.evaluate('document.querySelector("#sources").innerText')              # its text
    for ind in doc['list']:                                                           # every indicator must be listed with its source
        if ind['name'] not in dialog or ind['source'] not in dialog:                  # name or source missing
            issues.append(f'{ind["key"]}: not in the Sources dialog')
        if ind.get('note') and ind['note'] not in dialog:                             # a note names a further source or an exclusion, so it must be shown too
            issues.append(f'{ind["key"]}: its note is not in the Sources dialog')
    for key, group in (('cook', 'Development'), ('prot', 'Environment')):             # the two indicators added in January 2027, and the menu group each belongs to
        if key not in want_menu.get(group, []):                                       # dict.get with an empty list for a missing group
            issues.append(f'{key}: missing from the {group} group of the menu')
    pg.screenshot(path=OUT + 'indicators_sources.png')                                # a picture for looking at later
    ctx.close()                                                                       # close this browser profile
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, has_touch=True, is_mobile=True, reduced_motion='reduce')  # a phone-sized profile
    pg = ctx.new_page()                                                               # one tab
    pg.on('pageerror', lambda e: logs.append(str(e)))                                 # collect uncaught errors
    pg.goto(URL)                                                                      # open the app
    pg.wait_for_selector('#lensMore')                                                 # wait for the menu
    pg.select_option('#lensMore', 'child')                                            # pick child mortality
    pg.wait_for_timeout(600)                                                          # let it repaint
    pg.screenshot(path=OUT + 'indicators_phone.png')                                  # a picture of the phone layout
    if pg.evaluate('document.documentElement.scrollWidth') > 390:                     # the page must not be wider than the screen
        issues.append('phone: the page scrolls sideways with an indicator open')
    ctx.close()                                                                       # close this browser profile
    b.close()                                                                         # close the browser
print('indicators checked', len(doc['list']))                                         # summary line
print('console errors', logs)                                                         # the browser's errors
print('ISSUES', len(issues))                                                          # how many problems
for i in issues[:30]:                                                                 # the first thirty
    print('  -', i)                                                                   # one per line
raise SystemExit(1 if issues or logs else 0)                                          # exit code 1 tells tests/run.py that this test failed
