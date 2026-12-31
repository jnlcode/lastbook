#!/usr/bin/env python3
"""Offline maps for Malaysia, cut from OpenStreetMap: the peninsula as one map (MY-PENINSULA)
or by state (MY-01 to MY-11), Sabah with Labuan (MY-12), Sarawak (MY-13), and the Sri Aman trial (MY-13-SRI-AMAN).

  python3 tools/build_region_my.py build MY-13 malaysia-singapore-brunei-latest.osm.pbf
  python3 tools/build_region_my.py check MY-13    # validates data/; exits non-zero on any failure
  python3 tools/build_region_my.py demo MY-13     # adds an empty library beside it, then prints the command below
  python3 server.py --data derived/regions/MY-13/demo --no-index   # the map and place search, offline

The input is Geofabrik's Malaysia, Singapore and Brunei extract (OpenStreetMap, ODbL 1.0, "© OpenStreetMap
contributors"), from https://download.geofabrik.de/asia/malaysia-singapore-brunei.html . This program never uses the
network and only reads that file. It writes the rows in the region's box into the table layout of Geofabrik's
GeoPackages, so tools/build_map.py draws the map unchanged, then adds the sea from the coastline.

Everything goes under derived/regions/<region>/. A build stages into data.new/ and replaces data/ only once the
staging passes check. What the builds hold and lack: docs/MAP-MY-PENINSULA.md, docs/MAP-MY-12.md, docs/MAP-MY-13.md and
docs/MAP-MY-13-SRI-AMAN.md.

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

from tools.build_map import MAP_SCHEMA, bbox, gpkg_parts, pack  # noqa: E402

REGIONS = ROOT / 'derived' / 'regions'
SOURCE_PAGE = 'https://download.geofabrik.de/asia/malaysia-singapore-brunei.html'
MARGIN = 0.05       # degrees, about 5.5 km: roads and rivers carry on a little past the region's line
SEA_CELL = 0.25     # degrees: the land is stored in squares of about this size, so a tile reads only its own piece
TOWN = 'Simanggang'
# What people also search for, where OpenStreetMap gives the town another name: town, the other name and its kind
ALIASES = {TOWN: [('Sri Aman', 'district')], 'Bandar Victoria': [('Labuan', 'federal territory')], 'George Town': [('Penang', 'city')],
           'Bandaraya Melaka': [('Melaka', 'city'), ('Malacca', 'city')]}
NOT_HOSPITALS = {'Infapro', 'South Mangsee PHILIPPINES ISLAND'}     # a forest project and an island, tagged as hospitals

# state: the state the region is in or is. outline: (admin_level, name) of the region's own boundary, or box where the
# extract has no whole outline. reach: degrees past the box (west, south, east, north) where the sea is still drawn from
# the coastline; past that the app's own rough world outline takes over. None towards Indonesia and the Philippines, whose
# coast the extract does not have. towns: points the box must also hold (lon, lat).
# km2: what a whole outline measures. floors: well under what the 29 December 2026 data gave or was expected to give,
# to catch a broken cut and not ordinary edits. names: places the finder must know.
AREAS = {
    # Labuan shares this map. The box is the one docs/REGIONS-MY.md proposes: the extract cuts off Sabah's own outline.
    'MY-12': {
        'state': 'Sabah', 'box': (114.97, 3.96, 119.42, 7.54), 'reach': (0.5, 0, 0, 0),
        'features': {'road': 20000, 'bldg': 30000, 'place': 1500, 'waterway': 300, 'ocean': 1, 'island': 100},
        'pois': {'hospital': 15, 'clinic': 50, 'pharmacy': 40, 'fire_station': 10, 'police': 25, 'school': 200},
        'names': ('Kota Kinabalu', 'Sandakan', 'Tawau', 'Lahad Datu', 'Keningau', 'Ranau', 'Semporna', 'Kudat', 'Beaufort', 'Labuan')},
    'MY-13': {
        'state': 'Sarawak', 'outline': ('4', 'Sarawak'), 'reach': (0, 0, 0.5, 0.75), 'towns': {}, 'km2': (118000, 155000),
        'features': {'road': 20000, 'bldg': 50000, 'place': 2000, 'waterway': 500, 'ocean': 1, 'island': 100},
        'pois': {'hospital': 15, 'clinic': 60, 'pharmacy': 40, 'fire_station': 10, 'police': 30, 'school': 300},
        'names': ('Kuching', 'Sibu', 'Miri', 'Bintulu', 'Kapit', 'Limbang', 'Sri Aman', TOWN, 'Pantu', 'Lingga')},
    # Pantu and Lingga were part of Sri Aman until December 2021 and are now districts of their own. Simanggang still
    # serves both, so the box is widened to hold the two towns.
    'MY-13-SRI-AMAN': {
        'state': 'Sarawak', 'outline': ('6', 'Sri Aman'), 'reach': (0, 0, 0.5, 0.75), 'towns': {'Pantu': (111.1178, 1.1401), 'Lingga': (111.1701, 1.3519)}, 'km2': (1000, 1350),
        'features': {'road': 1000, 'bldg': 5000, 'place': 150, 'waterway': 20},
        'pois': {'hospital': 1, 'clinic': 3, 'pharmacy': 4, 'fire_station': 1, 'police': 2, 'school': 10},
        'names': ('Sri Aman', TOWN, 'Pantu', 'Lingga')},
}


def peninsular(state, box, reach, *names):
    """One state of the peninsula, in the box docs/REGIONS-MY.md proposes. The floors suit the smallest, Perlis."""
    return {'state': state, 'box': box, 'reach': reach, 'names': names,
            'features': {'road': 2000, 'bldg': 1000, 'place': 50, 'waterway': 5, 'ocean': 1, 'island': 1},
            'pois': {'hospital': 1, 'clinic': 3, 'pharmacy': 3, 'fire_station': 1, 'police': 3, 'school': 20}}


ALL_ROUND, NOT_NORTH, NOT_SOUTH = (0.5, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0), (0.5, 0, 0.5, 0.5)
AREAS.update({
    'MY-PENINSULA': {
        'state': 'Peninsular Malaysia', 'box': (99.49, 1.11, 104.71, 6.88), 'reach': (0, 0, 0, 0),
        'features': {'road': 200000, 'bldg': 200000, 'place': 5000, 'waterway': 1000, 'ocean': 1, 'island': 200},
        'pois': {'hospital': 100, 'clinic': 500, 'pharmacy': 300, 'fire_station': 80, 'police': 200, 'school': 1500},
        'names': ('Kuala Lumpur', 'Putrajaya', 'Shah Alam', 'George Town', 'Ipoh', 'Alor Setar', 'Kangar', 'Kota Bharu',
                  'Kuala Terengganu', 'Kuantan', 'Seremban', 'Johor Bahru', 'Muar', 'Gua Musang')},
    'MY-01': peninsular('Johor', (102.32, 1.11, 104.71, 3.09), NOT_SOUTH, 'Johor Bahru', 'Muar', 'Kluang'),
    'MY-02': peninsular('Kedah', (99.49, 4.93, 101.29, 6.70), NOT_NORTH, 'Alor Setar', 'Kulim'),
    'MY-03': peninsular('Kelantan', (101.18, 4.39, 102.82, 6.40), NOT_NORTH, 'Kota Bharu', 'Gua Musang'),
    'MY-04': peninsular('Melaka', (101.82, 1.89, 102.75, 2.65), ALL_ROUND, 'Alor Gajah', 'Jasin'),
    'MY-05': peninsular('Negeri Sembilan', (101.56, 2.22, 102.86, 3.43), ALL_ROUND, 'Seremban', 'Port Dickson'),
    'MY-06': peninsular('Pahang', (101.18, 2.30, 103.79, 4.93), ALL_ROUND, 'Kuantan', 'Temerloh'),
    'MY-07': peninsular('Pulau Pinang', (100.02, 4.97, 100.71, 5.74), ALL_ROUND, 'George Town'),
    'MY-08': peninsular('Perak', (99.94, 3.51, 101.91, 6.09), ALL_ROUND, 'Ipoh', 'Taiping'),
    'MY-09': peninsular('Perlis', (99.97, 6.10, 100.53, 6.88), NOT_NORTH, 'Kangar'),
    'MY-10': peninsular('Selangor', (100.65, 2.44, 102.12, 4.02), ALL_ROUND, 'Kuala Lumpur', 'Putrajaya', 'Shah Alam'),
    'MY-11': peninsular('Terengganu', (102.23, 3.74, 103.85, 6.00), ALL_ROUND, 'Kuala Terengganu', 'Dungun'),
})
# Level 4 outlines by any name they carry in OpenStreetMap
STATES = {name: name for name in ('Johor', 'Kedah', 'Kelantan', 'Melaka', 'Negeri Sembilan', 'Pahang', 'Pulau Pinang', 'Perak', 'Perlis',
                                  'Selangor', 'Terengganu', 'Sabah', 'Sarawak', 'Kuala Lumpur', 'Labuan', 'Putrajaya')}
STATES.update({'Penang': 'Pulau Pinang', 'Malacca': 'Melaka'})
PHILIPPINES = {'Turtle Islands', 'Sitangkai', 'Sibutu', 'Mapun'}     # municipalities the extract takes in beside Sabah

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


ROOFS = {'public_transport', 'picnic_shelter', 'gazebo', 'pavilion', 'sun_shelter', 'field_shelter'}


def log(*args):
    print(time.strftime('%H:%M:%S'), *args, flush=True)


def digest(path, name='sha256'):
    h = hashlib.new(name)
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------- OpenStreetMap tags to map rows ----

def named_hospital(name):
    """The class of a place tagged as a hospital, going by its name. Many are one ward, workshop or shop, and someone in
    an emergency should not be sent to those. A name that says nothing either way stays a hospital."""
    def says(words):
        return re.search(rf'\b({words})', name, re.I)
    if name in NOT_HOSPITALS or re.match(r'pejabat kesihatan\b', name, re.I):
        return None
    if re.match(r'(poli)?klinik\b|pusat kesih[ai]tan\b', name, re.I) or says(r'polyclinic\b'):
        return 'clinic'
    if says('hospital|hopital|pusat sains'):
        return 'hospital'
    if says(r'dental|pergigian'):
        return 'dentist'
    if says(r'pharmacy$') or name.lower() == 'farmasi':
        return 'pharmacy'
    if says('nursing home'):
        return 'nursing_home'
    if says('optical|physio|rehab|wellness|chiropractic|spinecare|ayurved|tcm|testing|healthcare( centre)?$|shi yi tang|medicine center|finance|xray|therapy cent') or re.search('中医', name):
        return None
    if re.match(r'(blok|block|jabatan|unit|ward|wad|dewan|komplek?s|makmal|operation theatre|emergency|central sterile|cssd|radicare|'
                r'jkkp|farmasi|fakulti|dermatologi|radioterapi|kuarters|nursing training|ecm|national blood bank|women.s section|'
                r'out ?patient|psychiatry services|accident and emergency|medical reception)\b', name, re.I) or says('main lobby|mortuary'):
        return None
    if says(r"clinics?\b|pku\b|urgent care|dialysis|skin|doctor"):
        return 'clinic'
    return 'hospital'


def latin_name(tags):
    """The name to show: the Rumi part of a name written in both Jawi and Rumi, or a Malay or English name where the
    main one has no Latin letters."""
    name = tags.get('name') or ''
    parts = [part.strip() for part in name.split(' / ') if re.search('[A-Za-z]', part)]
    if ' / ' in name and len(parts) == 1:
        return parts[0]
    if not re.search('[A-Za-z]', name):
        return tags.get('name:ms') or tags.get('name:en') or name or None
    return name


def poi_class(tags):
    if tags.get('amenity') == 'shelter' and (not tags.get('name') or tags.get('shelter_type') in ROOFS):
        return None     # most are unnamed roofs and bus stops, which someone in an emergency could take for a shelter
    if 'hospital' in (tags.get('amenity'), tags.get('healthcare')) and tags.get('name'):
        return named_hospital(tags['name'])
    if re.match(r'pejabat kesihatan\b', tags.get('name', ''), re.I):
        return None     # a health department's office, which treats nobody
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


class Outline:
    """Answers whether a point is inside a boundary. Edges are kept by latitude, so a state outline with a hundred
    thousand points answers as fast as a district's."""
    STEP = 0.02

    def __init__(self, polygons):
        self.rows = {}
        for rings in polygons:
            for ring in rings:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                    if y1 != y2:
                        for row in range(math.floor(min(y1, y2) / self.STEP), math.floor(max(y1, y2) / self.STEP) + 1):
                            self.rows.setdefault(row, []).append((x1, y1, x2, y2))

    def holds(self, x, y):      # even-odd over every ring, so a hole counts as outside
        hit = False
        for x1, y1, x2, y2 in self.rows.get(math.floor(y / self.STEP), ()):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                hit = not hit
        return hit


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


