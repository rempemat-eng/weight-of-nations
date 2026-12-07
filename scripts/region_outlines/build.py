#!/usr/bin/env python3
"""Rebuilds the region outlines in sources/regions/. Run it only when boundaries or the OECD's list of regions change.

    python3 scripts/region_outlines/build.py            all countries
    python3 scripts/region_outlines/build.py DEU FRA    print the links for some countries without writing anything

Unlike the weekly data scripts this one needs extra tools: the Python packages geopandas, shapely and openpyxl,
and the Node programs mapshaper, geostitch (d3-geo-projection) and geo2topo (topojson-server), run through npx.

What it does. The OECD publishes figures for its "large regions" but no outlines that may be freely reused.
Natural Earth publishes public-domain outlines of states and provinces. This script links the two:
  * in Europe by position: each Natural Earth unit goes to the OECD region (a Eurostat NUTS region) that contains
    most of it. Eurostat's outlines are used for this comparison only and are not redistributed;
  * elsewhere by name, strictest spelling first, with hand-checked entries in manual.json for the rest.
Where a Natural Earth unit spans two OECD regions the regions are merged and their figures added. Every result is
compared with the region's official area (OECD population divided by density) and with Eurostat's outline.
"""
import json, re, sys, subprocess, unicodedata, difflib, zipfile                      # standard library: JSON, regex, arguments, running programs, Unicode, fuzzy matching, zip archives
from pathlib import Path                                                             # standard library: file paths as objects
import pandas as pd                                                                  # package pandas: tables
import geopandas as gpd                                                              # package geopandas: tables with shapes
import openpyxl                                                                      # package openpyxl: reads Excel workbooks
from shapely.geometry import MultiPolygon                                            # package shapely: a shape made of several polygons
from shapely.ops import unary_union                                                  # package shapely: merge shapes into one
from shapely.validation import make_valid                                            # package shapely: repair broken outlines

HERE = Path(__file__).resolve().parent                                               # this script's folder
ROOT = HERE.parent.parent                                                            # the project folder
WORK = ROOT / ".cache" / "region_outlines"                                           # downloads and intermediate files, not committed
OUT = ROOT / "sources" / "regions"                                                   # where the finished index and outlines go
EA = "EPSG:6933"                                                                     # an equal-area projection, so areas can be compared
OECD = "https://sdmx.oecd.org/public/rest/data/OECD.CFE.EDS,"                        # start of every OECD regional table address
INPUTS = {                                                                           # file name -> where it comes from
    "ne.zip": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces_lakes.zip",
    "nuts_2024_1.geojson": "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_03M_2024_4326_LEVL_1.geojson",
    "nuts_2024_2.geojson": "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_03M_2024_4326_LEVL_2.geojson",
    "nuts_2021_1.geojson": "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_03M_2021_4326_LEVL_1.geojson",
    "nuts_2021_2.geojson": "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_03M_2021_4326_LEVL_2.geojson",
    "grid.xlsx": "https://webfs-cfe.oecd.org/files/.Stat/region/OECD%20Territorial%20correspondence%20-%20TL2024c.xlsx",
    "gdp.csv": OECD + "DSD_REG_ECO@DF_GDP,2.4/A.TL2.._Z.GDP._T.V.USD?startPeriod=2010&dimensionAtObservation=AllDimensions",
    "density.csv": OECD + "DSD_REG_DEMO@DF_DENSITY,2.4/all?startPeriod=2019&dimensionAtObservation=AllDimensions",
}                                                                                    # the closing bracket ends the literal
WORK.mkdir(parents=True, exist_ok=True)                                              # Path.mkdir: create the work folder if missing
for name, url in INPUTS.items():                                                     # fetch whatever is not there yet
    if not (WORK / name).exists():                                                   # keep earlier downloads
        accept = ["-H", "Accept: application/vnd.sdmx.data+csv; charset=utf-8"] if name.endswith(".csv") else []  # the OECD API needs to be asked for CSV
        subprocess.run(["curl", "-sS", "-f", "-L", "--max-time", "600", *accept, "-o", str(WORK / name), url], check=True)  # subprocess.run: download with curl
