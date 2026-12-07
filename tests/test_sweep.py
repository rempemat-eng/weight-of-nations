import json, re, time, os                                                            # standard library: JSON, regular expressions, a clock, folders
from playwright.sync_api import sync_playwright                                      # package playwright: drives a headless browser
from common import ROOT, URL, OUT                                                    # defined in tests/common.py: repository folder, page address, screenshot folder
BASE = URL                                                                           # the page under test
R = json.load(open(ROOT + 'data/countries.json', encoding='utf-8')); W = R[0]        # json.load parses the app's main data file; its first record is the world
places = [r for r in R[1:] if not r.get('union')]                                    # list comprehension: every place except the former unions
BAD = re.compile(r'NaN|undefined|Infinity|\bnull\b|\[object|function \(')            # re.compile builds a pattern for text that must never reach the screen
logs, issues, notes = [], [], []                                                     # browser errors, problems found, and remarks to print at the end
def watch(pg, tag):                                                                  # defined here: collect a page's errors and warnings under a label
    pg.on('console', lambda m: logs.append(f'[{tag}:{m.type}] {m.text}') if m.type in ('error', 'warning') else None) # page.on registers a callback; keep console errors and warnings
    pg.on('pageerror', lambda e: logs.append(f'[{tag}:pageerror] {e}'))              # and uncaught JavaScript errors
def scan(pg, where):                                                                 # defined here: look for forbidden text in the three text areas
    for sel in ('#panel', '#insight', '#legend'):                                    # the profile, the fact card and the legend
        t = pg.inner_text(sel); m = BAD.search(t)                                    # page.inner_text reads the visible text; pattern.search finds the first match
        if m: issues.append(f'{where} {sel}: …{t[max(0, m.start() - 60):m.end() + 40]!r}') # report it with a little of the text around it