def district_name(name):
    return re.sub(r'^daerah | district$', '', name.strip(), flags=re.IGNORECASE)


def find_outlines(osmium, pbf, area):
    """The region's own outline as (relation id, polygons), and the labelled outlines that say where a place is:
    [(label, Outline)], the first match wins; and a (name, kind, lon, lat) for each district and state. The first is None for a region given as
    a box. The division around Sri Aman has the same name and level 5."""
    districts, states, countries = [], [], []
    levels = osmium.filter.TagFilter(('admin_level', '2'), ('admin_level', '4'), ('admin_level', '6'))
    for obj in osmium.FileProcessor(str(pbf)).with_areas(levels).with_filter(levels):
        if not obj.is_area() or obj.tags.get('boundary') != 'administrative':
            continue
        level = obj.tags['admin_level']
        names = [district_name(name) for name in (latin_name(dict(obj.tags)), obj.tags.get('name:en'), obj.tags.get('name:ms')) if name]
        polygons = polygons_of(obj)
        if not names or not polygons:
            continue
        found = (obj.orig_id(), names, polygons)
        if level == '6':
            districts.append(found)
        elif level == '4':
            state = next((STATES[key] for key in STATES for name in names if re.search(rf'\b{key}$', name)), None)
            if state:
                states.append((state, *found))
        elif level == '2' and {'Brunei', 'Singapore'} & set(names):
            countries.append(('Brunei' if 'Brunei' in names else 'Singapore', Outline(polygons)))
    outlines = [(state, Outline(polygons)) for state, _, _, polygons in states]
    log('states without an outline:', sorted(set(STATES.values()) - {state for state, _ in outlines}) or 'none')

    def samples(polygons):      # points inside the largest ring, the middle one first
        ring = max((rings[0] for rings in polygons), key=lambda ring: abs(area_km2([[ring]])))
        west, south, east, north = bounds(ring)
        inside, grid = Outline([[ring]]), [(i, j) for i in range(1, 20) for j in range(1, 20)]
        grid.sort(key=lambda at: math.dist(at, (10, 10)))
        points = [(west + (east - west) * i / 20, south + (north - south) * j / 20) for i, j in grid]
        return [point for point in points if inside.holds(*point)] or [ring[0]]
    where, own_districts, regions = [], [], []
    for relation, names, polygons in districts:
        points = samples(polygons)
        # Most of its ground, not one point: Putrajaya is a hole in the middle of Sepang
        held = [next((state for state, outline in outlines if outline.holds(*point)), None) for point in points]
        state = max(set(held), key=held.count)
        if not state and overlaps(points[0] * 2, AREAS['MY-12']['box']) and not PHILIPPINES & set(names) and not any(c.holds(*points[0]) for _, c in countries):
            state = 'Sabah'     # its own outline is cut off in the extract
        if state:
            where.append((names[0] if names[0] == state else f'{names[0]}, {state}', Outline(polygons)))
            regions.append((names[0], 'district', *points[0]))
            if state == area['state']:
                own_districts.append((relation, names, polygons))
    regions += [(state, 'state', *samples(polygons)[0]) for state, _, _, polygons in states]
    if not any(state == 'Sabah' for state, _ in outlines):
        regions.append(('Sabah', 'state', 117.0, 5.4))      # its middle, as the extract has no outline to work it out from
    where += outlines + countries
    if 'outline' not in area:
        return None, where, regions
    level, name = area['outline']
    own = [(d[0], d[2]) for d in own_districts if name in d[1]] if level == '6' else [(d[1], d[3]) for d in states if d[0] == name]
    if len(own) != 1:
        raise SystemExit(f'expected one outline for {name}, found {len(own)}')
    return own[0], where, regions


