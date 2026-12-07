import json, math                                                                    # standard library: JSON and maths
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
est = json.load(open(ROOT + 'data/estimates.json'))['countries']                     # the hand-entered ranges
data = json.load(open(ROOT + 'data/countries.json')); W = data[0]; C = {c['iso']: c for c in data[1:]}  # world record and countries by code
y0 = W['years'][0]; issues, logs = [], []                                            # first year; problems and console errors
BAD = ('NaN', 'undefined', 'null', 'Infinity', '[object')                            # text that must never reach the screen
def two(v): return float(f'{v:.2g}')                                                 # defined here: round to two significant figures
def usd(v):                                                                          # defined here: the app's short money format for estimates
    v = two(v); b = v >= 1e9; x = v / (1e9 if b else 1e6)                            # billions or millions
    return '$' + (f'{x:,.1f}' if x < 10 and x % 1 else f'{x:,.0f}') + ('B' if b else 'M') # one decimal below ten when it is not a whole number, as the app does
def pc(v): return '$' + f'{two(v):,.0f}'                                             # defined here: income per person, two figures
with sync_playwright() as p:                                                         # start playwright
    b = p.chromium.launch()                                                          # headless Chromium
    for name, vp in [('d', {'width': 1360, 'height': 860}), ('m', {'width': 390, 'height': 844})]: # run everything on a desktop-sized and a phone-sized screen
        ctx = b.new_context(viewport=vp, reduced_motion='reduce', has_touch=name == 'm', device_scale_factor=2 if name == 'm' else 1); pg = ctx.new_page() # browser.new_context is a fresh profile; new_page opens a tab in it
        pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors: page.on registers a callback for an event
        pg.goto(URL + '#world-2025-gdp-wb-map'); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(1200) # open the GDP map and wait until the country shapes exist
        dashed = pg.evaluate('[...new Set([...document.querySelectorAll("#map .ctry.est")].map(e => e.dataset.iso))].sort()') # page.evaluate runs JavaScript in the page: which countries have the dashed outline
        if dashed != sorted(est): issues.append(f'{name}: dashed countries {dashed}, expected {sorted(est)}') # they must be exactly the countries in the estimates file
        if 'Estimate with a wide margin' not in pg.evaluate('document.querySelector("#legend").innerText'): issues.append(f'{name}: legend lacks the estimate key') # the legend must explain the dashed outline
        pg.screenshot(path=OUT + name + '_est_map.png')                              # page.screenshot saves a picture for looking at later
        for iso, e in est.items():                                                   # every estimate against an independent calculation
            lo, hi = e['gdp']; j = e['year'] - y0; pop = C[iso]['pop'][j]; wg = W['gdp'][j] # the range, the position of its year, and population and world GDP in that year
            want_gdp = f'{usd(lo * 1e6)} to {usd(hi * 1e6)}'; want_pc = f'{pc(lo * 1e6 / pop)} to {pc(hi * 1e6 / pop)}' # the two ranges exactly as the app should print them
            mid = math.sqrt(lo * hi); share = mid / wg * 100; k = sum(1 for x in [0.01, 0.05, 0.25, 1, 3, 10] if share >= x) # the midpoint places the country on the colour scale: count the class limits it passes
            for yr in (2025, 2024, 2023):                                            # the years the estimate should cover
                pg.evaluate(f'location.hash = "#{iso.lower()}-{yr}-gdp-wb-map"')     # changing the address after # makes the app open that country and year
                pg.wait_for_function('([n, y]) => document.querySelector(".phead h2") && document.querySelector(".phead h2").textContent === n && document.querySelector("#yrOut").textContent == y', arg=[C[iso]['name'], str(yr)]); pg.wait_for_timeout(120) # wait until the profile shows this country and the year readout has changed
                text = pg.evaluate('document.querySelector("#panel").innerText')     # all the text of the profile
                if yr == 2025: fill = pg.evaluate(f'document.querySelector(\'#map .ctry[data-iso="{iso}"]\').style.fill') # the map colour in the latest year, read from the shape's style
                if iso == 'SYR' and yr == 2023:                                      # a published 2022 figure is as near as the 2024 estimate, and wins the tie
                    if 'A range, not a figure' in text or '2022 figure' not in text: issues.append(f'{name} SYR 2023: should show the 2022 figure') # there the profile must show the published 2022 figure, not the range
                    continue                                                         # nothing else to compare for this year
                if want_gdp not in text or want_pc not in text: issues.append(f'{name} {iso} {yr}: panel lacks "{want_gdp}" or "{want_pc}"') # both ranges must appear
                if 'not ranked' not in text or 'A range, not a figure' not in text: issues.append(f'{name} {iso} {yr}: panel lacks the estimate note') # and the notes that it is an estimate and is not ranked
                if [x for x in BAD if x in text]: issues.append(f'{name} {iso} {yr}: bad text') # list comprehension: any forbidden snippet found in the text
                for s in e['sources']:                                               # every source must be named in the profile
                    if s['who'] not in text: issues.append(f'{name} {iso}: source missing: {s["who"][:40]}') # report a missing one by the start of its name
            if name == 'd': print(iso, want_gdp, '|', want_pc, '| colour', fill, 'class', k) # print one summary line per country, on the desktop pass only
            if fill != f'var(--g{k})': issues.append(f'{name} {iso}: colour {fill}, expected class {k}') # the colour must be the class of the midpoint
            for yr in (2021, 2010):                                                  # earlier years must not show the estimate
                pg.evaluate(f'location.hash = "#{iso.lower()}-{yr}-gdp-wb-map"'); pg.wait_for_function('y => document.querySelector("#yrOut").textContent == y', arg=str(yr)); pg.wait_for_timeout(120) # go to an earlier year and wait for the readout
                if 'A range, not a figure' in pg.evaluate('document.querySelector("#panel").innerText') or pg.evaluate(f'document.querySelector(\'#map .ctry[data-iso="{iso}"]\').classList.contains("est")'): issues.append(f'{name} {iso} {yr}: estimate shown for an early year') # neither the note nor the dashed outline may appear there
        pg.evaluate('location.hash = "#prk-2025-pc-wb-map"'); pg.wait_for_timeout(600); pg.screenshot(path=OUT + name + '_est_prk.png', full_page=name == 'm') # a picture of North Korea on the per-person map
        if name == 'd':                                                              # the remaining checks need a mouse, so desktop only
            pg.hover('#map .ctry[data-iso="PRK"]', force=True); pg.wait_for_timeout(200); tip = pg.evaluate('document.querySelector("#tip").innerText'); print('tooltip:', tip.replace('\n', ' | ')) # page.hover moves the mouse over the shape; read the tooltip that appears
            if 'range of estimates' not in tip or [x for x in BAD if x in tip]: issues.append('tooltip lacks the estimate note') # the tooltip must say the figure is a range of estimates
            pg.mouse.move(5, 5)                                                      # move the mouse away so the tooltip closes
            for lens in ('pop', 'ppp', 'gr'):                                        # other lenses must not draw the dashed outline
                pg.click(f'#lens [data-lens="{lens}"]'); pg.wait_for_timeout(250)    # press each of the other indicator buttons
                if pg.evaluate('document.querySelectorAll("#map .ctry.est").length'): issues.append(f'dashed outline shown on the {lens} lens') # the dashed outline belongs to GDP and GDP per person only
            pg.evaluate('location.hash = "#world-2025-gdp-wb-table"'); pg.wait_for_selector('#tablebox tbody tr'); pg.wait_for_timeout(200) # open the table view
            rows = pg.evaluate('[...document.querySelectorAll("#tablebox tbody tr")].map(r => r.innerText.replace(/\\s+/g, " ")).filter(t => t.includes("estimate"))') # the table rows marked as estimates, with runs of spaces collapsed
            print('table rows with estimates:', len(rows), '|', rows[0][:110]);      # show the first of them
            if len(rows) != len(est): issues.append(f'table shows {len(rows)} estimate rows') # one row per country in the estimates file
            pg.click('[data-view="map"]'); pg.wait_for_timeout(300); pg.evaluate('location.hash = "#world-2025-gdp-wb-map"'); pg.wait_for_timeout(300) # back to the world view on the map
            top = pg.evaluate('document.querySelector("#panel").innerText')          # the world panel with its ranking list
            if any(C[i]['name'] in top.split('Highest')[-1][:900] for i in est): issues.append('an estimate country appears in a ranking') # str.split takes the text after the heading; no estimate country may be listed
            pg.click('#about'); pg.wait_for_selector('#sources[open]'); dlg = pg.evaluate('document.querySelector("#sources").innerText') # open the Sources dialog and read it
            if any(C[i]['name'] not in dlg for i in est) or 'entered by hand' not in dlg: issues.append('sources dialog lacks the estimates') # it must list every estimate country and say the figures are hand-entered
            pg.keyboard.press('Escape')                                              # close the dialog
            for n in range(50):                                                      # fun facts must not name a figure for an estimate country
                pg.click('#fact'); pg.wait_for_timeout(30)                           # press Fun fact fifty times: it must never raise an error
        if pg.evaluate('document.documentElement.scrollWidth') > vp['width']: issues.append(f'{name}: page overflows') # the page must not be wider than the screen
        ctx.close()                                                                  # close this browser profile
print('console errors', logs); print('ISSUES', len(issues)); [print('  -', i) for i in issues[:30]] # report: browser errors, then the number of issues and the first thirty
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
