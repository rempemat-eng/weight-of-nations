"""Things that are easy to break without noticing: borders that vanish, stray text, crowded small screens."""
from playwright.sync_api import sync_playwright                                       # package playwright: drives a headless browser
from common import URL, OUT                                                           # defined in tests/common.py: page address, screenshot folder

issues, logs = [], []                                                                 # problems found, and errors the browser logged
BAD = ('NaN', 'undefined', 'null', 'Infinity', '[object')                             # text that must never reach the screen

# JavaScript run in the page: for every country shape, the contrast between its fill and its border.
# A canvas turns any CSS colour into red, green and blue numbers; the border is blended over the fill by its opacity first.
CONTRAST = '''() => {
  const cv = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const rgba = c => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data]; };
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  let worst = 99, where = "", n = 0;
  for (const e of document.querySelectorAll("#map .ctry[data-iso]")) {
    if (e.style.display === "none") continue;
    const s = getComputedStyle(e), fill = rgba(s.fill), edge = rgba(s.stroke), a = edge[3] / 255;
    const mixed = [0, 1, 2].map(i => edge[i] * a + fill[i] * (1 - a)), l1 = lum(fill), l2 = lum(mixed);
    const ratio = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
    n++; if (ratio < worst) { worst = ratio; where = e.dataset.iso + " fill " + s.fill + " border " + s.stroke; }
  }
  return {worst, where, n}; }'''