# --------------------------------------------------------------------------------- sea ----

def join_coast(ways):
    """[(first node, last node, points)] to whole chains: [(closed, points)]. Land is on the left of every way."""
    starts = {}
    for i, way in enumerate(ways):
        starts.setdefault(way[0], []).append(i)
    ends = {way[1] for way in ways}
    used, out = set(), []
    # Chains with a loose start first, so none is entered halfway; what is left then is closed rings
    for i in sorted(range(len(ways)), key=lambda i: ways[i][0] in ends):
        if i in used:
            continue
        used.add(i)
        first, last, points = ways[i][0], ways[i][1], list(ways[i][2])
        while last != first:
            following = next((j for j in starts.get(last, ()) if j not in used), None)
            if following is None:
                break
            used.add(following)
            last = ways[following][1]
            points += ways[following][2][1:]
        out.append((last == first, points))
    return out


def clip_segment(a, b, box):
    """The part of a-b inside the box, or None (Liang-Barsky)."""
    t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if p == 0:
            if q < 0:
                return None
        elif p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    if t0 >= t1:
        return None
    return ((a[0] + t0 * dx, a[1] + t0 * dy) if t0 > 0 else a), ((a[0] + t1 * dx, a[1] + t1 * dy) if t1 < 1 else b)


def edge_place(point, box):
    """How far a point on the box's edge is along it, counter-clockwise from the south-west corner: 0 to 4."""
    x, y = (point[0] - box[0]) / (box[2] - box[0]), (point[1] - box[1]) / (box[3] - box[1])
    return min((abs(y), x), (abs(x - 1), 1 + y), (abs(y - 1), 3 - x), (abs(x), 4 - y))[1] % 4