if not (WORK / "ne").exists():                                                       # unpack Natural Earth once
    zipfile.ZipFile(WORK / "ne.zip").extractall(WORK / "ne")                         # zipfile: extract the shapefile
sheet = openpyxl.load_workbook(WORK / "grid.xlsx", read_only=True, data_only=True)["Regions TL2024"]  # the OECD's current list of regions
rows = list(sheet.iter_rows(min_row=3, values_only=True))                            # header row onwards
tl = pd.DataFrame(rows[1:], columns=[str(h).strip() if h else f"c{j}" for j, h in enumerate(rows[0])]).astype(str)  # the list as a table of text
tl = tl[tl["REG_ID"] != "None"]                                                      # drop empty rows
oecd = pd.read_csv(WORK / "gdp.csv", low_memory=False)                               # pandas.read_csv: regions that report GDP
MANUAL = json.loads((HERE / "manual.json").read_text())                              # hand-checked links, names, merges and notes
gdp = oecd[~oecd.REF_AREA.isin(MANUAL.get("_drop", []))]                             # leave out regions listed without figures
by_country = {iso: sorted(set(g.REF_AREA)) for iso, g in gdp.groupby("COUNTRY")}     # region codes per country
ne = gpd.read_file(WORK / "ne" / "ne_10m_admin_1_states_provinces_lakes.shp")        # geopandas.read_file: Natural Earth states and provinces, lakes cut out
ne["geometry"] = ne.geometry.apply(make_valid)                                       # repair any invalid outlines
ne_ea = ne.to_crs(EA)                                                                # GeoDataFrame.to_crs: reproject to equal-area
ne_ea["geometry"] = ne_ea.geometry.apply(lambda g: make_valid(g).buffer(0))          # repair again after reprojecting; buffer(0) rebuilds clean polygons
ref = {}                                                                             # Eurostat outline for each code, newest edition first
for y in (2024, 2021):                                                               # prefer the 2024 edition
    for l in (1, 2):                                                                 # both levels
        g = gpd.read_file(WORK / f"nuts_{y}_{l}.geojson").to_crs(EA)                 # one Eurostat layer in equal-area
        for code, cc, geom in zip(g.NUTS_ID, g.CNTR_CODE, g.geometry):               # built-in zip: walk three columns together
            ref.setdefault(code, (cc, make_valid(geom).buffer(0)))                   # dict.setdefault: keep the first (newest) outline seen
ISO2 = {'GBR': 'UK', 'GRC': 'EL'}                                                    # Eurostat's two exceptions to ISO country codes
GENERIC = ('province', 'region', 'state of', 'republic of', 'republic', 'oblast', 'krai', 'kray', 'autonomous', 'okrug', 'city of', 'city', 'territory', 'special', 'federal', 'district', 'department', 'prefecture', 'the ')  # words that vary between sources
def norm(s, heavy=False):                                                            # defined here: reduce a name to bare lowercase letters
    s = unicodedata.normalize('NFKD', str(s))                                        # unicodedata.normalize: split letters from accents
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()                # drop accents, lowercase
    if heavy:                                                                        # second, looser pass only
        for w in GENERIC: s = s.replace(w, ' ')                                      # remove the generic words
    return re.sub(r'[^a-z0-9]', '', s)                                               # re.sub: keep letters and digits only
dens = pd.read_csv(WORK / 'density.csv', low_memory=False)                         # OECD population and density, used to derive each region's area
dens = dens[dens.TERRITORIAL_LEVEL == 'TL2'].sort_values('TIME_PERIOD')              # large regions, oldest year first
pv = dens.pivot_table(index=['REF_AREA', 'TIME_PERIOD'], columns='UNIT_MEASURE', values='OBS_VALUE').dropna().reset_index()  # one row per region-year with both figures
pv = pv.groupby('REF_AREA').tail(1)                                                  # keep the latest year of each region
AREA = dict(zip(pv.REF_AREA, pv.PS / pv.PS_KM2))                                     # people divided by people per km2 gives km2
SKIP = set(MANUAL.get('_skip', []))                                                  # countries left out, with the reason recorded in the file
class Groups:                                                                        # defined here: a union-find structure to merge linked regions
    def __init__(self): self.p = {}                                                  # parent pointer of every item
    def find(self, a):                                                               # the representative of a's group
        self.p.setdefault(a, a)                                                      # a new item is its own group
        while self.p[a] != a: self.p[a] = self.p[self.p[a]]; a = self.p[a]           # walk up, shortening the path as we go
        return a                                                                     # the group's representative
    def join(self, a, b): self.p[self.find(a)] = self.find(b)                        # merge two groups
