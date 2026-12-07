import json, sys                                                                     # standard library: JSON and arguments
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
idx = json.load(open(ROOT + 'data/regions/index.json'))['countries']  # countries that have regions
issues, logs = [], []                                                                # problems found and console errors
STATE = '''() => { const m = document.querySelector("#map"), rg = [...m.querySelectorAll(".rgn")];
  return {tab: (document.querySelector('.tabs [aria-selected="true"]') || {}).textContent, tabs: [...document.querySelectorAll(".tabs button")].map(b => b.textContent),
    shapes: rg.length, drawn: rg.filter(e => (e.getAttribute("d") || "").length > 10).length, grey: rg.filter(e => e.style.fill.includes("nodata")).length,
    rows: document.querySelectorAll(".rlist li").length, lede: (document.querySelector(".rlede") || {}).textContent || "", card: !!document.querySelector(".rcard"),
    split: m.querySelectorAll(".ctry.split").length, sw: document.documentElement.scrollWidth, text: document.querySelector("#panel").innerText}; }'''  # what the Regions tab shows
with sync_playwright() as p:                                                         # start playwright
    b = p.chromium.launch()                                                          # headless Chromium
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce'); pg = ctx.new_page()  # desktop, instant animations
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors: page.on registers a callback for an event
    pg.goto(URL + '#deu-2024-pop-wb-map'); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_selector('.tabs button'); pg.wait_for_timeout(500) # open Germany and wait for its tabs
    pg.click('.tabs button:has-text("Regions")'); pg.wait_for_selector('.rlist li'); pg.wait_for_timeout(300) # open the Regions tab and wait for the list
    for iso, info in idx.items():                                                    # every country with regions, on the flat map
        pg.evaluate(f'location.hash = "#{iso.lower()}-2024-pop-wb-map"')             # open the country through its link; the Regions tab stays selected
        try: pg.wait_for_function(f'document.querySelectorAll(".rlist li").length === {info["n"]} && document.querySelectorAll("#map .rgn").length === {info["n"]}', timeout=8000) # wait until the list and the map both hold the expected number of regions
        except Exception: issues.append(f'{iso}: regions did not appear'); continue  # if that never happens, report and move on
        st = pg.evaluate(STATE)                                                      # the STATE script above summarises what is on screen
        if st['tab'] != 'Regions': issues.append(f'{iso}: tab is {st["tab"]}')       # the Regions tab must still be the open one
        if st['drawn'] != info['n']: issues.append(f'{iso}: {st["drawn"]} of {info["n"]} shapes drawn') # every region needs a drawn outline
        if st['grey'] > info['n'] * 0.2: issues.append(f'{iso}: {st["grey"]} regions without colour') # at most a fifth may be without a colour
        if not st['split']: issues.append(f'{iso}: country not marked as split')     # the country itself must be marked as split into regions
        for bad in ('NaN', 'undefined', 'null', 'Infinity'):                         # text that must never reach the screen
            if bad in st['text']: issues.append(f'{iso}: "{bad}" in the panel')      # report forbidden text found in the panel
        pg.click('.rlist li:first-child button'); pg.wait_for_timeout(40)            # open the first region's card
        card = pg.evaluate('(document.querySelector(".rcard") || {}).innerText || ""') # the card that opens when a region is clicked
        if not card: issues.append(f'{iso}: no card after clicking a region')        # there must be one
        for bad in ('NaN', 'undefined', 'null', 'Infinity'):                         # the same forbidden snippets
            if bad in card: issues.append(f'{iso}: "{bad}" in the region card: {card[:80]!r}') # must not appear in the card either
        if pg.evaluate('document.querySelectorAll("#map .rgn.sel").length') != 1: issues.append(f'{iso}: selected region not outlined') # exactly one region carries the selected outline
        pg.click('.rcard .btn'); pg.wait_for_timeout(20)                             # close the card
    print('flat map: countries checked', len(idx))                                   # summary line
    pg.evaluate('location.hash = "#usa-2024-pop-wb-map"'); pg.wait_for_function('document.querySelectorAll("#map .rgn").length === 51'); pg.wait_for_timeout(400) # the United States, for a closer look
    pg.screenshot(path=OUT + 'usa.png')                                              # a picture of it
    box = pg.locator('#map .rgn[data-rid="US48"]').bounding_box()                    # Texas on the map
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.wait_for_timeout(200) # move the mouse to the middle of Texas
    tip = pg.evaluate('document.querySelector("#tip").hidden ? "" : document.querySelector("#tip").innerText'); print('tooltip:', tip.replace('\n', ' | ')[:120]) # read the tooltip, if one is showing
    if 'Texas' not in tip: issues.append('hovering Texas did not show its tooltip')  # it must name Texas
    pg.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.wait_for_timeout(300) # click Texas
    card = pg.evaluate('(document.querySelector(".rcard") || {}).innerText || ""'); print('card:', card.replace('\n', ' | ')[:330]) # read the card that opens
    if 'Texas' not in card or pg.evaluate('location.hash') != '#usa-2024-pop-wb-map': issues.append('clicking Texas did not open its card or changed the country') # it must be Texas's card, and the address must still name the country
    pg.screenshot(path=OUT + 'usa_texas.png')                                        # a picture of it
    for k in ('GDP', 'People', 'Per person'):                                        # the three orderings
        pg.click(f'.panel h3 .seg button:has-text("{k}")'); pg.wait_for_timeout(60)  # press each ordering button above the list
        print('  order by', k, '->', pg.evaluate('[...document.querySelectorAll(".rlist li .nm")].slice(0, 3).map(e => e.textContent)')) # print the first three regions in that order
    pg.evaluate('location.hash = "#usa-1970-pop-wb-map"'); pg.wait_for_timeout(300); print('1970:', pg.evaluate(STATE)['lede']) # a year before the regional figures begin: the note under the tab explains
    pg.evaluate('location.hash = "#usa-2010-pop-wb-map"'); pg.wait_for_timeout(300); print('2010:', pg.evaluate(STATE)['lede']) # a year inside their range
    pg.click('.tabs button:has-text("Overview")'); pg.wait_for_timeout(200)          # leave the Regions tab
    st = pg.evaluate(STATE)                                                          # what is on screen now
    if st['shapes'] or st['split']: issues.append('regions stayed on the map after leaving the tab') # the regions must be gone from the map
    if not pg.evaluate('!!document.querySelector(".chip.go")'): issues.append('no shortcut to regions on the overview') # the overview must offer a shortcut back to them
    pg.click('.chip.go'); pg.wait_for_function('document.querySelectorAll("#map .rgn").length === 51') # use the shortcut and wait for the 51 regions
    pg.evaluate('location.hash = "#ken-2024-pop-wb-map"'); pg.wait_for_timeout(300); st = pg.evaluate(STATE)   # a country without regions
    if 'Regions' in st['tabs'] or st['shapes']: issues.append('Kenya shows regions it does not have') # Kenya has no regional figures, so no tab and no shapes
    pg.evaluate('location.hash = "#fra-2024-pop-wb-globe"'); pg.wait_for_function('document.querySelectorAll("#map .rgn").length === 18'); pg.wait_for_timeout(500) # France on the globe
    st = pg.evaluate(STATE)                                                          # what is on screen
    if st['drawn'] < 13: issues.append(f'globe: only {st["drawn"]} French regions drawn') # most of its 18 regions are on the near side
    pg.screenshot(path=OUT + 'fra_globe.png')                                        # a picture of it
    box = pg.locator('#map').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2 # the centre of the map
    d0 = pg.evaluate('document.querySelector("#map .rgn").getAttribute("d")')        # one region's outline before turning the globe
    pg.mouse.move(cx, cy + 150); pg.mouse.down(); pg.mouse.move(cx + 120, cy + 170, steps=8); pg.mouse.up(); pg.wait_for_timeout(300) # drag to turn the globe
    if pg.evaluate('document.querySelector("#map .rgn").getAttribute("d")') == d0: issues.append('regions did not turn with the globe') # the outline must have moved with it
    for v in ('table', 'map', 'bubbles', 'globe', 'map'):                            # hop between views with regions open
        pg.click(f'[data-view="{v}"]'); pg.wait_for_timeout(350); st = pg.evaluate(STATE) # press each view button
        if v in ('map', 'globe') and st['shapes'] != 18: issues.append(f'{v}: regions missing after switching views') # the map and the globe show the regions
        if v in ('table', 'bubbles') and st['shapes']: issues.append(f'{v}: regions left on a hidden map') # the table and the bubbles must not
    for iso in ('DEU', 'CHN', 'IND', 'BRA', 'RUS', 'JPN', 'GBR', 'NOR', 'POL'):      # pictures for a visual check
        pg.evaluate(f'location.hash = "#{iso.lower()}-2024-pop-wb-map"'); pg.wait_for_function(f'document.querySelectorAll("#map .rgn").length === {idx[iso]["n"]}'); pg.wait_for_timeout(500) # open a few more countries
        pg.screenshot(path=OUT + iso.lower() + '.png')                               # and photograph each
    ctx.close()                                                                      # close this browser profile
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, has_touch=True, is_mobile=True, reduced_motion='reduce'); pg = ctx.new_page() # a phone-sized profile with touch
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors
    pg.goto(URL + '#deu-2024-pop-wb-map'); pg.wait_for_selector('.tabs button'); pg.wait_for_timeout(500) # open Germany on the phone
    pg.tap('.tabs button:has-text("Regions")'); pg.wait_for_selector('.rlist li'); pg.wait_for_timeout(500) # tap the Regions tab
    st = pg.evaluate(STATE); print('phone: tabs', st['tabs'], 'scrollWidth', st['sw'], 'tab bar width', pg.evaluate('document.querySelector(".tabs").scrollWidth + "/" + document.querySelector(".tabs").clientWidth')) # print the tabs, the page width and the tab bar's widths
    if st['sw'] > 390: issues.append('phone page scrolls sideways with regions open') # the page must not scroll sideways
    pg.evaluate('window.scrollTo(0, 0)'); pg.screenshot(path=OUT + 'phone_map.png')  # scroll to the top and photograph the map
    box = pg.locator('#map .rgn[data-rid="DE2"]').bounding_box(); pg.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.wait_for_timeout(500) # tap the middle of Bavaria
    card = pg.evaluate('(document.querySelector(".rcard") || {}).innerText || ""')   # the card that opens
    if 'Bavaria' not in card: issues.append('phone: tapping Bavaria did not open its card') # it must be Bavaria's
    pg.screenshot(path=OUT + 'phone_card.png')                                       # a picture of it
    ctx.close()                                                                      # close this browser profile
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, color_scheme='dark', device_scale_factor=2, reduced_motion='reduce'); pg = ctx.new_page() # a profile with the dark colour scheme
    pg.goto(URL + '#ita-2024-pop-wb-map'); pg.wait_for_selector('.tabs button'); pg.wait_for_timeout(400); pg.click('.tabs button:has-text("Regions")'); pg.wait_for_function('document.querySelectorAll("#map .rgn").length === 21'); pg.wait_for_timeout(500) # open Italy's regions
    pg.click('.rlist li:nth-child(1) button'); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'ita_dark.png'); ctx.close() # click the first region, photograph it, close the profile
    print('ISSUES', len(issues)); [print('  ', i) for i in issues[:30]]              # report the number of issues and the first thirty
    print('LOGS', len(logs), logs[:5])                                               # and the browser's errors
    b.close()                                                                        # close the browser
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