def to_edge(point, box):
    """The nearest point on the box's edge: where a coast that stops inside the box, at the end of the extract, is let out."""
    x, y = point
    return min((x - box[0], (box[0], y)), (box[2] - x, (box[2], y)), (y - box[1], (x, box[1])), (box[3] - y, (x, box[3])))[1]


def land_rings(chains, box):
    """The land inside the box as closed rings, or None when no open coast crosses it (all land, or no way to tell).
    Each stretch of coast that leaves the box is joined, counter-clockwise along the edge, to the next that enters it."""
    pieces, islands = [], []
    for closed, points in chains:
        if closed:
            if overlaps(bounds(points), box):
                islands.append(points)
            continue
        piece = []
        for a, b in zip(points, points[1:]):
            part = clip_segment(a, b, box)
            if part is None or (piece and piece[-1] != part[0]):
                if piece:
                    pieces.append(piece)
                piece = []
            if part:
                piece = piece or [part[0]]
                piece.append(part[1])
        if piece:
            pieces.append(piece)
    # A stretch with both ends loose and near each other is an island the extract holds only part of: close it on
    # itself. Ends far apart are a mainland, such as the peninsula between its two borders with Thailand.
    on_edge = [math.dist(piece[0], piece[-1]) > 0.3 or any(math.dist(to_edge(piece[end], box), piece[end]) < 1e-9 for end in (0, -1)) for piece in pieces]
    if any(on_edge):
        islands += [piece + piece[:1] for piece, on in zip(pieces, on_edge) if not on and len(piece) > 2]
        pieces = [piece for piece, on in zip(pieces, on_edge) if on]
    if not pieces:
        return None
    for piece in pieces:
        for end, at in ((0, 0), (-1, len(piece))):
            edge = to_edge(piece[end], box)
            if edge != piece[end]:
                piece.insert(at if end == 0 else len(piece), edge)
    corners = [(1, (box[2], box[1])), (2, (box[2], box[3])), (3, (box[0], box[3])), (4, (box[0], box[1]))]
    entries = [edge_place(piece[0], box) for piece in pieces]
    left, rings = set(range(len(pieces))), []
    while left:
        first = at = min(left)
        ring = []
        while True:
            left.discard(at)
            ring += pieces[at]
            leave = edge_place(pieces[at][-1], box)
            following = min(range(len(pieces)), key=lambda i: (entries[i] - leave) % 4)
            gap = (entries[following] - leave) % 4
            ring += [corner for _, corner in sorted(((place - leave) % 4, corner) for place, corner in corners
                                                    if 0 < (place - leave) % 4 < gap)]
            if following == first or following not in left:
                break
            at = following
        rings.append(ring + [ring[0]])
    return rings + islands


