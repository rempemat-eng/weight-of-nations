# Maintaining The Weight of Nations

How the project is laid out, and what to touch for each kind of change. The README says what the atlas is; this file says how to keep it up to date.

## The one rule

**`data/` is written by scripts. `sources/` is kept by hand.** Never edit a file in `data/`; change the script or the file in `sources/` that it is built from, then run the script. The daily refresh on GitHub overwrites `data/`, so a hand edit there would be lost.

## Layout

| Path | What it is | Edited by |
| --- | --- | --- |
| `index.html`, `styles.css`, `app.js` | the app: page, look, behaviour. No build step | hand |
| `sw.js`, `manifest.webmanifest`, `icons/` | what makes it installable and usable offline | hand |
| `data/` | every figure the app shows, as JSON | scripts only |
| `sources/` | inputs that do not come from a live download: the Maddison files, country shapes, region definitions, hand-entered estimates | hand |
| `sources/cache/` | the last good copy of each download, used if a source is unreachable | scripts only |
| `scripts/` | Python (standard library only) that builds `data/` | hand |
| `tests/` | browser tests that click through the app and compare it with the data files | hand |
| `.github/workflows/` | the daily refresh and the deployment to GitHub Pages | hand |

## Everyday commands

```
python3 scripts/refresh.py            # download every source, rebuild data/, check it
python3 scripts/refresh.py --check    # check data/ without downloading anything
python3 scripts/refresh.py trade      # one data set only
python3 -m http.server 8771           # look at the app at http://localhost:8771
python3 tests/run.py                  # run the browser tests (about 20 minutes)
python3 tests/run.py estimates globe  # run some of them
```

The tests need `pip install -r tests/requirements.txt` and `python3 -m playwright install chromium`, once.

## What to change for each kind of update

| I want to | Do this |
| --- | --- |
| get newer figures | Nothing. GitHub runs `scripts/refresh.py` every day and republishes when a figure changed. To force it: Actions tab, **Update data and deploy**, **Run workflow** |
| update the estimate for North Korea, Cuba, Eritrea or Syria, or add a country | Edit `sources/estimates.json` (its `fields` entry explains each field), set `reviewed` to today, run `python3 scripts/build_estimates.py` |
| add an indicator to the **More** menu (a new map colour) | Add one entry to `sources/indicators.json` (its `fields` entry explains each field; any World Bank indicator code works) and run `python3 scripts/build_indicators.py`. The menu entry, map, legend, ranking, profile tile, tooltip row, table column, links and Sources entry all follow. Nothing in `app.js` changes |
| add an indicator from the World Bank to the profiles | Add its code to `LATEST` in `scripts/build_data.py`, and one `[key, label, format]` line to the `INDS` list in `app.js` |
| add an indicator that needs its own logic (shares of the world, ratios) as one of the main buttons | Add its yearly series to `SERIES` in `scripts/build_data.py`; work out its value per country in `snap()` in `app.js`; add one entry to the `LENS` registry in `app.js`. The button, ranking list, table sorting, legend and links follow from the registry. Add a tooltip row in `tipFor()` and a table column in `renderTable()` if it should appear there |
| add a fun fact | One `add("sentence", countries, "detail", "source")` line in `factList()` in `app.js`. A fact about an indicator from the More menu goes in that function's `if (MORE)` block, where `x(country, key)` is a country's latest figure, `ws(key)` the world series and `srcOf(key, year)` the source name taken from `sources/indicators.json` |
| add regions for another country | Add the country to `sources/regions/index.json`, build its outline with `scripts/region_outlines/build.py` (see the README, "How the regions were made"), run `python3 scripts/build_regions.py` |
| add a whole new data set | Write `scripts/build_<name>.py` with a `build()` and a `check()` like the others; add one line to `STEPS` in `scripts/refresh.py`; add the file to `OWN` in `sw.js`; load it in `app.js` |
| fix a country whose capital keeps a different clock from the rest of it | `MAIN` in `scripts/build_timezones.py`. The script stops with a clear message if a country with several clock times is missing there |
| move the flat map in code (zoom to a country, frame trade partners) | Wrap the new view in `inBox(...)` before handing it to `zoom.transform`. d3 applies its pan limits to dragging only, so without it the world can slide half out of its box |
| colour a shape on the map | Call `tint(element, fill)` in `app.js`, never set the fill directly. It also picks a border, outline and label colour that contrast with the fill, so borders and names stay visible on every ramp in both themes |
| change the antique style, or add a third style | Everything the antique look changes is one block at the end of `styles.css`, switched on by `data-style="antique"` on the page (see `setStyle()` in `app.js`). Its compass roses are drawn once in `app.js` next to the map layers. A new style is a new block of the same shape plus a third state in `setStyle()` |
| change colours or type | The variables at the top of `styles.css`. Light and dark values are listed twice (once for the system setting, once for a forced theme) and must stay the same |
| change anything in `app.js`, `styles.css`, `index.html` or the data files' shape | Raise the number in `CACHE` in `sw.js`, so installed copies fetch the new files |

