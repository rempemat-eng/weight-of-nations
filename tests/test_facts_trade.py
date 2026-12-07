import json                                                                          # standard library: JSON
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
trade = json.load(open(ROOT + 'data/trade.json'))['countries']  # countries with trade partners
issues, logs = [], []                                                                # problems found and console errors
names = {c['iso']: c['name'] for c in json.load(open(ROOT + 'data/countries.json'))[1:]}  # code -> display name
BAD = ('NaN', 'undefined', 'null', 'Infinity', '[object')                            # text that must never reach the screen
def bad(text): return [b for b in BAD if b in text]                                  # defined here: which forbidden snippets a text contains
with sync_playwright() as p:                                                         # start playwright
    b = p.chromium.launch()                                                          # headless Chromium
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce'); pg = ctx.new_page()  # desktop, instant animations
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors: page.on registers a callback for an event
    pg.goto(URL); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the app and wait for the country shapes
    print('start: insight hidden', pg.evaluate('document.querySelector("#insight").hidden'), '| hint shown', pg.evaluate('!document.querySelector("#maphint").hidden')) # at the start the fact card is hidden and the hint is shown
    pg.screenshot(path=OUT + 'start.png')                                            # a picture of the starting screen
    # ---- fun facts: walk through the whole deck ----
    seen = []                                                                        # every fact text shown
    pg.click('#fact'); pg.wait_for_timeout(150)                                      # press Fun fact once to open the card
    for n in range(60):                                                              # more clicks than there are facts
        st = pg.evaluate('''() => ({text: document.querySelector("#insight .lead").textContent, sub: (document.querySelector("#insight .sub") || {}).textContent || "", src: (document.querySelector("#insight .fsrc") || {}).textContent || "",
            lit: document.querySelectorAll("#map .ctry:not(.dim)[data-iso]").length, dim: document.querySelectorAll("#map .ctry.dim").length})''') # the JavaScript above reads the fact, its detail and source, and counts lit and dimmed countries
        if st['text'] not in [s['text'] for s in seen]: seen.append(st)              # keep each distinct fact once
        if bad(st['text'] + st['sub']): issues.append(f'fact has bad text: {st["text"]} {st["sub"]}') # no forbidden text in the fact or its detail
        if st['dim'] < 20 or st['lit'] < 1: issues.append(f'fact does not highlight: {st["text"]} lit {st["lit"]} dim {st["dim"]}') # a fact must light up at least one country and dim the rest
        pg.click('#insight button:has-text("Another")'); pg.wait_for_timeout(40)     # ask for another fact
    print('facts seen', len(seen))                                                   # how many different facts appeared
    for s in seen: print('   ', s['text'], '|', s['sub'][:90], '|', s['src'], '| lit', s['lit']) # list them with their detail, source and number of countries lit
    pg.screenshot(path=OUT + 'fact.png')                                             # a picture of the last fact
    pg.click('#insight button:has-text("Close")'); pg.wait_for_timeout(150)          # close the card
    if pg.evaluate('document.querySelectorAll("#map .ctry.dim").length') or not pg.evaluate('document.querySelector("#insight").hidden'): issues.append('closing the fact left a highlight or the card') # closing must clear the highlight and hide the card
    # ---- trade: every country ----
    pg.evaluate('location.hash = "#deu-2025-pop-wb-map"'); pg.wait_for_selector('.tabs button:has-text("Trade")'); pg.click('.tabs button:has-text("Trade")'); pg.wait_for_selector('.rlist.trade li'); pg.wait_for_timeout(300) # open Germany and its Trade tab
    for iso in trade:                                                                # open each country's trade tab through its link
        pg.evaluate(f'location.hash = "#{iso.lower()}-2025-pop-wb-map"')             # open the country through its link; the Trade tab stays selected
        try: pg.wait_for_function('([name, y]) => document.querySelector(".phead h2") && document.querySelector(".phead h2").textContent === name && document.querySelectorAll(".rlist.trade li").length > 0 && document.querySelector("#legend").textContent.includes("exported by") && document.querySelector("#legend").textContent.includes(name)', arg=[names[iso], 0], timeout=5000) # wait for its name, its partner list and a legend that names it
        except Exception: issues.append(f'{iso}: trade tab did not appear'); continue # if that never happens, report and move on
        pg.wait_for_timeout(15)                                                      # a moment for the lines to be drawn
        st = pg.evaluate('''() => ({text: document.querySelector("#panel").innerText, rows: document.querySelectorAll(".rlist.trade li").length, lines: document.querySelectorAll("#map .flow").length,
            drawn: [...document.querySelectorAll("#map .flow")].filter(e => (e.getAttribute("d") || "").length > 8).length, heads: [...document.querySelectorAll("#map .fhead")].filter(e => !(e.getAttribute("transform") || "NaN").includes("NaN")).length,
            lit: document.querySelectorAll("#map .ctry.lit").length, tab: document.querySelector('.tabs [aria-selected="true"]').textContent})''') # the JavaScript above reads the panel and counts rows, flow lines, arrow heads and lit partners
        if st['tab'] != 'Trade': issues.append(f'{iso}: tab is {st["tab"]}')         # the Trade tab must still be the open one
        if bad(st['text']): issues.append(f'{iso}: {bad(st["text"])} in the trade panel') # no forbidden text in the panel
        if st['lines'] and (st['drawn'] != st['lines'] or st['heads'] != st['lines']): issues.append(f'{iso}: {st["drawn"]} lines and {st["heads"]} heads drawn of {st["lines"]}') # every flow line needs a drawn path and an arrow head
        if st['rows'] != len(trade[iso]['x']): issues.append(f'{iso}: {st["rows"]} rows, expected {len(trade[iso]["x"])}') # one row per partner in the data file
    print('trade: countries checked', len(trade))                                    # summary line
    pg.evaluate('location.hash = "#deu-2025-pop-wb-map"'); pg.wait_for_function('document.querySelector(".phead h2").textContent === "Germany"'); pg.wait_for_timeout(400) # back to Germany for a closer look
    print('DEU exports:', pg.evaluate('[...document.querySelectorAll(".rlist.trade li")].slice(0, 4).map(e => e.innerText.replace(/\\n/g, " "))'), '| tiles', pg.evaluate('[...document.querySelectorAll(".tiles.three .tile")].map(e => e.innerText.replace(/\\n/g, " "))')) # print its first four export partners and the totals
    pg.screenshot(path=OUT + 'trade_deu.png')                                        # a picture of Germany's exports
    pg.click('.panel h3 .seg button:has-text("Imports")'); pg.wait_for_timeout(200)  # switch to imports
    st = pg.evaluate('({cls: document.querySelector("#map .flow").getAttribute("class"), legend: document.querySelector("#legend").textContent, first: document.querySelector(".rlist.trade li").innerText})') # the line's class, the legend and the first partner after switching
    if ' m' not in st['cls'] or 'came from' not in st['legend']: issues.append(f'switching to imports did not update the map: {st}') # the lines must now be import lines and the legend must say so
    pg.screenshot(path=OUT + 'trade_deu_imports.png')                                # a picture of Germany's imports
    pg.click('.rlist.trade li:first-child button'); pg.wait_for_timeout(400)         # click the first partner in the list
    st = pg.evaluate('({name: document.querySelector(".phead h2").textContent, tab: document.querySelector(\'.tabs [aria-selected="true"]\').textContent})'); print('clicked first import partner ->', st) # which country is open now, and which tab
    if st['tab'] != 'Trade' or st['name'] == 'Germany': issues.append('clicking a partner did not open its trade') # it should be the partner, still on its Trade tab
    pg.evaluate('location.hash = "#usa-2025-pop-wb-globe"'); pg.wait_for_function('document.querySelector(".phead h2").textContent === "United States" && document.querySelectorAll("#map.globe .flow").length > 3'); pg.wait_for_timeout(700) # the United States on the globe
    st = pg.evaluate('({drawn: [...document.querySelectorAll("#map .flow")].filter(e => (e.getAttribute("d") || "").length > 8).length, heads: [...document.querySelectorAll("#map .fhead")].filter(e => e.style.display !== "none").length})'); print('globe USA:', st) # how many lines and arrow heads are drawn there
    if st['drawn'] < 3: issues.append('globe: trade lines missing')                  # at least a few must be on the near side
    pg.screenshot(path=OUT + 'trade_usa_globe.png')                                  # a picture of it
    for v in ('table', 'map', 'bubbles', 'globe', 'map'):                            # hop between views with trade open
        pg.click(f'[data-view="{v}"]'); pg.wait_for_timeout(350); n = pg.evaluate('document.querySelectorAll("#map .flow").length') # press each view button and count the flow lines
        if v in ('map', 'globe') and n < 3: issues.append(f'{v}: trade lines missing after switching views') # the map and the globe show them
        if v in ('table', 'bubbles') and n: issues.append(f'{v}: trade lines left on a hidden map') # the table and the bubbles must not
    pg.click('.tabs button:has-text("Overview")'); pg.wait_for_timeout(200)          # leave the Trade tab
    if pg.evaluate('document.querySelectorAll("#map .flow, #map .ctry.lit").length') or pg.evaluate('document.querySelector("#map").classList.contains("focus")'): issues.append('trade layer stayed after leaving the tab') # the lines, the lit partners and the dimming must all be gone
    if 'share of the world' not in pg.evaluate('document.querySelector("#legend").textContent'): issues.append('legend did not return to the lens') # and the legend must describe the indicator again
    pg.click('.tabs button:has-text("Regions")'); pg.wait_for_function('document.querySelectorAll("#map .rgn").length === 51'); pg.wait_for_timeout(300) # open the Regions tab and wait for the 51 United States regions
    if "Regions of" not in pg.evaluate('document.querySelector("#legend").textContent'): issues.append('legend did not switch to regions') # the legend must now describe the regions
    pg.screenshot(path=OUT + 'regions_usa_legend.png')                               # a picture of it
    pg.click('.tabs button:has-text("Trade")'); pg.wait_for_timeout(300)             # back to Trade
    if not pg.evaluate('document.querySelector("#map").classList.contains("focus")') or pg.evaluate('document.querySelectorAll("#map .rgn").length'): issues.append('regions to trade: layers mixed up') # trade dims the map again and the regions are removed
    pg.click('#fact'); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'fact_with_trade.png'); pg.click('#insight button:has-text("Close")') # a fun fact while trade is open: photograph it, then close it
    ctx.close()                                                                      # close this browser profile
    # ---- phone ----
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, has_touch=True, is_mobile=True, reduced_motion='reduce'); pg = ctx.new_page() # a phone-sized profile with touch
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors
    pg.goto(URL); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the app on the phone
    print('phone start scrollWidth', pg.evaluate('document.documentElement.scrollWidth')); pg.screenshot(path=OUT + 'phone_start.png') # print the page width and take a picture
    pg.tap('#fact'); pg.wait_for_timeout(300); pg.screenshot(path=OUT + 'phone_fact.png') # page.tap is a finger tap: open a fun fact
    if pg.evaluate('document.documentElement.scrollWidth') > 390: issues.append('phone: fact card makes the page scroll sideways') # the card must not make the page wider than the screen
    pg.tap('#insight button:has-text("Close")'); pg.wait_for_timeout(100)            # close the card
    box = pg.locator('#map .ctry[data-iso="BRA"]').first.bounding_box(); pg.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.wait_for_timeout(500) # tap the middle of Brazil on the map
    chip = pg.evaluate('document.querySelector("#selchip").hidden ? "" : document.querySelector("#selchip").innerText'); print('phone chip:', chip.replace('\n', ' ')) # the chip that names the selected country
    if 'Brazil' not in chip: issues.append('phone: no chip for the selected country') # it must say Brazil
    pg.screenshot(path=OUT + 'phone_selected.png')                                   # a picture of it
    pg.tap('#selchip'); pg.wait_for_timeout(500); print('after chip tap scrollY', pg.evaluate('Math.round(scrollY)')) # tapping the chip scrolls down to the profile
    pg.tap('.tabs button:has-text("Trade")'); pg.wait_for_selector('.rlist.trade li'); pg.wait_for_timeout(400) # open the Trade tab on the phone
    st = pg.evaluate('({sw: document.documentElement.scrollWidth, tabs: document.querySelector(".tabs").scrollWidth + "/" + document.querySelector(".tabs").clientWidth})'); print('phone trade', st) # page width, and the tab bar's full width against its visible width
    if st['sw'] > 390: issues.append('phone: trade tab makes the page scroll sideways') # the page must not scroll sideways
    pg.screenshot(path=OUT + 'phone_trade_panel.png'); pg.evaluate('window.scrollTo(0, 0)'); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'phone_trade_map.png') # pictures of the trade panel and of the map above it
    ctx.close()                                                                      # close this browser profile
    print('ISSUES', len(issues)); [print('  ', i) for i in issues[:30]]              # report the number of issues and the first thirty
    print('LOGS', len(logs), logs[:6])                                               # and the browser's errors
    b.close()                                                                        # close the browser
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