def clip_half(ring, axis, limit, keep_below):
    """The parts of a closed ring on one side of a line across the given axis, each a ring of its own. Where the line
    cuts a bay in two there are two parts, with no strip between them along the line."""
    while any(p[axis] == limit for p in ring):
        limit += 1e-9       # a point on the line itself would be neither in nor out
    inside = [(p[axis] < limit) == keep_below for p in ring]
    if all(inside):
        return [ring]
    if not any(inside):
        return []
    start = next(i for i in range(len(ring) - 1) if not inside[i] and inside[i + 1])
    order = [(start + i) % (len(ring) - 1) for i in range(len(ring))]
    runs = []       # each stretch of the ring on the kept side, from the line back to the line
    for a, b in zip(order, order[1:]):
        if inside[a] != inside[b]:
            t = (limit - ring[a][axis]) / (ring[b][axis] - ring[a][axis])
            cross = [ring[a][0] + t * (ring[b][0] - ring[a][0]), ring[a][1] + t * (ring[b][1] - ring[a][1])]
            cross[axis] = limit
            if inside[b]:
                runs.append([tuple(cross), ring[b]])
            else:
                runs[-1].append(tuple(cross))
        elif inside[b]:
            runs[-1].append(ring[b])
    # Along the line the land lies between the 1st and 2nd crossing, the 3rd and 4th, and so on
    crossings = sorted((run[end][1 - axis], i, end) for i, run in enumerate(runs) for end in (0, -1))
    partner = {}
    for (_, i, a), (_, j, b) in zip(crossings[::2], crossings[1::2]):
        partner[i, a], partner[j, b] = (j, b), (i, a)
    if any(partner[i, -1][1] != 0 for i in range(len(runs))):
        return [[p for run in runs for p in run] + runs[0][:1]]     # a ring that crosses itself: keep it in one piece
    left, out = set(range(len(runs))), []
    while left:
        at, piece = min(left), []
        while at in left:
            left.discard(at)
            piece += runs[at]
            at = partner[at, -1][0]
        out.append(piece + piece[:1])
    return out


def split_land(ring, box):
    """The ring in pieces of at most SEA_CELL, each reaching a little past its square so no seam shows between them."""
    west, south, east, north = box
    if east - west <= SEA_CELL and north - south <= SEA_CELL:
        return [ring]
    axis = 0 if east - west >= north - south else 1
    cut, lap = (box[axis] + box[axis + 2]) / 2, 0.03     # more than a pixel at zoom 6, and it only ever covers land
    low, high = list(box), list(box)
    low[axis + 2] = high[axis] = cut
    return [piece for side, limit, below in ((low, cut + lap, True), (high, cut - lap, False))
            for half in clip_half(ring, axis, limit, below) for piece in split_land(half, side)]


def drop_sea_areas(cut, land):
    """Take out parks and military areas that are more than a fifth sea: drawn as solid ground, they
    hide the shore."""
    ground, dropped = Outline([[ring] for ring in land]), []
    with contextlib.closing(sqlite3.connect(cut)) as db:
        for table, which in (('gis_osm_protected_areas_a_free', ''), ('gis_osm_landuse_a_free', "WHERE fclass='military'")):
            for rowid, geom, name in db.execute(f'SELECT rowid,geom,name FROM {table} {which}').fetchall():
                rings = [list(zip(part[0::2], part[1::2])) for part in gpkg_parts(geom)]
                shape = Outline([rings])
                west, south, east, north = bounds([p for ring in rings for p in ring])
                grid = [(west + (east - west) * (i + .5) / 40, south + (north - south) * (j + .5) / 40) for i in range(40) for j in range(40)]
                held = [ground.holds(*point) for point in grid if shape.holds(*point)]
                if held and sum(held) < len(held) * 0.8:
                    db.execute(f'DELETE FROM {table} WHERE rowid=?', (rowid,))
                    dropped.append(name)
        db.commit()
    return dropped


def add_sea(national, rings, sheet_box):
    """The sea as one sheet under everything, and the land laid over it."""
    west, south, east, north = sheet_box
    db = sqlite3.connect(national)
    try:
        next_id = db.execute('SELECT coalesce(max(id),0) FROM feat').fetchone()[0]
        sheet = [(west, south), (east, south), (east, north), (west, north), (west, south)]
        rows = [('ocean', sheet)]
        for ring in rings:
            rows += [('island', piece) for piece in split_land(ring, bounds(ring))]
        for i, (layer, ring) in enumerate(rows, next_id + 1):
            flat = [v for p in ring for v in p]
            db.execute('INSERT INTO feat VALUES (?,?,?,?,?,?)', (i, layer, layer, None, 0, pack([flat])))
            db.execute('INSERT INTO feat_idx VALUES (?,?,?,?,?,?,?)', (i, *bbox([flat]), 0, 30))
        db.commit()
    finally:
        db.close()
    return len(rows) - 1


