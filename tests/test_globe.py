import json                                                                          # standard library: read the data file
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
issues, logs = [], []                                                                # problems found and console errors
recs = json.load(open(ROOT + 'data/countries.json'))         # json.load: the app's own data
isos = [r['iso'] for r in recs[1:] if r.get('iso') and not r.get('union')]               # every place code
STATE = '''() => { const m = document.querySelector("#map"), sp = m.querySelector(".sphere").getBBox(), sel = [...m.querySelectorAll(".ctry.sel")].filter(e => e.getAttribute("d")), dot = m.querySelector(".dot.sel");
  let box = null; for (const e of sel) { const b = e.getBBox(); if (!box || b.width * b.height > box.width * box.height) box = b; }
  const dotOn = dot && dot.style.display !== "none"; return {w: m.clientWidth, h: m.clientHeight, R: sp.width / 2, shown: m.querySelectorAll(".ctry[d]:not([d=''])").length, sel: sel.length,
    cx: box ? box.x + box.width / 2 : dotOn ? +dot.getAttribute("cx") : null, cy: box ? box.y + box.height / 2 : dotOn ? +dot.getAttribute("cy") : null, hash: location.hash, title: document.querySelector("#panel h2").textContent}; }'''  # summary of what the globe shows
def touch(cdp, kind, pts):                                                           # defined here: send a raw touch event
    cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': j} for j, (x, y) in enumerate(pts)]}) # CDP is Chrome's own control channel; this sends finger positions as a raw touch event
names = {r['iso']: r['name'] for r in recs[1:]}                                      # dict comprehension: place code -> the name its profile is headed with
SHOWN = '''name => { const m = document.querySelector("#map"), h = document.querySelector("#panel h2"), dot = m.querySelector(".dot.sel");
  return !!h && h.textContent === name && ([...m.querySelectorAll(".ctry.sel")].some(e => e.getAttribute("d")) || (!!dot && dot.style.display !== "none")); }'''  # true once the named profile is open and something on the globe is marked as selected
