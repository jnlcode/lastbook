#!/usr/bin/env python3
"""Sri Aman district (Sarawak, MY-13): a trial offline map cut from OpenStreetMap.

  python3 tools/build_region_my_sri_aman.py build malaysia-singapore-brunei-latest.osm.pbf
  python3 tools/build_region_my_sri_aman.py check    # validates data/; exits non-zero on any failure
  python3 tools/build_region_my_sri_aman.py demo     # adds an empty library beside it, then prints the command below
  python3 server.py --data derived/regions/MY-13-SRI-AMAN/demo --no-index   # the map and place search, offline

The input is Geofabrik's Malaysia, Singapore and Brunei extract (OpenStreetMap, ODbL 1.0, "© OpenStreetMap
contributors"), from https://download.geofabrik.de/asia/malaysia-singapore-brunei.html . This program never uses the
network and only reads that file. It writes the rows near Sri Aman into the table layout of Geofabrik's GeoPackages,
so tools/build_map.py draws the map unchanged.

Everything goes under derived/regions/MY-13-SRI-AMAN/. A build stages into data.new/ and replaces data/ only once the
staging passes check. What this build holds and lacks: docs/MAP-MY-13-SRI-AMAN.md.

The build step needs pyosmium (pip install osmium) on the build machine; check, demo and the app do not.
"""
import argparse
import contextlib
import hashlib
import json
import math
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build_map import gpkg_parts  # noqa: E402

REGION = 'MY-13-SRI-AMAN'
DISTRICT = 'Sri Aman'
BASE = ROOT / 'derived' / 'regions' / REGION
DATA = BASE / 'data'
SOURCE_PAGE = 'https://download.geofabrik.de/asia/malaysia-singapore-brunei.html'
MARGIN = 0.05       # degrees, about 5.5 km: roads and rivers carry on a little past the district line
MALAYSIA_WEST_BORNEO = (109.0, 0.5, 113.0, 3.0)     # where the district must lie; a namesake elsewhere is refused
# Pantu and Lingga were part of Sri Aman until December 2021 and are now districts of their own. Simanggang still
# serves both, so the box is widened to hold the two towns (their points in OpenStreetMap, lon and lat).
NEIGHBOUR_TOWNS = {'Pantu': (111.1178, 1.1401), 'Lingga': (111.1701, 1.3519)}
TOWN = 'Simanggang'     # OpenStreetMap's name for the district town, which people also call Sri Aman
DISTRICT_KM2 = (1000, 1350)     # 1,163 km2 in the OpenStreetMap outline of 29 December 2026

# The columns tools/build_map.py reads beyond (geom, fclass, name), as in Geofabrik's free GeoPackages.
MAP_TABLES = {
    'gis_osm_water_a_free': (), 'gis_osm_natural_a_free': (), 'gis_osm_protected_areas_a_free': (),
    'gis_osm_landuse_a_free': (), 'gis_osm_waterways_free': (), 'gis_osm_railways_free': (),
    'gis_osm_roads_free': ('ref',), 'gis_osm_buildings_a_free': (), 'gis_osm_places_free': ('population',),
    'gis_osm_pois_free': (), 'gis_osm_pois_a_free': (), 'gis_osm_natural_free': (),
}
ROADS = {'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential', 'living_street',
         'pedestrian', 'busway', 'service', 'footway', 'path', 'cycleway', 'steps', 'bridleway',
         'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link'}
WATERWAYS = {'river', 'stream', 'canal', 'drain'}
RAILWAYS = {'rail', 'light_rail', 'narrow_gauge', 'monorail', 'subway', 'tram'}
PLACES = {'city', 'town', 'village', 'hamlet', 'suburb', 'quarter', 'neighbourhood', 'locality', 'island', 'islet',
          'farm', 'isolated_dwelling'}
LANDUSE = {'forest', 'grass', 'meadow', 'recreation_ground', 'cemetery', 'allotments', 'farmland', 'orchard',
           'vineyard', 'farmyard', 'residential', 'commercial', 'retail', 'industrial', 'military', 'quarry', 'landfill'}
