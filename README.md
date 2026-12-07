# The Weight of Nations

An interactive atlas of where the world's people live and where its output is made, country by country, from 1820 to today. It is a plain static web app: one HTML page, one stylesheet, one script and three data files. There is nothing to build.

- **Map**, **Globe**, **Bubbles** and **Table** views of population, GDP, GDP per person, buying power and growth, shown on a night-sky stage; the globe turns with one finger and zooms with a pinch
- **Buying power**: GDP per person at purchasing power parity, so incomes are compared at the prices people pay at home; each profile says how much cheaper or dearer the country is than the United States
- **Time zones** button: the current time in every country, coloured by how far its clock is from yours, with the night side of the planet shaded and the point where the sun is overhead
- **Regions**: 42 countries split into their states, provinces or statistical regions (667 in all), with population, GDP, GDP per person against the national average, growth, life expectancy, unemployment, education and household income
- **Trade**: every country's ten largest partners for goods exports and imports, drawn as arrows on the map or globe
- **Estimates with their margin**: North Korea, Cuba, Eritrea and Syria publish no usable GDP in dollars, so the atlas shows the lowest and highest credible estimate as a range, with a dashed outline, the reasons for the uncertainty and the sources
- **Fun fact** button: a random fact worked out from the current figures, with the countries it is about lit up on the map
- **Since 1960**: World Bank figures in current US dollars
- **Since 1820**: Maddison Project estimates at purchasing power
- A profile for every country in four tabs (overview, economy, people, facts): shares of the world over time, comparisons, IMF growth projections, indicators and links
- The world by region: the World Bank's seven regions since 1960 and the Maddison Project's eight since 1820, each lighting up on the map
- Every view has its own address, for example `#deu-2025-gdp-wb-map`, so a link reopens the same country, year and lens
- Installable on a phone or computer, and usable offline once opened

## Put it online with GitHub Pages

1. Create an empty repository on GitHub, for example `weight-of-nations`.
2. In this folder run:

   ```
   git init
   git add .
   git commit -m "The Weight of Nations"
   git branch -M main
   git remote add origin https://github.com/YOUR-NAME/weight-of-nations.git
   git push -u origin main
   ```

3. On GitHub open **Settings → Pages** and set **Source** to **GitHub Actions**.
4. Open the **Actions** tab. The workflow "Update data and deploy" publishes the site at `https://YOUR-NAME.github.io/weight-of-nations/`. If its first run started before step 3, run it again with **Run workflow**.

## Install it as an app

- **iPhone or iPad:** open the site in Safari, tap Share, then **Add to Home Screen**.
- **Mac:** in Safari choose **File → Add to Dock**. In Chrome use the install icon in the address bar.

## Automatic updates

`.github/workflows/update-and-deploy.yml` runs every day at 04:43 UTC, and whenever you press **Run workflow** in the Actions tab. It:

1. runs `scripts/build_data.py`, which downloads the latest figures and rebuilds `data/countries.json`, `scripts/build_regions.py`, which does the same for `data/regions/`, `scripts/build_trade.py` for `data/trade.json` and `scripts/build_timezones.py` for `data/timezones.json`;
2. checks the result (number of countries, plausible world totals, no sudden loss of data);
3. runs `scripts/keep_stamps.py`, which puts the published files back when nothing but their date stamps changed, so a commit means new figures (or, once a month, a record that the sources were checked);
4. commits the refreshed data and republishes the site.

So a new release from the World Bank, the IMF or the OECD reaches the site within a day. In the app, **Check for newer figures** (under every profile and in **Sources**) asks the site whether a newer build exists and reloads if so; otherwise the app picks new files up the next time it is opened with a connection.

If the World Bank cannot be reached, or the checks fail, nothing is published and the site keeps its previous data. If one of the other sources fails, its last good copy in `sources/cache/` is used and the log says so; if the OECD or the IMF's trade service cannot be reached, the regional and trade files simply stay as they are. GitHub pauses scheduled workflows in repositories with no activity for 60 days; the data commits count as activity, and the monthly check-date commit guarantees one. GitHub can also delay or skip a scheduled run when it is busy, which is why the run is daily.

When the World Bank publishes a new year, the slider extends by itself.

One file is not refreshed automatically: `data/estimates.json` holds the hand-entered GDP ranges for economies without official figures, because its sources are reports and papers. Update it once a year (the Bank of Korea publishes in July or August, the UN in December) and run `python3 scripts/check_estimates.py`. Each entry gives the year, the lowest and highest estimate in millions of dollars, why the figure is uncertain, and the sources. The app shows the range rounded to two figures, never a single number, and keeps these countries out of rankings.

## Run it on your own computer

```
python3 -m http.server 8000
```

then open `http://localhost:8000`. To refresh the data yourself:

```
python3 scripts/build_data.py           # download and rebuild
python3 scripts/build_data.py --check   # only check the existing files
```

The script needs Python 3.9 or later and `curl`, both of which a Mac already has. Reading the UN leaders list also needs `pdftotext` (`brew install poppler`); without it the saved copy is used. Every line of the script carries a comment explaining what it does.

## What is in the folder