out, report = {}, []                                                                 # the final mapping and the notes for review
only = sys.argv[1:]                                                                  # optional list of countries to run
for iso, codes in by_country.items():                                                # one country at a time
    if only and iso not in only: continue                                            # skip countries not asked for
    if iso in SKIP or len(codes) < 2: continue                                       # nothing to show for a single region
    a3 = [iso] + MANUAL.get('_extra', {}).get(iso, [])                               # Natural Earth files some territories under their own code
    n = ne[ne.adm0_a3.isin(a3)]; n_ea = ne_ea[ne_ea.adm0_a3.isin(a3)]                # the country's Natural Earth units, plain and equal-area
    names = tl[tl.ISO3 == iso].set_index('REG_ID')                                   # the classification rows of this country
    assign, grp, note = {}, Groups(), []                                             # unit -> region code, merge groups, notes
    if all(c in ref for c in codes):                                                 # European case: link by position using Eurostat outlines
        method = 'position'
        want = ISO2.get(iso, n.iso_a2.iloc[0])                                       # the Eurostat country prefix
        R = {c: ref[c][1] for c in codes}                                            # the reference outline of each region
        for idx, geom in zip(n_ea.index, n_ea.geometry):                             # each Natural Earth unit
            a = geom.area                                                            # its area
            if a <= 0: continue                                                      # skip empty shapes
            ov = sorted(((geom.intersection(R[c]).area, c) for c in codes), reverse=True)  # overlap with every region, largest first
            if ov[0][0] / a < 0.3: note.append(f'unit {n.loc[idx, "name"]} lies mostly outside every region ({ov[0][0] / a:.2f})'); continue
            assign[idx] = ov[0][1]                                                   # the region holding most of the unit
            for o, c in ov[1:]:                                                      # other regions touching this unit
                if o / R[c].area >= 0.5 or (o / a >= 0.25 and o / R[c].area >= 0.25):  # a region mostly inside this unit, or a real split
                    grp.join(c, ov[0][1]); note.append(f'merged {c} with {ov[0][1]} because {n.loc[idx, "name"]} spans both')
    else:                                                                            # elsewhere: link by name
        method = 'name'
        man = MANUAL.get(iso, {})                                                    # hand-checked links for this country
        t2 = names[names.TL == '2']; t3 = names[names.TL == '3']                     # its large and small regions
        def spell(rows, heavy):                                                      # defined here: every spelling of every classification row
            look, clash = {}, set()                                                  # spelling -> row id, and spellings claimed by two rows
            for rid, r in rows.iterrows():                                           # DataFrame.iterrows: one classification row at a time
                for col in ('Name (eng)', 'Name (orig)', 'Name (publication-eng)'):  # three spellings per region
                    if not isinstance(r[col], str): continue                         # skip empty cells
                    k = norm(r[col], heavy)                                          # the cleaned spelling
                    if k in look and look[k] != rid: clash.add(k)                    # two different rows share it: unusable
                    look.setdefault(k, rid)                                          # remember the spelling
            return {k: v for k, v in look.items() if k and k not in clash}           # ambiguous spellings are dropped
        def link(rows):                                                              # defined here: link units to rows, strictest evidence first
            res, taken = {}, set()                                                   # unit -> row id, rows already used
            for heavy in (False, True):                                              # exact spellings first, then without generic words
                look = spell(rows, heavy)                                            # the lookup for this pass
                for cols in (('name', 'name_en'), ('gn_name', 'woe_name', 'name_alt', 'name_local')):  # main names first, alternatives second
                    for idx, r in n.iterrows():                                      # each Natural Earth unit
                        if idx in res: continue                                      # already linked
                        for col in cols:                                             # each spelling of the unit
                            cand = [norm(x, heavy) for x in str(r[col]).split('|')] if isinstance(r[col], str) else []
                            got = [look[c] for c in cand if c in look and look[c] not in taken]  # rows with that spelling, still free
                            if got: res[idx] = got[0]; taken.add(got[0]); break
            return spell(rows, True), res, taken
        cand2, cand3 = link(t2), link(t3)                                            # try both levels
        level = 2 if len(cand2[1]) >= len(cand3[1]) else 3                           # use whichever links more units
        look, res, taken = cand2 if level == 2 else cand3                            # the winning level
        parent = (lambda rid: rid) if level == 2 else (lambda rid: names.loc[rid, 'Hierarchical relations'])  # small regions report their large region
        assign = {idx: parent(rid) for idx, rid in res.items()}                      # unit -> large region code
        free = {k: v for k, v in look.items() if v not in taken}                     # spellings of rows not yet used
        for idx, r in n.iterrows():                                                  # hand-checked links and close spellings for the rest
            key = r['name'] if isinstance(r['name'], str) else ''                    # the unit's main name
            if key in man:                                                           # a hand-checked link always wins
                if man[key]: assign[idx] = man[key]                                  # an empty value means: deliberately no region
                else: assign.pop(idx, None)
                continue
            if idx in assign: continue                                               # already linked
            close = difflib.get_close_matches(norm(key, True), list(free), n=1, cutoff=0.8) or difflib.get_close_matches(norm(r['name_en'], True) if isinstance(r['name_en'], str) else '', list(free), n=1, cutoff=0.8)
            if close: rid = free[close[0]]; assign[idx] = parent(rid); note.append(f'close match: {key} | {r["name_en"]} -> {rid} ({names.loc[rid, "Name (eng)"]})')
            else: note.append(f'UNMATCHED unit: {key} | {r["name_en"]} | {r["type_en"]}')
        assign = {k: v for k, v in assign.items() if v in codes}                     # keep only regions that have data
    absorb = MANUAL.get('_absorb', {}).get(iso, {})                                  # regions whose figures are already counted inside another region
    assign = {k: absorb.get(v, v) for k, v in assign.items()}                        # their units join the containing region
    codes = [c for c in codes if c not in absorb]                                    # and their own figures are left out
    if absorb: note.append(f'absorbed (already counted inside): {absorb}')
    for pair in MANUAL.get('_merge', {}).get(iso, []): grp.join(pair[0], pair[1]); note.append(f'merged by hand: {pair}')
    regions = {}                                                                     # merge group -> its codes and units
    for c in codes: regions.setdefault(grp.find(c), {'codes': [], 'units': []})['codes'].append(c)
    for idx, c in assign.items(): regions[grp.find(c)]['units'].append(idx)
    final = []                                                                       # the country's finished regions
    for key, r in regions.items():                                                   # each region
        if not r['units']: note.append(f'NO SHAPE for {r["codes"]} ({[names.loc[c, "Name (eng)"] for c in r["codes"] if c in names.index]})'); continue
        official_name = names.loc[r['codes'][0], 'Name (eng)'] if r['codes'][0] in names.index else r['codes'][0]  # the OECD's English name
        plain = n.loc[r['units'][0], 'name_en'] if isinstance(n.loc[r['units'][0], 'name_en'], str) else n.loc[r['units'][0], 'name']  # Natural Earth's everyday English name
        rid = '+'.join(sorted(r['codes']))                                           # the region's id
        if rid in MANUAL.get('_names', {}): name = MANUAL['_names'][rid]             # a hand-set name wins
        elif len(r['units']) == 1 and isinstance(plain, str) and plain: name = plain # one unit: its everyday name
        elif len(r['codes']) == 1: name = official_name                              # several units, one region: the OECD name
        else: name = ' and '.join(names.loc[c, 'Name (eng)'] for c in sorted(r['codes']))
        geom = unary_union([n.loc[u, 'geometry'] for u in r['units']])               # shapely unary_union: one outline for the region
        if method == 'position':                                                     # compare with the reference outline
            mine = unary_union([n_ea.loc[u, 'geometry'] for u in r['units']]); theirs = unary_union([ref[c][1] for c in r['codes']])
            iou = mine.intersection(theirs).area / mine.union(theirs).area           # shared area over combined area
            if iou < 0.8: note.append(f'LOW OVERLAP {iou:.2f} for {name} {r["codes"]}')
        km2 = gpd.GeoSeries([geom], crs='EPSG:4326').to_crs(EA).area.iloc[0] / 1e6       # the outline's own area in km2
        official = sum(AREA.get(c, float('nan')) for c in r['codes'])                # the area implied by OECD population and density
        ratio = km2 / official if official == official and official > 0 else None    # NaN != NaN, so this skips regions without a figure
        lo, hi = (0.3, 2.2) if official == official and official < 3000 else (0.8, 1.25)  # small regions get a wider tolerance
        if ratio is None: note.append(f'no official area for {name} {r["codes"]}')
        elif not lo <= ratio <= hi: note.append(f'AREA MISMATCH {ratio:.2f} for {name} {r["codes"]}: outline {km2:,.0f} km2 vs official {official:,.0f} km2')
        name = re.sub(r' (Voivodeship|Prefecture|Province|Department|Oblast)$', '', str(name))  # drop a trailing generic word
        final.append({'id': '+'.join(sorted(r['codes'])), 'name': str(name).strip(), 'tl2': sorted(r['codes']), 'units': [n.loc[u, 'name'] for u in r['units']], 'geometry': geom})
    seen = {}                                                                        # how often each name occurs in this country
    for r in final: seen[r['name']] = seen.get(r['name'], 0) + 1
    for r in final:                                                                  # two regions must never share a name
        if seen[r['name']] > 1: r['name'] = names.loc[r['tl2'][0], 'Name (eng)']; note.append(f'duplicate name resolved with the OECD name: {r["name"]}')
    used = {u for r in final for u in r['units']}                                    # unit names that ended up in a region
    left = [x for x in n['name'] if x not in used]                                   # units without a region
    out[iso] = final                                                                 # keep the country
    print(f'{iso} {method:8s} tl2 {len(codes):3d} -> regions {len(final):3d} | units {len(n):3d} unused {len(left)} {left[:6] if left else ""}')
    for x in note: print('     ', x)