# (key, value) in OpenStreetMap to the class the app knows; the first match wins.
POIS = {
    ('amenity', 'hospital'): 'hospital', ('healthcare', 'hospital'): 'hospital',
    ('amenity', 'clinic'): 'clinic', ('healthcare', 'clinic'): 'clinic', ('healthcare', 'centre'): 'clinic',
    ('amenity', 'doctors'): 'doctors', ('healthcare', 'doctor'): 'doctors',
    ('amenity', 'pharmacy'): 'pharmacy', ('healthcare', 'pharmacy'): 'pharmacy', ('shop', 'chemist'): 'chemist',
    ('amenity', 'dentist'): 'dentist', ('healthcare', 'dentist'): 'dentist', ('amenity', 'veterinary'): 'veterinary',
    ('amenity', 'fire_station'): 'fire_station', ('amenity', 'police'): 'police',
    ('amenity', 'drinking_water'): 'drinking_water', ('man_made', 'water_tower'): 'water_tower',
    ('man_made', 'water_works'): 'water_works', ('amenity', 'fountain'): 'fountain',
    ('amenity', 'toilets'): 'toilet', ('amenity', 'shelter'): 'shelter',
    ('amenity', 'community_centre'): 'community_centre', ('amenity', 'townhall'): 'town_hall',
    ('amenity', 'school'): 'school', ('amenity', 'kindergarten'): 'kindergarten', ('amenity', 'college'): 'college',
    ('amenity', 'university'): 'university', ('amenity', 'library'): 'library',
    ('amenity', 'post_office'): 'post_office', ('amenity', 'courthouse'): 'courthouse',
    ('amenity', 'nursing_home'): 'nursing_home', ('amenity', 'fuel'): 'fuel',
    ('shop', 'supermarket'): 'supermarket', ('shop', 'convenience'): 'convenience',
    ('shop', 'doityourself'): 'doityourself', ('shop', 'hardware'): 'hardware',
    ('shop', 'garden_centre'): 'garden_centre', ('shop', 'bicycle'): 'bicycle_shop',
    ('shop', 'car_repair'): 'car_repair', ('tourism', 'camp_site'): 'camp_site',
    ('man_made', 'wastewater_plant'): 'wastewater_plant', ('man_made', 'communications_tower'): 'comms_tower',
    ('leisure', 'park'): 'park',
}


def log(*args):
    print(time.strftime('%H:%M:%S'), *args, flush=True)


def digest(path, name='sha256'):
    h = hashlib.new(name)
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------- OpenStreetMap tags to map rows ----

def poi_class(tags):
    for (key, value), cls in POIS.items():
        if tags.get(key) == value:
            return cls
    return None


def line_rows(tags):
    """(table, fclass) for each map line a way is drawn as."""
    road = tags.get('highway')
    if road == 'track':
        grade = tags.get('tracktype', '')
        yield 'gis_osm_roads_free', f'track_{grade}' if re.fullmatch('grade[1-5]', grade) else 'track'
    elif road == 'road':
        yield 'gis_osm_roads_free', 'unknown'
    elif road in ROADS:
        yield 'gis_osm_roads_free', road
    if tags.get('waterway') in WATERWAYS:
        yield 'gis_osm_waterways_free', tags['waterway']
    if tags.get('railway') in RAILWAYS:
        yield 'gis_osm_railways_free', tags['railway']


