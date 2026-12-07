import json, re, datetime, math                                                      # standard library: JSON, regular expressions, dates, maths
from zoneinfo import ZoneInfo                                                        # standard library: the system's copy of the IANA time zone database
import ephem                                                                         # package ephem: precise positions of the sun, as an independent check
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
data = json.load(open(ROOT + 'data/countries.json')); W, C = data[0], data[1:]       # world record and the countries
zones = json.load(open(ROOT + 'data/timezones.json'))['zones']                       # country -> zone names
src = open(ROOT + 'app.js').read()                                                   # the app's source, to lift one function out of it
issues, logs = [], []                                                                # problems found and console errors
BAD = ('NaN', 'undefined', 'null', 'Infinity', '[object')                            # text that must never reach the screen
def bad(text): return [b for b in BAD if b in text]                                  # defined here: forbidden snippets in a text
years = list(range(W['years'][0], W['years'][1] + 1)); last = len(years) - 1                                            # the year axis and its final position
def val(rec, key, i): return rec[key][i] if rec.get(key) and i < len(rec[key]) else None  # defined here: one figure or None
with sync_playwright() as p:                                                         # start playwright
    b = p.chromium.launch()                                                          # headless Chromium
    # ================= buying power =================
    ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce', timezone_id='Europe/London', service_workers='block'); pg = ctx.new_page() # a desktop profile in London time; the offline worker is blocked so requests can be intercepted
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors: page.on registers a callback for an event
    pg.goto(URL + '#world-2025-ppp-wb-map'); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the buying-power map through its link
    if pg.evaluate('document.querySelector("#lens [aria-pressed=true]").dataset.lens') != 'ppp': issues.append('hash did not select the buying power lens') # the link must have selected the buying-power button
    if not pg.evaluate('document.querySelector("#mapbox").classList.contains("space") && getComputedStyle(document.querySelector("#stars")).backgroundImage.startsWith("url(")'): issues.append('stage or stars missing at start') # the night-sky stage and its stars must be there from the start
    wp = W['ppp'][last]; n_checked = 0                                               # world buying power in the latest year
    for c in C:                                                                      # every country: tooltip figure must equal the data file
        v = val(c, 'ppp', last)                                                      # the figure in the data file
        if v is None or not pg.evaluate(f'!!document.querySelector(\'#map [data-iso="{c["iso"]}"]\')'): continue # skip places with no figure or no shape on the map
        pg.evaluate(f'location.hash = "#{c["iso"].lower()}-{years[last]}-ppp-wb-map"') # open the country through its link
        try: pg.wait_for_function('n => document.querySelector(".phead h2") && document.querySelector(".phead h2").textContent === n', arg=c['name'], timeout=4000) # wait until the profile's heading is its name
        except Exception: issues.append(f'{c["iso"]}: panel did not open'); continue # if it never is, report and move on
        text = pg.evaluate('document.querySelector("#panel").innerText')             # all the text of the profile
        if bad(text): issues.append(f'{c["iso"]}: bad text in panel {bad(text)}')    # no forbidden text
        buy = pg.evaluate('(document.querySelector(".callout.buy") || {}).textContent || ""') # the sentence about what money buys
        shown = '$' + format(float(f'{v:.3g}'), ',.0f')                              # the figure as the app rounds it, three significant digits
        alt = '$' + format(float(f'{v + 0.5:.3g}'), ',.0f')                         # JavaScript rounds an exact half up, Python rounds it to even
        if shown not in buy and alt not in buy: issues.append(f'{c["iso"]}: buying power {shown} not in "{buy}"') # the figure must appear, rounded either way
        gdp, pop = val(c, 'gdp', last), val(c, 'pop', last)                          # GDP (millions) and population, for the price level
        if gdp and pop and c['iso'] != 'USA':                                        # the price level sentence against an independent calculation
            level = (gdp * 1e6 / pop) / v; pct = round(abs(1 - level) * 100)         # price level = market GDP per person / buying-power figure; pct is its distance from US prices
            if abs(level - 1) >= 0.03 and f'about {pct}% {"lower" if level < 1 else "higher"}' not in buy: issues.append(f'{c["iso"]}: price level {pct}% not in "{buy}"') # the sentence must give that percentage and the right direction
        n_checked += 1                                                               # count the country as checked
    print('buying power: countries checked', n_checked)                              # summary line
    # colours on the map follow value / world average
    PCB = [0.125, 0.25, 0.5, 1, 2, 4, 8]                                             # class breaks, as multiples of the world average
    cols = pg.evaluate('''() => { const o = {}; for (const e of document.querySelectorAll("#map .ctry[data-iso]")) o[e.dataset.iso] = e.style.fill; return o; }''') # page.evaluate returns the fill colour of every country shape as a dict
    for c in C:                                                                      # every country again, now for its colour
        v = val(c, 'ppp', last)                                                      # the figure in the data file
        if c['iso'] not in cols or v is None: continue                               # skip places that are not on the map or have no figure
        k = sum(1 for x in PCB if v / wp >= x)                                       # the class this ratio falls in
        if cols[c['iso']] != f'var(--d{k})': issues.append(f'{c["iso"]}: colour {cols[c["iso"]]} but class {k} expected ({v / wp:.2f}x)') # the shape must carry that class's colour
    pg.evaluate('location.hash = "#world-1985-ppp-wb-map"'); pg.wait_for_timeout(500) # a year before the figures begin
    leg = pg.evaluate('document.querySelector("#legend").innerText')                 # the legend's text
    if '1990' not in leg or bad(leg): issues.append('legend before 1990 does not explain the gap: ' + leg[:120]) # it must explain that the figures start in 1990
    if pg.evaluate('[...document.querySelectorAll("#map .ctry[data-iso]")].filter(e => e.style.fill !== "var(--nodata)").length'): issues.append('countries coloured before 1990') # and no country may be coloured
    pg.evaluate('location.hash = "#world-2025-ppp-wb-table"'); pg.wait_for_selector('#tablebox th:has-text("Buying power ↓")'); pg.wait_for_timeout(200) # the table view, sorted by buying power, highest first
    top = pg.evaluate('[...document.querySelectorAll("#tablebox tbody tr")].slice(0, 3).map(r => r.innerText.replace(/\\s+/g, " "))') # its first three rows, with runs of spaces collapsed
    best = max((c for c in C if val(c, 'ppp', last)), key=lambda c: c['ppp'][last])['name'] # built-in max with a key function: the country with the highest figure in the file
    print('table top by buying power:', top[0][:80]);                                # show the first row
    if best not in top[0]: issues.append(f'table sort: expected {best} first, got {top[0][:60]}') # it must be that country
    if bad(pg.evaluate('document.querySelector("#tablebox").innerText')): issues.append('bad text in table') # no forbidden text anywhere in the table
    pg.click('[data-view="map"]'); pg.wait_for_timeout(300); pg.click('#era [data-ds="mp"]'); pg.wait_for_timeout(500) # back to the map, then switch to the period since 1820
    st = pg.evaluate('({lens: document.querySelector("#lens [aria-pressed=true]").dataset.lens, off: document.querySelector(\'#lens [data-lens="ppp"]\').disabled, hash: location.hash})') # which lens is pressed, whether the buying-power button is disabled, and the address
    if st['lens'] != 'pc' or not st['off'] or 'ppp' in st['hash']: issues.append(f'Maddison mode did not leave buying power: {st}') # buying power does not exist there, so the app must fall back to GDP per person
    pg.click('#era [data-ds="wb"]'); pg.wait_for_timeout(400)                        # back to the period since 1960
    if pg.evaluate('document.querySelector(\'#lens [data-lens="ppp"]\').disabled'): issues.append('buying power stayed disabled after returning to 1960+') # the button must be usable again
    # ================= refresh control =================
    pg.evaluate('location.hash = "#world-2025-pop-wb-map"'); pg.wait_for_timeout(300) # the world view
    pg.click('#panel button:has-text("Check for newer figures")'); pg.wait_for_selector('#panel button:has-text("You have the latest")', timeout=5000) # press the link under the panel and wait for its answer
    served = {'n': 0}                                                                # how often the doctored file was served
    def newer(route):                                                                # defined here: pretend the server holds a newer build, once
        if served['n']: return route.continue_()                                     # afterwards serve the real file again
        served['n'] += 1; body = json.load(open(ROOT + 'data/countries.json')); body[0]['built'] = '2099-01-01' # count the request, load the real file and give it a build date far in the future
        route.fulfill(status=200, content_type='application/json', body=json.dumps(body)) # route.fulfill answers the request with this doctored copy
    pg.route('**/data/countries.json', newer); pg.evaluate('window.__mark = 1')      # a marker that a reload wipes
    pg.click('#about'); pg.wait_for_selector('#sources[open]'); pg.click('#sources button:has-text("Check for newer figures")') # open Sources and press its check link
    pg.wait_for_function('() => window.__mark === undefined', timeout=8000); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached') # the marker disappears when the page reloads; then wait for the shapes again
    print('refresh: reloaded when a newer build was offered:', served['n'] == 1); pg.unroute('**/data/countries.json') # print the outcome and stop intercepting
    pg.click('#about'); pg.wait_for_selector('#sources[open]'); dlg = pg.evaluate('document.querySelector("#sources").innerText') # open Sources again and read it
    for need in ['IANA Time Zone Database', 'purchasing power parity', 'Once a day', 'Release 20']: # four things the dialog must mention
        if need not in dlg: issues.append(f'sources dialog lacks "{need}"')          # report any that is missing
    if bad(dlg): issues.append('bad text in sources dialog')                         # no forbidden text in the dialog
    ctx.close()                                                                      # close this browser profile
    # ================= time zones, at four fixed moments and from three home zones =================
    fn = re.search(r'function subsolar\(date\) \{.*?\n  \}', src, re.S).group(0)     # the app's own sun formula, lifted from its source
    for when, home in [('2026-12-07T09:54:00Z', 'Europe/London'), ('2026-06-21T23:10:00Z', 'Asia/Kolkata'), ('2026-03-29T00:30:00Z', 'America/New_York'), ('2026-10-04T16:05:00Z', 'Australia/Adelaide')]: # four moments in different seasons, each seen from a different home time zone
        ctx = b.new_context(viewport={'width': 1360, 'height': 860}, reduced_motion='reduce', timezone_id=home); pg = ctx.new_page() # a profile whose clock is in that zone
        pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors
        pg.clock.set_fixed_time(when)                                                # freeze the browser's clock at this moment
        pg.goto(URL); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the app
        pg.click('#tz'); pg.wait_for_selector('#insight .lead'); pg.wait_for_timeout(300) # press Time zones and wait for its card
        now = datetime.datetime.fromisoformat(when.replace('Z', '+00:00'))           # the same moment in Python
        mine = now.astimezone(ZoneInfo(home)); home_off = mine.utcoffset().total_seconds() / 60 # datetime.astimezone converts to the home zone; utcoffset is its distance from UTC, here in minutes
        lead = pg.evaluate('document.querySelector("#insight .lead").textContent')   # the card's headline
        if mine.strftime('%H:%M') not in lead: issues.append(f'{home}: card says "{lead}", expected {mine.strftime("%H:%M")}') # it must show the home clock time
        got = pg.evaluate('''() => { const o = {}; for (const e of document.querySelectorAll("#map .ctry[data-iso]")) o[e.dataset.iso] = e.style.fill; return o; }''') # the fill colour of every country shape, as a dict
        TZB = [-9, -6, -3, -0.01, 0.01, 3, 6, 9]; n = 0                              # class breaks in hours
        for iso, fill in got.items():                                                # every country's colour against Python's own time zone database
            if iso not in zones:                                                     # a place the time zone file does not cover
                if fill != 'var(--nodata)': issues.append(f'{iso}: coloured without a zone') # must stay grey
                continue                                                             # nothing more to compare
            off = now.astimezone(ZoneInfo(zones[iso][0])).utcoffset().total_seconds() / 60 # its capital's offset from UTC at this moment, by Python's own time zone database
            k = sum(1 for x in TZB if (off - home_off) / 60 >= x); want = 'var(--same)' if k == 4 else f'var(--d{k if k < 4 else k - 1})' # hours ahead of home decide the class; class 4 is 'same time', and the others map to the eight ramp colours
            if fill != want: issues.append(f'{when} {home} {iso}: colour {fill}, expected {want} (offset {off}, home {home_off})') # the shape must carry that colour
            n += 1                                                                   # count the country as checked
        # the clock on the map and the tooltip for a handful of awkward places
        for iso in ['IND', 'NPL', 'USA', 'RUS', 'AUS', 'BRA', 'IRN', 'GBR', 'CHN', 'KIR', 'NZL']: # countries with half-hour zones, many zones, or the date line
            if not pg.evaluate(f'!!document.querySelector(\'#map .ctry[data-iso="{iso}"]\')'): continue # skip any that is not on the map
            t = now.astimezone(ZoneInfo(zones[iso][0])).strftime('%H:%M')            # strftime formats the capital's time as hours and minutes
            pg.evaluate(f'location.hash = "#{iso.lower()}-2025-pop-wb-map"'); pg.wait_for_function('i => location.hash.startsWith("#" + i)', arg=iso.lower()); pg.wait_for_timeout(120) # open the country and wait for the address to change
            chip = pg.evaluate('[...document.querySelectorAll("#panel .chip")].map(e => e.textContent).find(t => t.startsWith("Now")) || ""') # the chip in the profile that starts with 'Now'
            if f'Now {t}' not in chip: issues.append(f'{when} {iso}: chip "{chip}", expected {t}') # it must show that time
            distinct = sorted({now.astimezone(ZoneInfo(z)).utcoffset() for z in zones[iso]}) # a set comprehension keeps each distinct offset once: how many clock times the country keeps
            if len(distinct) > 1 and f'{len(distinct)} clock times' not in chip: issues.append(f'{when} {iso}: chip "{chip}", expected {len(distinct)} clock times') # the chip must give that number when there are several
            pg.click('.tabs button:has-text("Facts")'); pg.wait_for_timeout(80); facts = pg.evaluate('document.querySelector("#panel").innerText') # open the Facts tab and read the panel
            if 'Time now' not in facts or bad(facts): issues.append(f'{iso}: facts tab lacks the time or has bad text') # it must have a 'Time now' row and no forbidden text
            for z in zones[iso]:                                                     # each distinct clock time must be listed
                if now.astimezone(ZoneInfo(z)).strftime('%H:%M') not in facts: issues.append(f'{when} {iso}: {z} time missing from facts') # each zone's current time must be in that row
            pg.click('.tabs button:has-text("Overview")')                            # back to the Overview tab
        lab = pg.evaluate('[...document.querySelectorAll("#map .clabel")].map(e => e.textContent).filter(Boolean)') # the labels drawn on the map
        if any(not re.fullmatch(r'\d\d:\d\d', x) for x in lab): issues.append('a map label is not a clock time: ' + str([x for x in lab if not re.fullmatch(r"\d\d:\d\d", x)][:5])) # re.fullmatch: each must look like 12:34
        # the sun: the app's formula against the ephem package
        sun = pg.evaluate('(' + 'd => { const RADN = Math.PI / 180; ' + fn + ' return subsolar(new Date(d)); }' + ')("' + when + '")') # run the app's own function in the page for this moment
        o = ephem.Observer(); o.date = now.strftime('%Y/%m/%d %H:%M:%S'); o.lon = '0'; o.lat = '0'; o.pressure = 0 # an ephem observer at 0, 0 with no atmosphere, at the same moment
        s = ephem.Sun(o); lon = math.degrees(float(s.g_ra) - float(o.sidereal_time())); lon = (lon + 540) % 360 - 180; lat = math.degrees(float(s.g_dec)) # the point under the sun: right ascension minus sidereal time is its longitude, declination its latitude
        err = max(abs((sun[0] - lon + 540) % 360 - 180), abs(sun[1] - lat))          # the larger of the longitude and latitude differences, in degrees
        print(f'{when} from {home}: {n} countries coloured correctly, sun app ({sun[0]:.2f}, {sun[1]:.2f}) vs ephem ({lon:.2f}, {lat:.2f}), error {err:.3f} deg') # summary line
        if err > 0.3: issues.append(f'{when}: sun position off by {err:.2f} degrees') # allow a third of a degree
        drawn = pg.evaluate('[...document.querySelectorAll("#map .night")].map(e => (e.getAttribute("d") || "").length)') # the lengths of the three night-shading paths
        if len(drawn) != 3 or min(drawn) < 50: issues.append(f'night shading not drawn: {drawn}') # all three must be drawn
        pg.evaluate('location.hash = "#world-2025-pop-wb-map"'); pg.wait_for_timeout(250); pg.click('#zreset'); pg.wait_for_timeout(500) # the world view at the home zoom, so Brazil is on screen
        pg.hover('#map .ctry[data-iso="BRA"]', force=True); pg.wait_for_timeout(150); tip = pg.evaluate('document.querySelector("#tip").hidden ? "" : document.querySelector("#tip").innerText') # hover over Brazil and read the tooltip
        if 'UTC' not in tip or bad(tip): issues.append(f'time zone tooltip wrong: {tip[:80]}') # in this mode the tooltip shows the time and the UTC offset
        pg.mouse.move(5, 5)                                                          # move the mouse away
        # leaving the mode by each route restores the map
        pg.evaluate('location.hash = "#world-2025-pop-wb-map"'); pg.wait_for_timeout(200) # the world view
        pg.click('[data-view="globe"]'); pg.wait_for_timeout(800)                    # switch to the globe
        if not pg.evaluate('document.querySelector("#tz").getAttribute("aria-pressed") === "true" && [...document.querySelectorAll("#map .night")].every(e => (e.getAttribute("d") || "").length > 20)'): issues.append('time zones did not carry over to the globe') # the mode must carry over, with the shading redrawn
        pg.screenshot(path=OUT + 'tz_globe_' + when[:10] + '.png')                   # a picture of it
        pg.click('#lens [data-lens="gdp"]'); pg.wait_for_timeout(300)                # press an indicator button
        st = pg.evaluate('''({on: document.querySelector("#tz").getAttribute("aria-pressed"), card: document.querySelector("#insight").hidden, night: getComputedStyle(document.querySelector("#map .nightside")).display,
            lab: [...document.querySelectorAll("#map .clabel")].some(e => /^\\d\\d:\\d\\d$/.test(e.textContent)), fill: document.querySelector('#map .ctry[data-iso="USA"]').style.fill})''') # is the button still pressed, is the card hidden, is the shading hidden, are any labels still clock times, and USA's colour
        if st['on'] != 'false' or not st['card'] or st['night'] != 'none' or st['lab'] or '--g' not in st['fill']: issues.append(f'picking a lens did not leave time zones cleanly: {st}') # all traces of the mode must be gone and the map must show GDP colours
        pg.click('#tz'); pg.wait_for_timeout(200); pg.click('#fact'); pg.wait_for_timeout(300) # turn the mode on again, then ask for a fun fact
        if pg.evaluate('document.querySelector("#tz").getAttribute("aria-pressed")') != 'false' or 'Time zones' in pg.evaluate('document.querySelector("#insight").innerText'): issues.append('fun fact did not replace time zones') # the fact must replace the time zone card
        pg.click('#tz'); pg.wait_for_timeout(300)                                    # and the other way round
        if pg.evaluate('document.querySelectorAll("#map .ctry.dim").length') or 'Time zones' not in pg.evaluate('document.querySelector("#insight").innerText'): issues.append('time zones did not replace the fun fact') # no dimming left over, and the card is the time zone card
        pg.click('[data-view="table"]'); pg.wait_for_timeout(300)                    # switch to the table
        if pg.evaluate('document.querySelector("#tz").getAttribute("aria-pressed")') != 'false': issues.append('table view left time zones on') # the mode must switch off, as the table has no map
        ctx.close()                                                                  # close this browser profile
    # ================= phone =================
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, has_touch=True, is_mobile=True, reduced_motion='reduce', timezone_id='Europe/London'); pg = ctx.new_page() # a phone-sized profile with touch
    pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None); pg.on('pageerror', lambda e: logs.append(str(e))) # collect browser errors
    pg.goto(URL); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(900) # open the app on the phone
    rows = pg.evaluate('''() => { const tops = e => new Set([...e.querySelectorAll("button")].map(c => Math.round(c.getBoundingClientRect().top))).size; return {lens: tops(document.querySelector("#lens")), brand: document.querySelector(".brandbtns").getBoundingClientRect().top < document.querySelector(".brand h1").getBoundingClientRect().bottom ? 1 : 2, w: document.documentElement.scrollWidth}; }''') # how many rows the indicator buttons take, whether the title row wraps, and the page width
    print('phone rows', rows)                                                        # print them
    if rows['lens'] != 1 or rows['brand'] != 1 or rows['w'] > 390: issues.append(f'phone header wraps or overflows: {rows}') # one row each, and no wider than the screen
    pg.tap('#tz'); pg.wait_for_timeout(500); pg.screenshot(path=OUT + 'm_tz.png')    # tap Time zones and photograph it
    if pg.evaluate('document.documentElement.scrollWidth') > 390: issues.append('phone overflows in time zone mode') # the page must not scroll sideways
    pg.tap('[data-view="globe"]'); pg.wait_for_timeout(900); pg.screenshot(path=OUT + 'm_tz_globe.png') # the globe in time zone mode
    pg.tap('#lens [data-lens="ppp"]'); pg.wait_for_timeout(500); pg.screenshot(path=OUT + 'm_ppp_globe.png') # the buying-power globe
    tk = pg.evaluate('''() => { const r = [...document.querySelectorAll("#legend .tk")].map(e => e.getBoundingClientRect()); let clash = 0; for (let i = 1; i < r.length; i++) if (r[i].left < r[i - 1].right - 1) clash++; return clash; }''') # count neighbouring legend labels whose rectangles overlap
    if tk: issues.append(f'phone legend ticks overlap ({tk})')                       # there must be none
    ctx.close()                                                                      # close this browser profile
print('console errors', logs)                                                        # report the browser's errors
print('ISSUES', len(issues)); [print('  -', i) for i in issues[:40]]                 # then the number of issues and the first forty
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