# ------------------------------------------------------------------------------ tables ----

def cut_map(osmium, pbf, cut, box):
    """Every drawn feature whose extent meets the box, into the Geofabrik table layout at cut. Also returns
    the coastline ways, whole, as (first node, last node, points)."""
    cut.parent.mkdir(parents=True, exist_ok=True)
    cut.unlink(missing_ok=True)
    db = sqlite3.connect(cut)
    kept, coast = dict.fromkeys(MAP_TABLES, 0), []
    try:
        for table, extra in MAP_TABLES.items():
            db.execute(f'CREATE TABLE {table} ({",".join(("geom", "fclass", "name") + extra)})')

        def add(table, blob, cls, tags):
            values = [blob, cls, latin_name(tags)]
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
                if tags.get('natural') == 'peak':       # for the place finder; the map does not draw it
                    add('gis_osm_natural_free', point_blob(lon, lat), 'peak', tags)
            elif obj.is_way():
                points = [(n.lon, n.lat) for n in obj.nodes if n.location.valid()]
                if len(points) > 1 and obj.tags.get('natural') == 'coastline':
                    coast.append((obj.nodes[0].ref, obj.nodes[-1].ref, points))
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
        # Biggest first: the map names places in this order, so Kuching is not crowded out by a neighbour
        db.executescript('''CREATE TABLE by_size AS SELECT * FROM gis_osm_places_free ORDER BY coalesce(population,0) DESC;
          DROP TABLE gis_osm_places_free; ALTER TABLE by_size RENAME TO gis_osm_places_free;''')
        # A town mapped as a point and again as an area is one town
        seen = {}
        for rowid, geom, cls, name in db.execute('SELECT rowid,geom,fclass,name FROM gis_osm_places_free ORDER BY rowid').fetchall():
            (at,), others = gpkg_parts(geom), seen.setdefault((cls, name), [])
            if name and any(math.dist(at, other) < 0.05 for other in others):
                db.execute('DELETE FROM gis_osm_places_free WHERE rowid=?', (rowid,))
            others.append(at)
        db.commit()
    finally:
        db.close()
    return kept, coast


def build_map(region, cut, geo, box, data_as_of, land, sheet_box):
    """The map through the existing tools/build_map.py, with meta set to what this build holds."""
    national = geo / 'national.sqlite'
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_map.py'), str(cut), str(national)],
                   check=True, stdout=subprocess.DEVNULL)
    land_pieces = add_sea(national, land, sheet_box) if land else 0     # no coast crosses the box: no sea to draw
    meta = {'source': 'OpenStreetMap contributors, via Geofabrik malaysia-singapore-brunei (ODbL 1.0), cut to the region box',
            'data_as_of': data_as_of, 'bounds': ','.join(f'{v:.6f}' for v in box), 'region': region,
            'help_points': 'all classes: OpenStreetMap (ODbL 1.0)'}
    db = sqlite3.connect(national)
    try:
        db.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)', meta.items())
        # A beach that reaches over the edge is pinned at its middle, which can be outside
        db.execute('DELETE FROM poi WHERE lon NOT BETWEEN ? AND ? OR lat NOT BETWEEN ? AND ?', (box[0], box[2], box[1], box[3]))
        db.commit()
        db.execute('VACUUM')
        roads, buildings = (db.execute('SELECT count(*) FROM feat WHERE layer=?', (layer,)).fetchone()[0] for layer in ('road', 'bldg'))
        pois = dict(db.execute('SELECT cls,count(*) FROM poi GROUP BY cls ORDER BY cls'))
    finally:
        db.close()
    # map.sqlite carries the tables and meta but no rows, as in a US state map
    empty = sqlite3.connect(geo / 'map.sqlite')
    try:
        empty.executescript(MAP_SCHEMA)
        empty.executemany('INSERT INTO meta VALUES (?,?)', meta.items())
        empty.commit()
    finally:
        empty.close()
    return {'roads': roads, 'buildings': buildings, 'land_pieces': land_pieces, 'pois': pois}