def area_rows(tags):
    """(table, fclass) for each map shape an area is drawn as. A place or help point drawn as an area is its own row."""
    natural, landuse, leisure = tags.get('natural'), tags.get('landuse'), tags.get('leisure')
    if natural == 'water' or tags.get('waterway') == 'riverbank' or landuse in ('reservoir', 'basin'):
        yield 'gis_osm_water_a_free', 'river' if tags.get('water') == 'river' or 'waterway' in tags else 'water'
    elif natural == 'wetland':
        yield 'gis_osm_water_a_free', 'wetland'
    elif natural == 'beach':
        yield 'gis_osm_natural_a_free', 'beach'
    elif landuse in LANDUSE:
        yield 'gis_osm_landuse_a_free', landuse
    elif landuse == 'farm':
        yield 'gis_osm_landuse_a_free', 'farmland'
    elif natural == 'wood':
        yield 'gis_osm_landuse_a_free', 'forest'
    elif natural in ('scrub', 'heath'):
        yield 'gis_osm_landuse_a_free', natural
    elif natural == 'grassland':
        yield 'gis_osm_landuse_a_free', 'grass'
    elif leisure == 'park':
        yield 'gis_osm_landuse_a_free', 'park'
    if tags.get('boundary') in ('protected_area', 'national_park') or leisure == 'nature_reserve':
        yield 'gis_osm_protected_areas_a_free', 'protected_area'
    if tags.get('building', 'no') != 'no':
        yield 'gis_osm_buildings_a_free', 'building'


# ------------------------------------------------------------------------- geometry ----

GPKG_HEAD = b'GP\x00\x01' + struct.pack('<i', 4326)     # little-endian, no envelope


def point_blob(lon, lat):
    return GPKG_HEAD + struct.pack('<BIdd', 1, 1, lon, lat)


def line_blob(points):
    return GPKG_HEAD + struct.pack('<BII', 1, 2, len(points)) + b''.join(struct.pack('<dd', *p) for p in points)


def area_blob(polygons):
    """polygons: [[outer ring, hole, ...], ...], each ring a list of (lon, lat)."""
    out = [GPKG_HEAD, struct.pack('<BII', 1, 6, len(polygons))]
    for rings in polygons:
        out.append(struct.pack('<BII', 1, 3, len(rings)))
        for ring in rings:
            out.append(struct.pack('<I', len(ring)))
            out.extend(struct.pack('<dd', *p) for p in ring)
    return b''.join(out)