Every build script follows the same pattern: constants and settings at the top, `build()` downloads and writes, `check()` refuses a file that looks wrong, `--check` skips the download. If a download fails the old file stays in place. `scripts/keep_stamps.py` runs only on GitHub: it undoes a refresh in which nothing but the date stamps changed.

## The data files

All money is in US dollars. Yearly series are plain lists that start at the first year of `years`, with `null` where there is no figure.

| File | Built by | Shape |
| --- | --- | --- |
| `data/countries.json` | `build_data.py` | A list. Item 0 is the world: `built`, `years` (`[first, last]`), `pop`, `gdp` (millions), `gr` (real growth, %), `le` (life expectancy), `ppp` (GDP per person at purchasing power), `ind` (latest indicators as `[value, year]`), `fc` (IMF growth projections), `hist` (the Maddison view since 1820), `regions` (World Bank regions), `fetched` (date of each source). The other items are places: codes and facts (`iso`, `name`, `capital`, `langs`, `cur`, `borders`, ...), the same yearly series, and `h` (their Maddison series). Items with `union: true` are former states such as the USSR |
| `data/world.json` | `build_data.py` | TopoJSON country shapes (Natural Earth 1:50m), each with `iso` and `name` |
| `data/flags.json` | `build_data.py` | Two-letter code to the flag as an SVG string |
| `data/regions/index.json` | `build_regions.py` | For each country with regions: how many, what they are called (`level`), first and last year |
| `data/regions/<ISO>.json` | `build_regions.py` | `years`, `nat` (national series), `regions` (each with `id`, `name` and series `pop`, `gdp` in millions, `real`, `le`, `un`, `edu`, `inc`), `topo` (the outlines), and sometimes a `note` |
| `data/indicators.json` | `build_indicators.py` | `list`: one entry per indicator in the More menu, with its description copied from `sources/indicators.json`, `from` (first year), `world` (the world series) and `c` (country to its series, starting at `from`, without trailing gaps) |
| `data/trade.json` | `build_trade.py` | For each country: `y` (year), `xt` and `mt` (total goods exports and imports, millions), `x` and `m` (the ten largest partners as `[iso, millions]`) |
| `data/timezones.json` | `build_timezones.py` | `tzdb` (release of the IANA database) and `zones`: country to its zone names, the capital's first |
| `data/estimates.json` | `build_estimates.py` | A compact copy of `sources/estimates.json`: for each country `year`, `gdp` (`[low, high]` in millions), `why`, `also`, `sources` |

## How `app.js` is organised

One file, in sections marked `/* ---------- name ---------- */`, in this order: small helpers; number formatting; data access (`snap()` makes one year's snapshot of every country and is the only place figures are derived); the indicator registry (`LENS`); map; globe; highlighting; tooltip; regions; fun facts; estimates; time zones; the check for newer figures; trade; legend; small charts; the profile panel; table; bubbles; sources dialog; state changes and links; search; start-up.

Three ideas hold it together:

- **`state`** is the single record of what is on screen (year, lens, selected country, view, tab). Functions named `set...` change it and then call `refresh()`, which repaints everything from `state`.
- **`snap()`** turns the raw series into one object per country for the current year. Everything on screen reads from it, so a new derived figure is added there once.
- **`LENS`** describes each indicator in one entry. Nothing else in the file lists the indicators. The five main ones are written out; the ones in the More menu are made from `data/indicators.json` when it arrives.

The page address mirrors `state` (`#deu-2025-gdp-wb-map`), so any view can be linked and tested directly.

## Conventions

- Python uses only the standard library, so the refresh runs anywhere without installing anything. Every line carries a side comment saying what it does and where each function comes from; long statements are split so each line has its own comment.
- Scripts identify themselves honestly when they download (curl's own name, or the project's name where a site asks for one). They never pretend to be a browser.
- Sources must be primary and reputable (statistical offices, international organisations, peer-reviewed or institutional papers). Every figure in the app can be traced to a named source in the **Sources** dialog.
- Figures are never typed into `app.js`. Anything that is not downloaded goes in `sources/` with its source next to it.
- An estimate is shown as a range with its sources, never as a single number, and stays out of rankings.

## Before publishing a change

1. `python3 scripts/refresh.py --check`
2. `python3 tests/run.py`
3. Raise `CACHE` in `sw.js` if the app's files or the data's shape changed.
4. Commit and push to `main`. GitHub checks the data again and publishes within a minute.