def build_places(cut, geo, box, outlines, regions, state):
    """The place finder: villages and other named places, named points, and roads by name and by number, each with the
    district it is in. There is no open house-number data here, so a road is one entry for each district it crosses, at
    a point on the road. Only names are indexed: a search for Kuching should not return all there is in Kuching."""
    def where(lon, lat):
        return next((label for label, outline in outlines if outline.holds(lon, lat)), 'outside Sarawak' if state == 'Sarawak' else f'in or near {state}')

    def middle(blob):
        part = max(gpkg_parts(blob), key=len)
        i = len(part) // 4 * 2
        return part[i], part[i + 1]
    db = sqlite3.connect(geo / 'places.sqlite')
    counts = {}
    try:
        db.executescript('''CREATE TABLE place(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, detail TEXT, lat REAL, lon REAL, rank INTEGER, source TEXT);
          CREATE VIRTUAL TABLE place_fts USING fts5(name, content='place', content_rowid='id', tokenize='unicode61');''')

        def add(group, rows):
            db.executemany('INSERT INTO place(name,kind,detail,lat,lon,rank,source) VALUES (?,?,?,?,?,?,?)',
                           [(name, kind, detail, lat, lon, rank, 'OpenStreetMap') for name, kind, detail, lon, lat, rank in rows])
            counts[group] = len(rows)
        with contextlib.closing(sqlite3.connect(f'file:{cut}?mode=ro', uri=True)) as source:
            rows = []
            for geom, cls, name in source.execute("SELECT geom,fclass,name FROM gis_osm_places_free WHERE name<>''"):
                lon, lat = middle(geom)
                rows.append((name, cls.replace('_', ' '), where(lon, lat), lon, lat, 1))
            add('places', rows)
            aliases = [(*alias, *row[2:]) for row in rows if row[1] in ('city', 'town') for alias in ALIASES.get(row[0], ())]
            # Tioman for Pulau Tioman, after any town of that name: rank 4 puts Sibu before the island Pulau Sibu
            aliases += [(row[0][6:], *row[1:5], 4) for row in rows if row[0].startswith('Pulau ') and row[1] in ('island', 'islet')]
            add('aliases', aliases)
            known = {row[0] for row in rows if row[1] in ('city', 'town')} | {alias[0] for alias in aliases if alias[5] == 1 and alias[1] != 'city'}
            add('regions', [(name, kind, where(lon, lat), lon, lat, 0 if kind == 'state' else 1) for name, kind, lon, lat in regions
                            if name not in known and overlaps((lon, lat) * 2, box)])
            rows = []
            for table in ('gis_osm_pois_free', 'gis_osm_pois_a_free', "gis_osm_natural_free WHERE fclass='peak' AND"):
                for geom, cls, name in source.execute(f"SELECT geom,fclass,name FROM {table} {'' if 'WHERE' in table else 'WHERE'} name<>''"):
                    lon, lat = middle(geom)
                    rows.append((name, cls.replace('_', ' '), where(lon, lat), lon, lat, 4))
            rows += [(row[0][7:], *row[1:]) for row in rows if row[1] == 'peak' and row[0].startswith('Gunung ')]     # Kinabalu
            add('points', rows)
            roads = {}
            for geom, name, ref in source.execute("SELECT geom,name,ref FROM gis_osm_roads_free WHERE name<>'' OR ref<>''"):
                point = middle(geom)
                if not overlaps(point * 2, box):
                    continue
                detail = where(*point)
                for label in {(name, 'road')} | {(number.strip(), 'road number') for number in (ref or '').split(';')}:
                    if label[0]:
                        roads.setdefault((*label, detail), []).append(point)
        for group, kind in (('roads', 'road'), ('road_numbers', 'road number')):
            add(group, [(*key, *sorted(points)[len(points) // 2], 3) for key, points in sorted(roads.items()) if key[1] == kind])
        db.execute("INSERT INTO place_fts(place_fts) VALUES ('rebuild')")
        db.commit()
        db.execute('VACUUM')
        counts['by_district'] = dict(db.execute('SELECT detail,count(*) FROM place GROUP BY detail ORDER BY detail'))
    finally:
        db.close()
    return counts


def build(region, pbf):
    try:
        import osmium
        import osmium.filter
    except ImportError:
        raise SystemExit('the build step needs pyosmium: pip install osmium')
    pbf = Path(pbf)
    if not pbf.is_file():
        raise SystemExit(f'no such file: {pbf}')
    started, area, base = time.time(), AREAS[region], REGIONS / region
    data, staging, previous = base / 'data', base / 'data.new', base / 'data.old'
    if previous.exists() and not data.exists():
        previous.rename(data)       # an earlier build stopped between the two renames at the end
    for leftover in (staging, previous):
        if leftover.exists():
            shutil.rmtree(leftover)
    geo = staging / 'derived' / 'geo'
    geo.mkdir(parents=True)
    with osmium.io.Reader(str(pbf)) as reader:
        data_as_of = reader.header().get('osmosis_replication_timestamp', '')
    log('outlines')
    own, outlines, regions = find_outlines(osmium, pbf, area)
    if own:
        relation, polygons = own
        extent = bounds([p for rings in polygons for p in rings[0]])
        extent_and_towns = bounds([extent[:2], extent[2:], *area['towns'].values()])
        box = tuple(edge + (MARGIN if i > 1 else -MARGIN) for i, edge in enumerate(extent_and_towns))
        outline = {'osm_relation': relation, 'km2': round(area_km2(polygons)), 'bbox': extent}
    else:
        box, outline = area['box'], None
    log(f'{region}: outline {outline}, box', [round(v, 4) for v in box])
    log('cutting the map')
    cut = base / 'work' / 'cut.gpkg'
    kept, coast = cut_map(osmium, pbf, cut, box)
    sheet_box = tuple(edge + (reach if i > 1 else -reach) for i, (edge, reach) in enumerate(zip(box, area['reach'])))
    land = land_rings(join_coast(coast), sheet_box)
    dropped = drop_sea_areas(cut, land) if land else []
    log('drawing tables (tools/build_map.py)')
    counts = {'cut': kept, 'sea_areas_left_out': dropped, **build_map(region, cut, geo, box, data_as_of, land, sheet_box)}
    log('place finder')
    counts['places'] = build_places(cut, geo, box, outlines, regions, area['state'])
    files = {f.relative_to(staging).as_posix(): f.stat().st_size for f in sorted(geo.glob('*.sqlite'))}
    (staging / 'map-set.json').write_text(json.dumps({'name': region, 'files': files, 'bytes': sum(files.values()),
                                                      'seconds': round(time.time() - started)}, indent=1), encoding='utf-8')
    outputs = {f.relative_to(staging).as_posix(): {'bytes': f.stat().st_size, 'sha256': digest(f)}
               for f in sorted(staging.rglob('*')) if f.is_file()}
    report = {'region': region, 'built': time.strftime('%Y-%m-%dT%H:%M:%S'), 'bbox': box,
              'outline': outline,
              'source': {'file': pbf.name, 'page': SOURCE_PAGE, 'data_as_of': data_as_of, 'bytes': pbf.stat().st_size,
                         'md5': digest(pbf, 'md5'), 'sha256': digest(pbf), 'licence': 'ODbL 1.0',
                         'attribution': '© OpenStreetMap contributors'},
              'counts': counts, 'outputs': outputs}
    (staging / 'build.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    log('built in', round(time.time() - started), 's;', json.dumps(counts, ensure_ascii=False))
    failures = check(region, staging)
    if failures:
        raise SystemExit(f'{len(failures)} check(s) failed: {data} is unchanged; the failed build is in {staging}')
    if data.exists():
        data.rename(previous)
    try:
        staging.rename(data)
    except OSError:
        if previous.exists():
            previous.rename(data)
        raise
    if previous.exists():
        shutil.rmtree(previous)
    shutil.rmtree(cut.parent)
    log('in place:', data)


# ----------------------------------------------------------------------------- check ----

def check(region, root=None):
    """The built data folder (staging or in place). Prints each result and returns the failed ones."""
    root, area = root or REGIONS / region / 'data', AREAS[region]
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
    expect(map_set['name'] == region, f'map-set.json name is {region}')
    for rel in map_set['files']:
        db = sqlite3.connect(f'file:{root / rel}?mode=ro', uri=True)
        expect(db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', f'{rel}: SQLite integrity')
        db.close()
    if report['outline']:
        km2 = report['outline']['km2']
        expect(area['km2'][0] <= km2 <= area['km2'][1], f'the outline is whole: {km2:,} km2')
    west, south, east, north = report['bbox']
    national = sqlite3.connect(f"file:{root / 'derived/geo/national.sqlite'}?mode=ro", uri=True)
    for layer, low in area['features'].items():
        n = national.execute('SELECT count(*) FROM feat WHERE layer=?', (layer,)).fetchone()[0]
        expect(n >= low, f'{layer} features: {n:,} (expected at least {low:,})')
    for cls, low in area['pois'].items():
        n = national.execute('SELECT count(*) FROM poi WHERE cls=?', (cls,)).fetchone()[0]
        expect(n >= low, f'help points {cls}: {n:,} (expected at least {low:,})')
    outside = national.execute('SELECT count(*) FROM poi WHERE lon NOT BETWEEN ? AND ? OR lat NOT BETWEEN ? AND ?',
                               (west, east, south, north)).fetchone()[0]
    expect(outside == 0, f'every help point is inside the box ({outside} outside)')
    national.close()
    places = sqlite3.connect(f"file:{root / 'derived/geo/places.sqlite'}?mode=ro", uri=True)
    for name in area['names']:
        n = places.execute('SELECT count(*) FROM place_fts f JOIN place p ON p.id=f.rowid WHERE place_fts MATCH ? AND p.name=?',
                           (f'"{name}"', name)).fetchone()[0]
        expect(n > 0, f'the place finder knows {name}')
    numbers = places.execute("SELECT count(*) FROM place WHERE kind='road number'").fetchone()[0]
    expect(numbers > 0, f'roads can be found by number: {numbers}')
    places.close()
    return failures


def demo(region):
    """A data folder for trying the map alone: the app also needs a library, so this adds an empty one."""
    folder = REGIONS / region / 'demo'
    (folder / 'library-data').mkdir(parents=True, exist_ok=True)
    (folder / 'library-data' / 'catalog.json').write_text('[]\n', encoding='utf-8')
    link = folder / 'derived'
    if not link.exists():
        try:
            link.symlink_to(Path('..') / 'data' / 'derived', target_is_directory=True)
        except OSError:       # Windows without symlink rights: a copy works the same
            shutil.copytree(REGIONS / region / 'data' / 'derived', link)
    print(f'python3 server.py --data {folder.relative_to(ROOT)} --no-index')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    steps = parser.add_subparsers(dest='step', required=True)
    for step in ('build', 'check', 'demo'):
        command = steps.add_parser(step)
        command.add_argument('region', choices=sorted(AREAS))
        if step == 'build':
            command.add_argument('pbf', help='the Geofabrik malaysia-singapore-brunei .osm.pbf')
    args = parser.parse_args()
    if args.step == 'build':
        build(args.region, args.pbf)
    elif args.step == 'demo':
        demo(args.region)
    elif check(args.region):
        raise SystemExit('some checks failed')
    else:
        print('all checks passed')


if __name__ == '__main__':
    main()