def bounds(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def overlaps(a, b):
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def in_ring(x, y, ring):
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def in_area(x, y, polygons):
    return any(in_ring(x, y, rings[0]) and not any(in_ring(x, y, hole) for hole in rings[1:]) for rings in polygons)


def area_km2(polygons):
    def ring_km2(ring):
        scale = math.cos(math.radians(sum(p[1] for p in ring) / len(ring)))
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2 * 111.195 ** 2 * scale
    return sum(ring_km2(rings[0]) - sum(map(ring_km2, rings[1:])) for rings in polygons)


# ----------------------------------------------------------------------------- build ----

def polygons_of(area):
    def points(ring):
        return [(n.lon, n.lat) for n in ring if n.location.valid()]
    out = []
    for outer in area.outer_rings():
        rings = [points(outer)] + [points(inner) for inner in area.inner_rings(outer)]
        if len(rings[0]) >= 4:
            out.append([r for r in rings if len(r) >= 4])
    return out


def find_outlines(osmium, pbf):
    """(relation id, polygons) of the admin_level 6 outline named Sri Aman, and the polygons of Sarawak (level 4).
    The division around the district has the same name and level 5."""
    districts, states = [], []
    levels = osmium.filter.TagFilter(('admin_level', '4'), ('admin_level', '6'))
    for obj in osmium.FileProcessor(str(pbf)).with_areas(levels).with_filter(levels):
        if not obj.is_area() or obj.tags.get('boundary') != 'administrative':
            continue
        names = {obj.tags.get(k, '').strip().lower() for k in ('name', 'name:en', 'name:ms')}
        if obj.tags['admin_level'] == '4':
            if 'sarawak' in names:
                states.append(polygons_of(obj))
        elif any(re.fullmatch(r'(daerah )?sri aman( district)?', n) for n in names):
            polygons = polygons_of(obj)
            if polygons and overlaps(bounds([p for rings in polygons for p in rings[0]]), MALAYSIA_WEST_BORNEO):
                districts.append((obj.orig_id(), polygons))
    if len(districts) != 1 or len(states) != 1:
        raise SystemExit(f'expected one outline each for {DISTRICT} district and Sarawak, found {len(districts)} and {len(states)}')
    return *districts[0], states[0]


def cut_map(osmium, pbf, cut, box):
    """Every drawn feature whose extent meets the box, into the Geofabrik table layout at cut."""
    cut.parent.mkdir(parents=True, exist_ok=True)
    cut.unlink(missing_ok=True)
    db = sqlite3.connect(cut)
    kept = dict.fromkeys(MAP_TABLES, 0)
    try:
        for table, extra in MAP_TABLES.items():
            db.execute(f'CREATE TABLE {table} ({",".join(("geom", "fclass", "name") + extra)})')

        def add(table, blob, cls, tags):
            values = [blob, cls, tags.get('name') or tags.get('name:en') or tags.get('name:ms')]
            values += [tags.get(column) for column in MAP_TABLES[table]]
            if 'population' in MAP_TABLES[table]:
                values[-1] = int(values[-1]) if (values[-1] or '').isdigit() else None
            db.execute(f'INSERT INTO {table} VALUES ({",".join("?" * len(values))})', values)
            kept[table] += 1

        # Only these keys put anything on the map; the filter keeps the reader from building every other object
        keys = osmium.filter.KeyFilter('highway', 'waterway', 'railway', 'natural', 'landuse', 'leisure', 'boundary',
                                       'building', 'place', 'amenity', 'healthcare', 'shop', 'man_made', 'tourism')
        for obj in osmium.FileProcessor(str(pbf)).with_areas(keys).with_filter(keys):
            if obj.is_relation():
                continue        # a relation that is a shape comes back as an area
            if obj.is_node():
                lon, lat = obj.location.lon, obj.location.lat
                if not overlaps((lon, lat, lon, lat), box):
                    continue
                tags = dict(obj.tags)
                if tags.get('place') in PLACES:
                    add('gis_osm_places_free', point_blob(lon, lat), tags['place'], tags)
                if poi_class(tags):
                    add('gis_osm_pois_free', point_blob(lon, lat), poi_class(tags), tags)
                if tags.get('natural') == 'spring':
                    add('gis_osm_natural_free', point_blob(lon, lat), 'spring', tags)
            elif obj.is_way():
                points = [(n.lon, n.lat) for n in obj.nodes if n.location.valid()]
                if len(points) < 2 or not overlaps(bounds(points), box):
                    continue
                tags = dict(obj.tags)
                if tags.get('area') != 'yes':
                    for table, cls in line_rows(tags):
                        add(table, line_blob(points), cls, tags)
            else:
                polygons = polygons_of(obj)
                if not polygons:
                    continue
                extent = bounds([p for rings in polygons for p in rings[0]])
                if not overlaps(extent, box):
                    continue
                tags = dict(obj.tags)
                for table, cls in area_rows(tags):
                    add(table, area_blob(polygons), cls, tags)
                middle = (extent[0] + extent[2]) / 2, (extent[1] + extent[3]) / 2
                if overlaps(middle * 2, box):
                    if tags.get('place') in PLACES:
                        add('gis_osm_places_free', point_blob(*middle), tags['place'], tags)
                    if poi_class(tags):
                        add('gis_osm_pois_a_free', point_blob(*middle), poi_class(tags), tags)
        db.commit()
    finally:
        db.close()
    return kept


def build_map(cut, geo, box, data_as_of):
    """The map through the existing tools/build_map.py, with meta set to what this build holds."""
    national = geo / 'national.sqlite'
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_map.py'), str(cut), str(national)],
                   check=True, stdout=subprocess.DEVNULL)
    meta = {'source': 'OpenStreetMap contributors, via Geofabrik malaysia-singapore-brunei (ODbL 1.0), cut to the region box',
            'data_as_of': data_as_of, 'bounds': ','.join(f'{v:.6f}' for v in box), 'region': REGION,
            'help_points': 'all classes: OpenStreetMap (ODbL 1.0)'}
    db = sqlite3.connect(national)
    try:
        db.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)', meta.items())
        db.commit()
        db.execute('VACUUM')
        roads, buildings = (db.execute('SELECT count(*) FROM feat WHERE layer=?', (layer,)).fetchone()[0] for layer in ('road', 'bldg'))
        pois = dict(db.execute('SELECT cls,count(*) FROM poi GROUP BY cls ORDER BY cls'))
    finally:
        db.close()
    # map.sqlite carries the tables and meta but no rows, as in a US state map
    empty = sqlite3.connect(geo / 'map.sqlite')
    try:
        empty.executescript('''CREATE TABLE feat(id INTEGER PRIMARY KEY, layer TEXT, cls TEXT, name TEXT, minz INTEGER, geom BLOB);
          CREATE VIRTUAL TABLE feat_idx USING rtree(id, minx, maxx, miny, maxy, minz, maxz);
          CREATE TABLE poi(id INTEGER PRIMARY KEY, cls TEXT, name TEXT, lon REAL, lat REAL);
          CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);''')
        empty.executemany('INSERT INTO meta VALUES (?,?)', meta.items())
        empty.commit()
    finally:
        empty.close()
    return {'roads': roads, 'buildings': buildings, 'pois': pois}