with sync_playwright() as p:                                                         # start playwright
    b = p.chromium.launch()                                                          # headless Chromium
    # ---- desktop: every country, mouse behaviour, history, themes ----
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce'); pg = ctx.new_page()  # reduced motion makes the fly-to instant
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors: page.on registers a callback for an event
    pg.goto(URL + '#world-2025-pop-wb-globe'); pg.wait_for_selector('#map.globe .ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(700) # open the globe view and wait for the shapes
    far = 0                                                                          # how many countries did not end up near the centre
    for iso in isos:                                                                 # open every country through its link
        pg.evaluate(f'location.hash = "#{iso.lower()}-2025-pop-wb-globe"')           # open each country through its link
        try: pg.wait_for_function(SHOWN, arg=names[iso], timeout=3000)               # wait until its profile is open and its shape or dot carries the selected outline; a fixed pause was too short on a slow machine
        except Exception: pass                                                       # if that never happens the check below reports it
        pg.wait_for_timeout(40)                                                      # a moment for the globe to finish turning
        st = pg.evaluate(STATE)                                                      # the STATE script above reports where the selected shape sits
        if st['cx'] is None: issues.append(f'{iso}: nothing marked as selected on the globe'); continue # nothing has the selected outline: report and move on
        off = ((st['cx'] - st['w'] / 2) ** 2 + (st['cy'] - st['h'] / 2) ** 2) ** .5   # distance of the country from the centre of the view
        if off > st['R'] * 0.75 + 40: far += 1; issues.append(f'{iso}: selected but {round(off)}px from the centre (R {round(st["R"])})') # the globe should have turned to bring the country near the centre
    print('desktop: countries opened', len(isos), 'far from centre', far)            # summary line
    pg.evaluate('location.hash = "#world-2025-pop-wb-globe"'); pg.wait_for_timeout(200); pg.click('#zreset'); pg.wait_for_timeout(300) # back to the world and the home position
    box = pg.locator('#map').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2 # bounding_box is the map's rectangle on the page; cx, cy is its centre
    s0 = pg.evaluate(STATE)                                                          # the globe's state before any interaction
    pg.mouse.click(cx, cy + 40); pg.wait_for_timeout(300); s1 = pg.evaluate(STATE)   # a plain click should open the country under it
    if s1['hash'].startswith('#world'): issues.append('click on the globe selected nothing: ' + s1['hash']) # a click on the globe must select the country under it
    print('click selected', s1['title'])                                             # say which
    pg.keyboard.press('Escape'); pg.wait_for_timeout(200)                            # Escape returns to the world view
    pg.mouse.move(cx, cy + 40); pg.mouse.down(); pg.mouse.move(cx + 200, cy + 90, steps=12); pg.mouse.up(); pg.wait_for_timeout(400); s2 = pg.evaluate(STATE) # press, drag 200 pixels and release: this should turn the globe
    if not s2['hash'].startswith('#world'): issues.append('a drag ended up selecting a country: ' + s2['hash']) # and must not count as a click on a country
    d0 = pg.evaluate('document.querySelector(".ctry[data-iso=BRA]").getAttribute("d").slice(0, 40)') # Brazil's outline before zooming, for comparison
    pg.mouse.move(cx, cy); pg.mouse.wheel(0, -900); pg.wait_for_timeout(500); s3 = pg.evaluate(STATE) # turn the mouse wheel over the centre to zoom in
    if not s3['R'] > s0['R'] * 1.5: issues.append(f'wheel did not zoom the globe: {s0["R"]} -> {s3["R"]}') # the sphere's radius should have grown by at least half
    pg.click('#zout'); pg.wait_for_timeout(300); pg.click('#zin'); pg.wait_for_timeout(300); pg.click('#zreset'); pg.wait_for_timeout(300); s4 = pg.evaluate(STATE) # zoom out, zoom in, then the home button
    if abs(s4['R'] - s0['R']) > 2: issues.append(f'home button did not restore the size: {s0["R"]} vs {s4["R"]}') # the home button must restore the original size
    print('sizes', round(s0['R']), round(s3['R']), round(s4['R']), 'shapes shown at home', s4['shown']) # print the three radii and the number of shapes drawn
    pg.set_viewport_size({'width': 1000, 'height': 700}); pg.wait_for_timeout(500); s5 = pg.evaluate(STATE) # make the window smaller
    if not (20 < s5['R'] < 520): issues.append('globe did not follow the window size') # the globe must have been resized to fit
    pg.set_viewport_size({'width': 1360, 'height': 860}); pg.wait_for_timeout(400)   # restore the window
    pg.evaluate('location.hash = "#sun-1900-gdp-mp-globe"'); pg.wait_for_timeout(500); s6 = pg.evaluate(STATE); print('union on globe:', s6['title'], 'selected shapes', s6['sel']) # the former USSR on the globe in 1900
    if s6['sel'] < 5: issues.append('the Soviet Union did not light up its members on the globe') # its member states should all be outlined
    pg.screenshot(path=OUT + 't_union.png')                                          # a picture of it
    pg.evaluate('location.hash = "#ind-2025-pc-wb-globe"'); pg.wait_for_timeout(400); pg.screenshot(path=OUT + 't_india_pc.png') # a picture of India on the per-person lens
    for v in ('map', 'bubbles', 'table', 'globe', 'map', 'globe'):                   # hop between the views
        pg.click(f'[data-view="{v}"]'); pg.wait_for_timeout(350)                     # press each view button in turn
        st = pg.evaluate('[document.querySelector("#map").hidden, document.querySelector("#map").classList.contains("globe"), document.querySelectorAll("#map .ctry[d]:not([d=\'\'])").length, !!document.querySelector("#map g").getAttribute("transform")]') # is the map hidden, is it in globe mode, and how many shapes are drawn
        if v == 'map' and (st[0] or st[1] or st[2] < 235): issues.append(f'flat map wrong after switching: {st}') # the flat map draws every country
        if v == 'globe' and (st[0] or not st[1] or st[2] < 20): issues.append(f'globe wrong after switching: {st}') # the globe draws only the near side
    pg.click('[data-view="map"]'); pg.wait_for_timeout(300); pg.mouse.move(cx, cy); pg.mouse.wheel(0, -500); pg.wait_for_timeout(400) # back on the flat map, turn the wheel
    if 'scale' not in (pg.evaluate('document.querySelector("#map g").getAttribute("transform")') or ''): issues.append('flat map no longer zooms after visiting the globe') # the flat map must still zoom after a visit to the globe
    ctx.close()                                                                      # close this browser profile
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, color_scheme='dark', device_scale_factor=2); pg = ctx.new_page() # a second profile with the dark colour scheme and a sharp screen
    pg.on('pageerror', lambda e: logs.append(str(e)))                                # collect uncaught errors
    pg.goto(URL + '#world-2025-gdp-wb-globe'); pg.wait_for_selector('#map.globe .ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900); pg.screenshot(path=OUT + 't_dark.png'); ctx.close() # open the globe in dark mode and photograph it
    # ---- phone: touch ----
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, has_touch=True, is_mobile=True); pg = ctx.new_page() # a phone-sized profile with touch
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors
    pg.goto(URL + '#world-2025-pop-wb-globe'); pg.wait_for_selector('#map.globe .ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the globe on the phone
    print('phone scrollWidth', pg.evaluate('[innerWidth, document.documentElement.scrollWidth]'), 'search box', pg.evaluate('document.querySelector("#q").clientWidth')) # print the window width, the page width and the search box width
    if pg.evaluate('document.documentElement.scrollWidth') > 390: issues.append('phone page scrolls sideways in the globe view') # the page must not scroll sideways
    pg.screenshot(path=OUT + 't_phone.png')                                          # a picture of the phone layout
    box = pg.locator('#map').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2; cdp = ctx.new_cdp_session(pg) # the centre of the map, and a CDP session for raw touch events
    a0 = pg.evaluate(STATE); y0 = pg.evaluate('scrollY')                             # the globe's state and the page's scroll position before touching
    touch(cdp, 'touchStart', [(cx, cy)])                                             # one finger down at the centre
    for j in range(1, 13): touch(cdp, 'touchMove', [(cx - j * 10, cy + j * 4)]); pg.wait_for_timeout(16) # drag it left and down in twelve small steps
    touch(cdp, 'touchEnd', []); pg.wait_for_timeout(400)                             # lift the finger
    a1 = pg.evaluate(STATE); far_side = pg.evaluate('document.querySelector(".ctry[data-iso=USA]").getAttribute("d") === ""') # the state after the drag; the United States should now be on the far side
    print('one finger: shapes', a0['shown'], '->', a1['shown'], 'page moved', pg.evaluate('scrollY') - y0, 'selection', a1['hash']) # summary line
    if a1['shown'] == a0['shown'] and pg.evaluate('document.querySelector(".ctry[data-iso=IND]").getAttribute("d")') == '': issues.append('one-finger drag did not turn the globe') # the globe must have turned
    if not a1['hash'].startswith('#world'): issues.append('one-finger drag selected a country') # and no country may have been selected by the drag
    touch(cdp, 'touchStart', [(cx - 40, cy), (cx + 40, cy)])                         # two fingers down, 80 pixels apart
    for j in range(1, 11): touch(cdp, 'touchMove', [(cx - 40 - j * 7, cy), (cx + 40 + j * 7, cy)]); pg.wait_for_timeout(16) # move them apart in ten steps: a pinch outwards
    touch(cdp, 'touchEnd', []); pg.wait_for_timeout(400); a2 = pg.evaluate(STATE)    # lift both fingers
    print('pinch: radius', round(a1['R']), '->', round(a2['R']))                     # summary line
    if not a2['R'] > a1['R'] * 1.8: issues.append('pinch did not zoom the globe')    # the radius should have nearly doubled
    pg.screenshot(path=OUT + 't_phone_pinched.png')                                  # a picture of the zoomed globe
    pg.touchscreen.tap(cx, cy); pg.wait_for_timeout(500); a3 = pg.evaluate(STATE); print('tap opened', a3['title']) # a tap should open the country under the finger
    if a3['hash'].startswith('#world'): issues.append('tap on the globe selected nothing') # report if it did not
    ctx.close()                                                                      # close this browser profile
    print('ISSUES', len(issues)); [print(' ', i) for i in issues[:25]]               # report the number of issues and the first twenty-five
    print('LOGS', len(logs), logs[:5])                                               # and the browser's errors
    b.close()                                                                        # close the browser
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