if only:                                                                             # a partial run prints the full table for reading
    for iso, regs in out.items():
        for r in sorted(regs, key=lambda r: r['id']): print('   ', r['id'], '|', r['name'], '<-', r['units'][:6])
if not only:                                                                         # a full run writes the outlines and the index
    pieces = []                                                                      # one row per region, all countries
    for iso, regs in out.items():                                                    # every country
        for r in regs: pieces.append({'iso': iso, 'id': r['id'], 'geometry': r['geometry']})
    g = gpd.GeoDataFrame(pieces, crs='EPSG:4326')                                    # geopandas.GeoDataFrame: table with shapes
    (OUT / 'shapes').mkdir(parents=True, exist_ok=True)                              # make sure the output folder exists
    area = g.to_crs('EPSG:6933').area.groupby(g.iso).sum() / 1e6                         # each country's total region area in km2
    sizes = {}                                                                           # resulting file size per country
    for iso in sorted(g.iso.unique()):                                                   # one country at a time
        part = g[g.iso == iso][['id', 'geometry']].copy()                                # only the id travels with each shape
        step = min(6000, max(300, (area[iso] ** 0.5) * 1.75))                            # detail to keep, in metres: about 0.7 screen pixels when the country fills the map
        flat = part.to_crs('EPSG:6933')                                                  # equal-area copy for measuring islands
        kept = []                                                                        # the shapes after dropping specks
        for geom, fgeom in zip(part.geometry, flat.geometry):                            # built-in zip: each shape with its equal-area twin
            polys = list(geom.geoms) if geom.geom_type == 'MultiPolygon' else [geom]     # the separate pieces of the region
            fl = list(fgeom.geoms) if fgeom.geom_type == 'MultiPolygon' else [fgeom]     # the same pieces, measurable
            big = max(range(len(polys)), key=lambda j: fl[j].area)                       # the largest piece is always kept
            keep = [q for j, q in enumerate(polys) if j == big or fl[j].area >= (step * 2.5) ** 2]  # drop islands too small to see
            kept.append(MultiPolygon(keep))                                              # shapely MultiPolygon: the region's remaining pieces
        part['geometry'] = kept                                                          # use the cleaned shapes
        raw = WORK / f'{iso}.geojson'                                  # the unsimplified outlines
        part.to_file(raw, driver='GeoJSON')                                              # GeoDataFrame.to_file: write them
        simp = WORK / f'{iso}.simple.geojson'                          # the simplified outlines
        subprocess.run(['npx', '--yes', 'mapshaper', raw, '-simplify', 'weighted', f'interval={step:.0f}', 'keep-shapes',  # subprocess.run: simplify shared borders together
                        '-clean', '-o', 'gj2008', 'precision=0.0001', simp], check=True, capture_output=True)
        stitched = subprocess.run(['npx', '--yes', '-p', 'd3-geo-projection', 'geostitch', simp], check=True, capture_output=True).stdout  # rejoin shapes that were cut at the 180th meridian
        topo = subprocess.run(['npx', '--yes', '-p', 'topojson-server', 'geo2topo', '-q', '1e5', 'regions=-'], input=stitched, check=True, capture_output=True).stdout  # shared borders stored once
        t = json.loads(topo)                                                             # json.loads: parse the result
        ids = sorted(x['properties']['id'] for x in t['objects']['regions']['geometries'])  # the regions that survived
        assert ids == sorted(part.id), (iso, set(part.id) ^ set(ids))                    # every region must still be there
        for feat in json.loads(stitched)['features']:                                # winding check on the stitched outlines
            polys = feat['geometry']['coordinates'] if feat['geometry']['type'] == 'MultiPolygon' else [feat['geometry']['coordinates']]
            for poly in polys:                                                       # each piece of the region
                ring = poly[0]                                                       # its outer ring
                if max(x for x, _ in ring) - min(x for x, _ in ring) > 180: ring = [(x + 360 if x < 0 else x, y) for x, y in ring]  # a ring across the 180th meridian: shift its western part east
                twice = sum((x2 - x1) * (y2 + y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:]))  # shoelace sum; positive means clockwise
                assert twice > 0 or len(ring) < 5, (iso, feat['properties']['id'], 'outer ring is not clockwise')
        dest = OUT / 'shapes' / f'{iso}.json'                                    # the finished file
        dest.write_text(json.dumps(t, separators=(',', ':')))                             # json.dumps with compact separators
        sizes[iso] = dest.stat().st_size                                                  # remember its size
        print(f'{iso} regions {len(ids):3d} step {step:5.0f} m  {sizes[iso] / 1000:7.1f} kB')
    print('total', round(sum(sizes.values()) / 1e6, 2), 'MB')

    index = {}                                                                       # which regions exist and which OECD codes feed each of them
    for iso, regs in sorted(out.items()):                                            # every country, alphabetically
        index[iso] = {'level': MANUAL['_level'][iso], 'regions': [{'id': r['id'], 'name': r['name'], 'tl2': r['tl2']} for r in sorted(regs, key=lambda r: r['id'])]}
        if iso in MANUAL.get('_note', {}): index[iso]['note'] = MANUAL['_note'][iso] # a caveat shown in the app
        if iso in MANUAL.get('_hide_cover', []): index[iso]['hide_cover'] = True     # the national figure is unusable as a yardstick for this country
        if iso in MANUAL.get('_min_cover', {}): index[iso]['min_cover'] = MANUAL['_min_cover'][iso]  # tells the data check how far below the national total the regions may fall
    (OUT / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1)) # json.dumps: write the index
    print('wrote', sum(len(v['regions']) for v in index.values()), 'regions in', len(index), 'countries')