def set_year(pg, idx): pg.evaluate('(i) => { const e = document.querySelector("#yr"); e.value = i; e.dispatchEvent(new Event("input", {bubbles: true})); }', idx); pg.wait_for_timeout(120) # defined here: move the year slider by setting its value and firing its input event
with sync_playwright() as p:                                                         # start playwright; it is closed when the block ends
    b = p.chromium.launch()                                                          # launch a headless Chromium
    pg = b.new_page(viewport={'width': 1440, 'height': 900}); watch(pg, 'desk')      # a desktop-sized tab
    pg.goto(BASE); pg.wait_for_selector('.ctry[data-iso="DEU"]'); pg.wait_for_timeout(900); pg.screenshot(path=OUT + 'a_world.png'); scan(pg, 'initial') # open the app, wait for the shapes, take a picture, scan the text
    pg.eval_on_selector('#panel', 'e => e.scrollTop = 900'); pg.wait_for_timeout(150); pg.screenshot(path=OUT + 'a2_regions.png', clip={'x': 1010, 'y': 130, 'width': 430, 'height': 770}) # scroll the panel and photograph the regional list
    t0 = time.time(); n = 0                                                          # time.time is seconds since 1970; n counts the profiles opened
    for ds, stops, tabs in (('wb', [len(range(W['years'][0], W['years'][1] + 1)) - 1], True), ('mp', [3], False)): # both periods: the latest year since 1960 with every tab, and 1900 since 1820
        pg.click(f'#era button[data-ds="{ds}"]'); pg.wait_for_timeout(120)           # press the period button
        for idx in stops:                                                            # each chosen year
            set_year(pg, idx); scan(pg, f'{ds} idx{idx} world')                      # move the slider and scan the world view
            for c in places:                                                         # every place
                pg.fill('#q', c['iso']); pg.press('#q', 'Enter'); n += 1             # type its code in the search box and press Enter
                try: pg.wait_for_function('(n) => document.querySelector("#panel h2") && document.querySelector("#panel h2").textContent === n', arg=c['name'], timeout=3000) # wait until the profile's heading is this country's name
                except Exception: issues.append(f'{ds} idx{idx} {c["iso"]}: panel shows {pg.inner_text("#panel h2")!r}') # if it never is, report what the heading says
                scan(pg, f'{ds} idx{idx} {c["iso"]}')                                # scan the profile for forbidden text
                if tabs:                                                             # only in the 1960+ period
                    for k in range(pg.locator('#panel .tabs button').count()):       # locator.count is the number of tabs in the profile
                        pg.locator('#panel .tabs button').nth(k).click(); pg.wait_for_timeout(15); scan(pg, f'{ds} idx{idx} {c["iso"]} tab{k}') # open each tab in turn and scan it
            pg.keyboard.press('Escape')                                              # Escape returns to the world view
    notes.append(f'selections {n} in {round(time.time() - t0)} s')                   # how many profiles were opened and how long it took
    # regions, hash, keys
    pg.click('#era button[data-ds="wb"]'); pg.keyboard.press('Escape'); pg.wait_for_timeout(300) # back to 1960+ and the world view
    notes.append('regions: ' + ' | '.join(t.replace('\n', ' ') for t in pg.locator('#panel .reg').all_inner_texts())) # the text of the regional list, for the report
    pg.locator('#panel .reg').nth(0).click(); pg.wait_for_timeout(300); notes.append('dimmed after region click: ' + str(pg.locator('.ctry.dim').count())) # click the first region: the other countries should dim
    pg.screenshot(path=OUT + 'b_region_lit.png')                                     # a picture of the highlighted region
    pg.fill('#q', 'japan'); pg.press('#q', 'Enter'); pg.wait_for_timeout(900); notes.append('hash: ' + pg.evaluate('location.hash')) # search by name and note the address the app writes
    pg.locator('#panel .tabs button', has_text='Economy').click(); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'c_tabs_economy.png') # open the Economy tab and photograph it
    pg.locator('#panel .tabs button', has_text='Facts').click(); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'c_tabs_facts.png', clip={'x': 1010, 'y': 130, 'width': 430, 'height': 770}) # open the Facts tab and photograph the panel
    pg.locator('body').click(position={'x': 5, 'y': 5}); pg.keyboard.press('ArrowLeft'); pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(200); notes.append('after two left arrows: ' + pg.inner_text('#yrOut') + ' ' + pg.evaluate('location.hash')) # click empty space, press the left arrow twice: the year should go back
    pg.goto(BASE + '#bra-1990-pc-wb-bubbles'); pg.reload(); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(1500) # open a link to Brazil in 1990 in the bubble view and reload, as a visitor would
    notes.append('opened from link: ' + pg.inner_text('#panel h2') + ' ' + pg.inner_text('#yrOut') + ' lens=' + pg.get_attribute('#lens button[aria-pressed="true"]', 'data-lens') + ' view=' + pg.get_attribute('[data-view][aria-pressed="true"]', 'data-view')); pg.screenshot(path=OUT + 'd_link_bubbles.png'); scan(pg, 'link') # note what the app shows for that link
    pg.goto(BASE + '#sun-1900-gdp-mp-map'); pg.reload(); pg.wait_for_selector('.ctry[data-iso="DEU"]', state='attached'); pg.wait_for_timeout(1500); notes.append('union link: ' + pg.inner_text('#panel h2') + ' ' + pg.inner_text('#yrOut')); scan(pg, 'union link') # a link to the former USSR in 1900
    pg.click('#about'); pg.wait_for_timeout(200); notes.append('sources open ' + str(pg.evaluate('document.querySelector("#sources").open'))); pg.click('#srcClose') # open and close the Sources dialog
    # phone
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, has_touch=True, is_mobile=True); pg = ctx.new_page(); watch(pg, 'phone') # a phone-sized profile with touch
    pg.goto(BASE); pg.wait_for_selector('.ctry[data-iso="DEU"]'); pg.wait_for_timeout(900); notes.append('phone scrollWidth ' + str(pg.evaluate('document.documentElement.scrollWidth')) + ' map top ' + str(round(pg.evaluate('document.querySelector("#mapbox").getBoundingClientRect().top')))) # the page must not be wider than the screen
    pg.screenshot(path=OUT + 'e_phone.png')                                          # a picture of the phone layout
    pg.fill('#q', 'kenya'); pg.press('#q', 'Enter'); pg.wait_for_timeout(1300); pg.screenshot(path=OUT + 'f_phone_country.png'); notes.append('phone scrollWidth country ' + str(pg.evaluate('document.documentElement.scrollWidth'))) # search for Kenya on the phone
    pg.click('[data-view="bubbles"]'); pg.wait_for_timeout(500); pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(200); pg.screenshot(path=OUT + 'g_phone_bubbles.png') # the bubble view on the phone, scrolled to the top
    b.close()                                                                        # close the browser
print('\n'.join(notes)); print('ISSUES', len(issues)); print('\n'.join(issues[:25])); print('LOGS', len(logs)); print('\n'.join(sorted(set(logs))[:20])) # print the remarks, the issues and the browser's errors
raise SystemExit(1 if issues or logs else 0)                                         # exit code 1 tells tests/run.py that this test failed