with sync_playwright() as p:                                                          # start playwright; it is closed when the block ends
    b = p.chromium.launch()                                                           # launch a headless Chromium
    for scheme in ('dark', 'light'):                                                  # both colour schemes
        ctx = b.new_context(viewport={'width': 393, 'height': 852}, color_scheme=scheme, reduced_motion='reduce', has_touch=True, is_mobile=True, device_scale_factor=2)  # a phone
        pg = ctx.new_page()                                                           # one tab
        pg.on('console', lambda m: logs.append(m.text) if m.type == 'error' else None)  # collect console errors
        pg.on('pageerror', lambda e: logs.append(str(e)))                             # and uncaught JavaScript errors
        pg.goto(URL)                                                                  # open the app
        pg.wait_for_selector('#lensMore')                                             # wait until the extra indicators have arrived
        pg.wait_for_timeout(700)                                                      # let the first paint finish
        for lens in ('pop', 'gdp', 'pc', 'gr', 'life', 'child', 'hdi', 'forest', 'age65'):  # every colour ramp, light and dark ends
            for view in ('map', 'globe'):                                             # both map views
                pg.evaluate(f'location.hash = "#world-2025-{lens}-wb-{view}"')        # open that combination
                pg.wait_for_timeout(450)                                              # let colours settle (they fade in)
                got = pg.evaluate(CONTRAST)                                           # the weakest border on screen
                if got['n'] < 60:                                                     # sanity: plenty of shapes were measured
                    issues.append(f'{scheme} {lens} {view}: only {got["n"]} shapes measured')
                if got['worst'] < 1.35:                                               # a border must stand out from the colour it encloses
                    issues.append(f'{scheme} {lens} {view}: border contrast {got["worst"]:.2f} at {got["where"]}')
        pg.evaluate('location.hash = "#fra-2025-life-wb-globe"')                      # a pale country selected on the globe
        pg.wait_for_timeout(900)                                                      # let the globe turn to it
        sel = pg.evaluate('''() => { const e = document.querySelector("#map .ctry.sel"), s = getComputedStyle(e); return [s.fill, s.stroke, s.strokeWidth]; }''')  # its outline
        if sel[0] == sel[1] or float(sel[2].replace('px', '')) < 2:                   # the outline must differ from the fill and be heavy
            issues.append(f'{scheme}: selected outline is {sel}')
        pg.screenshot(path=OUT + f'design_{scheme}_france.png')                       # a picture for looking at later
        pg.evaluate('location.hash = "#world-2025-pop-wb-map"')                       # the flat map at its home zoom
        pg.wait_for_timeout(500)                                                      # let it settle
        oceans = pg.evaluate('[...document.querySelectorAll("#map .ocean")].filter(e => getComputedStyle(e).display !== "none").length')  # ocean names showing
        if oceans:                                                                    # on a phone-sized map they would cover the continents
            issues.append(f'{scheme}: {oceans} ocean names shown on the small map')
        radius = pg.evaluate('Math.max(...[...document.querySelectorAll("#map .dot")].map(e => +e.getAttribute("r")))')  # the largest island marker
        if radius > 2:                                                                # markers must shrink with the map
            issues.append(f'{scheme}: island markers have radius {radius} on the small map')
        for k in range(40):                                                           # walk through the fun facts
            pg.tap('#fact')                                                           # next fact
            pg.wait_for_timeout(40)                                                   # let the card update
            card = pg.evaluate('document.querySelector("#insight").innerText')        # everything written on the card
            if any(x in card for x in BAD):                                           # a missing piece printed as a word
                issues.append(f'{scheme}: fact card says "{card[-60:]}"')
                break                                                                 # one report is enough
        pg.evaluate('location.hash = "#world-2025-hdi-wb-table"')                     # the table under an extra indicator
        pg.wait_for_selector('#tablebox th')                                          # wait for it
        heads = pg.evaluate('[...document.querySelectorAll("#tablebox th")].map(e => e.innerText.trim())')  # the column headings in order
        if not heads[2].startswith('HDI'):                                            # the sorted column must sit next to the names
            issues.append(f'{scheme}: table columns on a phone are {heads}')
        seen = pg.evaluate('document.querySelectorAll("#tablebox th")[2].getBoundingClientRect().right <= document.documentElement.clientWidth')  # and be on screen
        if not seen:                                                                  # it is cut off
            issues.append(f'{scheme}: the sorted column is off screen')
        pg.evaluate('location.hash = "#world-2025-pc-wb-globe"')                      # the globe, for the antique style
        pg.wait_for_timeout(500)                                                      # let it settle
        pg.tap('#styleBtn')                                                           # switch to the antique look
        pg.wait_for_timeout(700)                                                      # let it repaint
        look = pg.evaluate("""() => ({style: document.documentElement.dataset.style,
            roses: [...document.querySelectorAll('#map .rose')].filter(e => getComputedStyle(e).display !== 'none').length,
            sky: getComputedStyle(document.querySelector('#stars')).backgroundImage.slice(0, 15),
            button: document.querySelector('#styleBtn').textContent})""")              # what the page looks like now
        if look['style'] != 'antique' or look['roses'] != 3 or not look['sky'].startswith('radial-gradient') or look['button'] != 'Modern look':
            issues.append(f'{scheme}: antique style not applied: {look}')              # every part of the style must be on
        for lens in ('pop', 'pc', 'gr', 'life', 'hdi', 'forest'):                      # every antique ramp
            for view in ('map', 'globe'):                                             # both map views
                pg.evaluate(f'location.hash = "#world-2025-{lens}-wb-{view}"')        # open that combination
                pg.wait_for_timeout(450)                                              # let colours settle
                got = pg.evaluate(CONTRAST)                                           # the weakest border on screen
                if got['worst'] < 1.35:                                               # borders must stand out here too
                    issues.append(f'{scheme} antique {lens} {view}: border contrast {got["worst"]:.2f} at {got["where"]}')
        pg.reload()                                                                   # the choice must survive a reload
        pg.wait_for_selector('#lensMore')                                             # wait for the app
        if pg.evaluate('document.documentElement.dataset.style') != 'antique':        # read back from the browser's storage
            issues.append(f'{scheme}: the antique style was not remembered')
        pg.tap('#styleBtn')                                                           # back to the modern look
        pg.wait_for_timeout(500)                                                      # let it repaint
        back = pg.evaluate("[document.documentElement.dataset.style || '', getComputedStyle(document.querySelector('#stars')).backgroundImage.slice(0, 4)]")  # style and sky
        if back != ['', 'url(']:                                                      # the attribute is gone and the stars are back
            issues.append(f'{scheme}: switching back left {back}')
        ctx.close()                                                                   # close this browser profile
    ctx = b.new_context(viewport={'width': 320, 'height': 640}, reduced_motion='reduce', has_touch=True, is_mobile=True)  # the narrowest phone
    pg = ctx.new_page()                                                               # one tab
    pg.on('pageerror', lambda e: logs.append(str(e)))                                 # collect uncaught errors
    pg.goto(URL + '#sun-1870-pc-mp-map')                                              # a view whose legend holds two wide buttons
    pg.wait_for_selector('#lensMore')                                                 # wait for the app
    pg.wait_for_timeout(700)                                                          # let it settle
    for hsh in ('#sun-1870-pc-mp-map', '#usa-2025-pc-wb-map', '#world-2025-renew-wb-globe', '#prk-2025-gdp-wb-map'):  # a few demanding screens
        pg.evaluate(f'location.hash = "{hsh}"')                                       # open it
        pg.wait_for_timeout(400)                                                      # let it settle
        over = pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')  # how far the page sticks out
        if over > 0:                                                                  # it must not scroll sideways
            issues.append(f'320 px {hsh}: page is {over} px wider than the screen')
    ctx.close()                                                                       # close this browser profile
    b.close()                                                                         # close the browser
print('console errors', logs)                                                         # the browser's errors
print('ISSUES', len(issues))                                                          # how many problems
for i in issues[:30]:                                                                 # the first thirty
    print('  -', i)                                                                   # one per line
raise SystemExit(1 if issues or logs else 0)                                          # exit code 1 tells tests/run.py that this test failed