| Path | What it is |
| --- | --- |
| `index.html`, `styles.css`, `app.js` | the app |
| `sw.js`, `manifest.webmanifest`, `icons/` | offline support and the home-screen icon |
| `data/` | the three files the app loads: figures, country shapes, flags |
| `scripts/build_data.py` | downloads the sources and rebuilds `data/` |
| `scripts/build_regions.py` | downloads the OECD regional figures and rebuilds `data/regions/`, one file per country |
| `scripts/build_trade.py` | downloads the IMF's partner-country trade table and rebuilds `data/trade.json` |
| `scripts/region_outlines/` | one-off: links OECD regions to Natural Earth outlines and writes `sources/regions/` (needs geopandas and Node) |
| `sources/` | inputs that do not change week to week, and `cache/` with the last good copy of each download |
| `.github/workflows/` | the daily refresh and the deployment |

## Sources

| What | Source |
| --- | --- |
| Population, GDP, growth, life expectancy, indicators, income groups | [World Bank, World Development Indicators](https://data.worldbank.org/) (CC BY 4.0) |
| Taiwan, years the World Bank has not published, projections, government debt | [IMF, World Economic Outlook](https://www.imf.org/en/Publications/WEO) |
| Human Development Index | [UNDP, Human Development Report](https://hdr.undp.org/data-center/human-development-index) (CC BY 3.0 IGO) |
| Population and GDP since 1820 | [Maddison Project Database 2023](https://doi.org/10.34894/INZBF2), Bolt and van Zanden (CC BY 4.0) |
| Heads of state and government | [UN Protocol and Liaison Service](https://www.un.org/dgacm/en/node/4316) |
| Currencies | [ISO 4217](https://www.iso.org/iso-4217-currency-codes.html), published by SIX |
| Capitals, languages, borders, calling codes, domains | [world-countries](https://github.com/mledoze/countries) 5.1.0 (ODbL), cross-checked |
| Driving side, titles of linked articles | [Wikidata](https://www.wikidata.org/) (CC0) |
| Buying power (GDP per person at purchasing power parity, from 1990) | [World Bank](https://data.worldbank.org/indicator/NY.GDP.PCAP.PP.CD), from the International Comparison Program; IMF for Taiwan and the latest years |
| Time zones of each country | [IANA Time Zone Database](https://www.iana.org/time-zones) (public domain); the current time comes from the visitor's device |
| GDP ranges for North Korea, Cuba, Eritrea and Syria | UN Statistics Division (National Accounts Main Aggregates), Bank of Korea, ECLAC (CEPALSTAT), UNCTAD, World Bank Syria Macro-Fiscal Assessment 2025, Hayes (2025); entered by hand in `data/estimates.json` |
| Trade partners | [IMF, International Trade in Goods by partner country](https://data.imf.org/en/datasets/IMF.STA:IMTS) (formerly Direction of Trade Statistics) |
| Regions within countries | [OECD Regional Database](https://www.oecd.org/en/data/datasets/oecd-regional-database.html), large regions (CC BY 4.0) |
| Region outlines | [Natural Earth](https://www.naturalearthdata.com/) 1:10m states and provinces (public domain), grouped into OECD regions |
| Country shapes | [Natural Earth](https://www.naturalearthdata.com/) 1:50m via world-atlas 2.0.2 (public domain) |
| Flags | country-flag-icons 1.6.20 (MIT) |

The app's own **Sources** button explains how the figures are combined: fixed shares of the world total, the five-year rule for missing years, how former states are drawn, and why the two periods are never mixed.

## Fun facts

The facts behind the **Fun fact** button are not stored anywhere: `factList()` in `app.js` works each one out from the
data when the button is pressed, so the counts follow the daily refresh by themselves. To add one, add a line of the form
`add("sentence", listOfCountries, "optional detail", "source")` inside that function; the countries in the list are the
ones that light up. Facts that would rest on contested lists or on heavily revised latest-year estimates are left out on
purpose.

## How the regions were made

The OECD publishes figures for its "large regions" (states, provinces, Länder) but no outlines that can be freely
redistributed. Natural Earth publishes public-domain outlines of states and provinces. `scripts/region_outlines/build.py`
links the two and records the result in `sources/regions/index.json`:

- In Europe, by position: each Natural Earth unit joins the OECD region (a Eurostat NUTS region) that contains most of it.
  Eurostat's outlines are used for that comparison only and are not part of this repository.
- Elsewhere, by name, strictest spelling first. The remaining cases are hand-checked entries in `manual.json`.
- Every region is then compared with its official area (OECD population divided by density).

Known compromises, all shown in the app next to the regions they affect: Warsaw and the rest of Masovia are added
together, as are East and North Kalimantan; Russia's Tyumen and Arkhangelsk include their autonomous okrugs, as in the
source, and its figures end in 2019; Norway's offshore oil and gas is not assigned to any region. Portugal, Costa Rica
and Egypt are left out because their statistical regions do not follow the units that open outlines exist for.

Shares and the comparison with the national average use the sum of a country's regions as the base. The daily run
checks that this sum stays close to the OECD's national figure and stops if it does not.

## How the long-run file was made

`sources/maddison-2023.csv` holds the rows from 1800 onward of the "Full data" sheet of `mpd2023_web.xlsx`, unchanged apart from rounding. `sources/maddison-2023-world.csv` holds the world totals from its "Regional data" sheet, and `sources/maddison-2023-regions.csv` the eight regional totals from the same sheet. All three come from the DOI above.