def road_points(blob):
    """The vertices of a stored line: see pack() in tools/build_map.py."""
    values = struct.unpack(f'<{len(blob) // 4}i', blob)
    points, at = [], 1
    for _ in range(values[0]):
        n, at, x, y = values[at], at + 1, 0, 0
        for i in range(n):
            x, y = x + values[at + 2 * i], y + values[at + 2 * i + 1]
            points.append((x / 1e6, y / 1e6))
        at += 2 * n
    return points


def build_places(cut, geo, box, sarawak):
    """The place finder: the district, villages and other named places, named points, and roads by name and by number.
    There is no open house-number data here, so a road is one entry at a point on the road. The detail line stays
    short on purpose: a word in it matches every search for that word."""
    def where(lon, lat):
        return 'Sarawak' if in_area(lon, lat, sarawak) else 'outside Sarawak'
    db = sqlite3.connect(geo / 'places.sqlite')
    national = sqlite3.connect(f"file:{geo / 'national.sqlite'}?mode=ro", uri=True)
    counts = {}
    try:
        db.executescript('''CREATE TABLE place(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, detail TEXT, lat REAL, lon REAL, rank INTEGER, source TEXT);
          CREATE VIRTUAL TABLE place_fts USING fts5(name, detail, content='place', content_rowid='id', tokenize='unicode61');''')

        def add(group, rows):
            db.executemany('INSERT INTO place(name,kind,detail,lat,lon,rank,source) VALUES (?,?,?,?,?,?,?)',
                           [(name, kind, where(lon, lat), lat, lon, rank, 'OpenStreetMap') for name, kind, lon, lat, rank in rows])
            counts[group] = len(rows)
        rows = []
        for cls, name, geom in national.execute("SELECT cls,name,geom FROM feat WHERE layer='place' AND name IS NOT NULL"):
            (lon, lat), = road_points(geom)
            rows.append((name, cls.replace('_', ' '), lon, lat, 1))
        add('places', rows)
        # "Sri Aman" lands on the town, where the hospital and offices are, not on the middle of the district
        add('district', [(DISTRICT, 'district', lon, lat, 1) for name, kind, lon, lat, _ in rows
                         if name == TOWN and kind in ('city', 'town')])
        add('points', [(name, cls.replace('_', ' '), lon, lat, 4) for cls, name, lon, lat in
                       national.execute("SELECT cls,name,lon,lat FROM poi WHERE name IS NOT NULL AND name<>''")])
        # From the cut and not the map, which keeps a road's number only where it has no name
        roads = {}
        with contextlib.closing(sqlite3.connect(f'file:{cut}?mode=ro', uri=True)) as source:
            for geom, name, ref in source.execute('SELECT geom,name,ref FROM gis_osm_roads_free'):
                labels = {(name, 'road')} | {(number.strip(), 'road number') for number in (ref or '').split(';')}
                for label in labels:
                    if label[0]:
                        flat, = gpkg_parts(geom)
                        roads.setdefault(label, []).extend(zip(flat[0::2], flat[1::2]))
        for group, kind in (('roads', 'road'), ('road_numbers', 'road number')):
            rows = []
            for (label, k), points in sorted(roads.items()):
                if k == kind:
                    inside = sorted(p for p in points if overlaps(p * 2, box)) or sorted(points)
                    rows.append((label, kind, *inside[len(inside) // 2], 3))
            add(group, rows)
        db.execute("INSERT INTO place_fts(place_fts) VALUES ('rebuild')")
        db.commit()
        db.execute('VACUUM')
    finally:
        national.close()
        db.close()
    return counts


def build(pbf):
    try:
        import osmium
        import osmium.filter
    except ImportError:
        raise SystemExit('the build step needs pyosmium: pip install osmium')
    pbf = Path(pbf)
    if not pbf.is_file():
        raise SystemExit(f'no such file: {pbf}')
    started = time.time()
    staging, previous = BASE / 'data.new', BASE / 'data.old'
    if previous.exists() and not DATA.exists():
        previous.rename(DATA)       # an earlier build stopped between the two renames at the end
    for leftover in (staging, previous):
        if leftover.exists():
            shutil.rmtree(leftover)
    geo = staging / 'derived' / 'geo'
    geo.mkdir(parents=True)
    with osmium.io.Reader(str(pbf)) as reader:
        data_as_of = reader.header().get('osmosis_replication_timestamp', '')
    log('outlines')
    relation, district, sarawak = find_outlines(osmium, pbf)
    outline = bounds([p for rings in district for p in rings[0]])
    outline_and_towns = bounds([outline[:2], outline[2:], *NEIGHBOUR_TOWNS.values()])
    box = tuple(edge + (MARGIN if i > 1 else -MARGIN) for i, edge in enumerate(outline_and_towns))
    log(f'{DISTRICT}: {area_km2(district):,.0f} km2, box', [round(v, 4) for v in box])
    log('cutting the map')
    cut = BASE / 'work' / 'cut.gpkg'
    kept = cut_map(osmium, pbf, cut, box)
    log('drawing tables (tools/build_map.py)')
    counts = {'cut': kept, **build_map(cut, geo, box, data_as_of), 'places': build_places(cut, geo, box, sarawak)}
    files = {f.relative_to(staging).as_posix(): f.stat().st_size for f in sorted(geo.glob('*.sqlite'))}
    (staging / 'map-set.json').write_text(json.dumps({'name': REGION, 'files': files, 'bytes': sum(files.values()),
                                                      'seconds': round(time.time() - started)}, indent=1), encoding='utf-8')
    outputs = {f.relative_to(staging).as_posix(): {'bytes': f.stat().st_size, 'sha256': digest(f)}
               for f in sorted(staging.rglob('*')) if f.is_file()}
    report = {'region': REGION, 'built': time.strftime('%Y-%m-%dT%H:%M:%S'), 'bbox': box,
              'district': {'osm_relation': relation, 'km2': round(area_km2(district)), 'bbox': outline},
              'source': {'file': pbf.name, 'page': SOURCE_PAGE, 'data_as_of': data_as_of, 'bytes': pbf.stat().st_size,
                         'md5': digest(pbf, 'md5'), 'sha256': digest(pbf), 'licence': 'ODbL 1.0',
                         'attribution': '© OpenStreetMap contributors'},
              'counts': counts, 'outputs': outputs}
    (staging / 'build.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    log('built in', round(time.time() - started), 's;', json.dumps(counts, ensure_ascii=False))
    failures = check(staging)
    if failures:
        raise SystemExit(f'{len(failures)} check(s) failed: {DATA} is unchanged; the failed build is in {staging}')
    if DATA.exists():
        DATA.rename(previous)
    try:
        staging.rename(DATA)
    except OSError:
        if previous.exists():
            previous.rename(DATA)
        raise
    if previous.exists():
        shutil.rmtree(previous)
    shutil.rmtree(cut.parent)
    log('in place:', DATA)


# ----------------------------------------------------------------------------- check ----

def check(root=None):
    """The built data folder (staging or in place). Prints each result and returns the failed ones."""
    root = root or DATA
    failures = []

    def expect(ok, what):
        print(('ok    ' if ok else 'FAIL  ') + what)
        if not ok:
            failures.append(what)
    if not (root / 'build.json').exists():
        raise SystemExit(f'no build.json in {root}; run the build step first')
    report = json.loads((root / 'build.json').read_text(encoding='utf-8'))
    for rel, info in report['outputs'].items():
        f = root / rel
        expect(f.is_file() and f.stat().st_size == info['bytes'] and digest(f) == info['sha256'], f'{rel}: size and SHA-256 as built')
    map_set = json.loads((root / 'map-set.json').read_text(encoding='utf-8'))
    expect(map_set['name'] == REGION, f'map-set.json name is {REGION}')
    for rel in map_set['files']:
        db = sqlite3.connect(f'file:{root / rel}?mode=ro', uri=True)
        expect(db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', f'{rel}: SQLite integrity')
        db.close()
    km2 = report['district']['km2']
    expect(DISTRICT_KM2[0] <= km2 <= DISTRICT_KM2[1], f'the district outline is whole: {km2:,} km2')
    west, south, east, north = report['bbox']
    national = sqlite3.connect(f"file:{root / 'derived/geo/national.sqlite'}?mode=ro", uri=True)
    # Floors well under the 29 December 2026 counts, to catch a broken cut and not ordinary edits
    for layer, low in (('road', 1000), ('bldg', 5000), ('place', 150), ('waterway', 20)):
        n = national.execute('SELECT count(*) FROM feat WHERE layer=?', (layer,)).fetchone()[0]
        expect(n >= low, f'{layer} features: {n:,} (expected at least {low:,})')
    for cls, low in (('hospital', 1), ('clinic', 3), ('pharmacy', 4), ('fire_station', 1), ('police', 2), ('school', 10)):
        n = national.execute('SELECT count(*) FROM poi WHERE cls=?', (cls,)).fetchone()[0]
        expect(n >= low, f'help points {cls}: {n:,} (expected at least {low:,})')
    outside = national.execute('SELECT count(*) FROM poi WHERE lon NOT BETWEEN ? AND ? OR lat NOT BETWEEN ? AND ?',
                               (west, east, south, north)).fetchone()[0]
    expect(outside == 0, f'every help point is inside the box ({outside} outside)')
    national.close()
    places = sqlite3.connect(f"file:{root / 'derived/geo/places.sqlite'}?mode=ro", uri=True)
    for name in (DISTRICT, TOWN, *NEIGHBOUR_TOWNS):
        n = places.execute('SELECT count(*) FROM place_fts f JOIN place p ON p.id=f.rowid WHERE place_fts MATCH ? AND p.name=?',
                           (f'"{name}"', name)).fetchone()[0]
        expect(n > 0, f'the place finder knows {name}')
    numbers = places.execute("SELECT count(*) FROM place WHERE kind='road number'").fetchone()[0]
    expect(numbers > 0, f'roads can be found by number: {numbers}')
    places.close()
    return failures


def demo():
    """A data folder for trying the map alone: the app also needs a library, so this adds an empty one."""
    folder = BASE / 'demo'
    (folder / 'library-data').mkdir(parents=True, exist_ok=True)
    (folder / 'library-data' / 'catalog.json').write_text('[]\n', encoding='utf-8')
    link = folder / 'derived'
    if not link.exists():
        try:
            link.symlink_to(Path('..') / 'data' / 'derived', target_is_directory=True)
        except OSError:       # Windows without symlink rights: a copy works the same
            shutil.copytree(DATA / 'derived', link)
    print(f'python3 server.py --data {folder.relative_to(ROOT)} --no-index')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    steps = parser.add_subparsers(dest='step', required=True)
    steps.add_parser('build').add_argument('pbf', help='the Geofabrik malaysia-singapore-brunei .osm.pbf')
    steps.add_parser('check')
    steps.add_parser('demo')
    args = parser.parse_args()
    if args.step == 'build':
        build(args.pbf)
    elif args.step == 'demo':
        demo()
    elif check():
        raise SystemExit('some checks failed')
    else:
        print('all checks passed')


if __name__ == '__main__':
    main()
