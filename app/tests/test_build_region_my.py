#!/usr/bin/env python3
"""Offline Malaysian map builder: python3 -B -m unittest app.tests.test_build_region_my.

The last class builds a small made-up district from OpenStreetMap XML; it needs pyosmium and is skipped without it."""
import contextlib
import importlib.util
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tools.build_region_my as builder
from tools.build_map import gpkg_parts


class TagTests(unittest.TestCase):
    def test_roads_rivers_and_tracks(self):
        for tags, rows in (
                ({'highway': 'trunk'}, [('gis_osm_roads_free', 'trunk')]),
                ({'highway': 'track', 'tracktype': 'grade3'}, [('gis_osm_roads_free', 'track_grade3')]),
                ({'highway': 'track', 'tracktype': 'odd'}, [('gis_osm_roads_free', 'track')]),
                ({'highway': 'proposed'}, []),
                ({'waterway': 'river'}, [('gis_osm_waterways_free', 'river')]),
                ({'waterway': 'dam'}, [])):
            with self.subTest(tags=tags):
                self.assertEqual(list(builder.line_rows(tags)), rows)

    def test_areas(self):
        for tags, rows in (
                ({'natural': 'water', 'water': 'river'}, [('gis_osm_water_a_free', 'river')]),
                ({'natural': 'wood'}, [('gis_osm_landuse_a_free', 'forest')]),
                ({'landuse': 'orchard', 'crop': 'oil_palm'}, [('gis_osm_landuse_a_free', 'orchard')]),
                ({'building': 'no'}, []),
                ({'building': 'yes', 'amenity': 'school'}, [('gis_osm_buildings_a_free', 'building')])):
            with self.subTest(tags=tags):
                self.assertEqual(list(builder.area_rows(tags)), rows)

    def test_every_help_point_class_is_one_the_map_keeps(self):
        from tools.build_map import LANDUSE_KEEP, POI_KEEP
        self.assertEqual(set(builder.POIS.values()) - POI_KEEP, set())
        self.assertEqual(builder.LANDUSE - set(LANDUSE_KEEP), set())
        self.assertEqual(builder.poi_class({'amenity': 'toilets'}), 'toilet')
        self.assertIsNone(builder.poi_class({'amenity': 'bench'}))

    def test_roofs_are_not_shelters_and_clinics_are_not_hospitals(self):
        self.assertIsNone(builder.poi_class({'amenity': 'shelter'}))
        self.assertIsNone(builder.poi_class({'amenity': 'shelter', 'name': 'Stop 4', 'shelter_type': 'public_transport'}))
        self.assertEqual(builder.poi_class({'amenity': 'shelter', 'name': 'Camp 5'}), 'shelter')
        self.assertEqual(builder.poi_class({'amenity': 'hospital', 'name': 'Klinik Kesihatan Contoh'}), 'clinic')
        self.assertEqual(builder.poi_class({'amenity': 'hospital', 'name': 'Hospital Contoh'}), 'hospital')
        self.assertEqual(builder.poi_class({'amenity': 'hospital'}), 'hospital')
        self.assertEqual(builder.poi_class({'amenity': 'hospital', 'name': 'Contoh Polyclinic'}), 'clinic')
        self.assertIsNone(builder.poi_class({'amenity': 'hospital', 'name': 'Pejabat Kesihatan Contoh'}))


class NameTests(unittest.TestCase):
    def test_a_hospital_pin_goes_by_its_name(self):
        for name, cls in (('Hospital Teluk Intan', 'hospital'), ('Prince Court Medical Centre', 'hospital'), ('Institut Jantung Negara', 'hospital'),
                          ('Blok A, Hospital Contoh', 'hospital'), ('KK Specialist Centre', 'hospital'), ('Kids Clinic', 'clinic'),
                          ('Klinik Kesihatan Contoh', 'clinic'), ('Infinite Dental Clinic', 'dentist'), ('V CARE PHARMACY', 'pharmacy'),
                          ('Ward 1 (Male Ward)', None), ('Jabatan Patologi', None), ('Radicare Workshop', None), ('Emergency & Trauma', None),
                          ('Kompleks MRI Jabatan Radiologi', None), ('CITY SPEC OPTICAL', None), ('Finance', None), ('iTCM Healthcare Centre', None),
                          ('Pusat Sains Neuro, Strok dan Rehabilitasi Contoh', 'hospital')):
            with self.subTest(name=name):
                self.assertEqual(builder.named_hospital(name), cls)

    def test_names_people_here_can_read(self):
        self.assertEqual(builder.latin_name({'name': 'ماچڠ / Machang'}), 'Machang')
        self.assertEqual(builder.latin_name({'name': 'ปาดังเบซาร์', 'name:en': 'Padang Besar'}), 'Padang Besar')
        self.assertEqual(builder.latin_name({'name': '茶室'}), '茶室')
        self.assertEqual(builder.latin_name({'name': 'Jalan A / Jalan B', 'name:en': 'A Road'}), 'Jalan A / Jalan B')
        self.assertIsNone(builder.latin_name({}))


class GeometryTests(unittest.TestCase):
    square = [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)],
              [(0.4, 0.4), (0.6, 0.4), (0.6, 0.6), (0.4, 0.6), (0.4, 0.4)]]

    def test_blobs_read_back_through_build_map(self):
        self.assertEqual(gpkg_parts(builder.point_blob(111.5, 1.25)), [[111.5, 1.25]])
        self.assertEqual(gpkg_parts(builder.line_blob([(1.0, 2.0), (3.0, 4.0)])), [[1.0, 2.0, 3.0, 4.0]])
        flat = [[v for p in ring for v in p] for ring in self.square]
        self.assertEqual(gpkg_parts(builder.area_blob([self.square])), flat)

    def test_inside_a_shape_with_a_hole(self):
        outline = builder.Outline([self.square])
        self.assertTrue(outline.holds(0.2, 0.2))
        self.assertFalse(outline.holds(0.5, 0.5))
        self.assertFalse(outline.holds(1.5, 0.5))
        self.assertAlmostEqual(builder.area_km2([self.square]), 0.96 * 111.195 ** 2, delta=10)


def area(ring):
    """Signed: positive when counter-clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2


class SeaTests(unittest.TestCase):
    box = (0, 0, 10, 10)

    def land(self, *chains):
        return builder.land_rings([(False, list(c)) for c in chains], self.box)

    def test_ways_join_in_any_order(self):
        ways = [(2, 3, [(2, 0), (3, 0)]), (3, 4, [(3, 0), (4, 0)]), (1, 2, [(1, 0), (2, 0)]),
                (8, 9, [(8, 8), (9, 9)]), (9, 8, [(9, 9), (7, 9), (8, 8)])]
        self.assertEqual(sorted(builder.join_coast(ways)), [
            (False, [(1, 0), (2, 0), (3, 0), (4, 0)]), (True, [(8, 8), (9, 9), (7, 9), (8, 8)])])

    def test_land_is_on_the_left_of_the_coast(self):
        south, = self.land([(12, 6), (-2, 6)])
        self.assertAlmostEqual(area(south), 60)
        north, = self.land([(-2, 6), (12, 6)])
        self.assertAlmostEqual(area(north), 40)

    def test_a_coast_that_stops_at_the_end_of_the_extract_is_let_out_at_the_nearest_edge(self):
        south, = self.land([(12, 6), (1, 6)])
        self.assertAlmostEqual(area(south), 60)

    def test_a_peninsula_cut_off_at_both_ends_keeps_the_land_behind_it(self):
        rings = self.land([(3, 8), (3, 2), (7, 2), (7, 8)], [(12, 0.5), (9, 0.5), (9, -1)])
        self.assertEqual([round(area(ring), 1) for ring in rings][0], 32)

    def test_an_island_the_extract_holds_part_of_is_closed_on_itself(self):
        rings = self.land([(12, 3), (-2, 3)], [(4, 6), (5, 6), (5, 7), (4, 7), (4, 6.2)])
        self.assertEqual([round(area(ring)) for ring in rings], [30, 1])

    def test_a_strait_leaves_two_lands_and_an_island_is_kept_whole(self):
        both = self.land([(12, 3), (-2, 3)], [(-2, 7), (12, 7)])
        self.assertEqual(sorted(round(area(ring)) for ring in both), [30, 30])
        island = [(4, 4), (5, 4), (5, 5), (4, 4)]
        rings = builder.land_rings([(False, [(12, 3), (-2, 3)]), (True, island)], self.box)
        self.assertIn(island, rings)

    def test_a_coast_that_leaves_and_returns(self):
        land = self.land([(12, 6), (5, 6), (5, 12)], [(2, 12), (2, 6), (-2, 6)])
        self.assertEqual([round(area(ring)) for ring in land], [60 + 12])

    def test_a_marine_park_is_left_out_and_a_land_park_kept(self):
        def park(x, y):
            return builder.area_blob([[[(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1), (x, y)]]])
        with tempfile.TemporaryDirectory() as tmp:
            cut = Path(tmp) / 'cut.gpkg'
            with contextlib.closing(sqlite3.connect(cut)) as db:
                for table in ('gis_osm_protected_areas_a_free', 'gis_osm_landuse_a_free'):
                    db.execute(f'CREATE TABLE {table}(geom, fclass, name)')
                db.executemany('INSERT INTO gis_osm_protected_areas_a_free VALUES (?,?,?)', [(park(2, 2), 'x', 'land'), (park(2, 8), 'x', 'sea')])
                db.executemany('INSERT INTO gis_osm_landuse_a_free VALUES (?,?,?)', [(park(4, 8), 'military', 'sea'), (park(4, 8), 'residential', 'kept')])
                db.commit()
            self.assertEqual(builder.drop_sea_areas(cut, self.land([(12, 6), (-2, 6)])), ['sea', 'sea'])
            with contextlib.closing(sqlite3.connect(cut)) as db:
                self.assertEqual(db.execute('SELECT name FROM gis_osm_protected_areas_a_free UNION SELECT name FROM gis_osm_landuse_a_free ORDER BY 1').fetchall(), [('kept',), ('land',)])

    def test_no_coast_draws_no_sea(self):
        self.assertIsNone(self.land([(20, 20), (30, 20)]))

    def test_a_cut_through_a_bay_leaves_no_strip_between_the_two_sides(self):
        bay = [(0, 0), (6, 0), (6, 4), (4, 4), (4, 1), (2, 1), (2, 4), (0, 4), (0, 0)]
        above = builder.clip_half(bay, 1, 2, False)
        self.assertEqual([round(area(ring), 6) for ring in above], [4, 4])
        below, = builder.clip_half(bay, 1, 2, True)
        self.assertAlmostEqual(area(below), 10)
        whole = builder.clip_half(bay, 1, 9, True)
        self.assertEqual((whole, builder.clip_half(bay, 1, 9, False)), ([bay], []))

    def test_split_land_covers_the_same_ground(self):
        ring = [(0, 0), (1, 0), (1, 1), (0.5, 0.2), (0, 1), (0, 0)]
        pieces = builder.split_land(ring, (0, 0, 1, 1))
        self.assertGreater(len(pieces), 8)
        for x, y in ((0.1, 0.1), (0.5, 0.1), (0.25, 0.25), (0.9, 0.8), (0.5, 0.5), (0.4, 0.9)):
            covered = any(builder.Outline([[piece]]).holds(x, y) for piece in pieces)
            self.assertEqual(covered, builder.Outline([[ring]]).holds(x, y), (x, y))


def osm_xml():
    """A 0.3 by 0.3 degree district with one road, river, building, clinic and village, and a far-off namesake road."""
    nodes, ways, relations = [], [], []

    def node(lon, lat, **tags):
        nodes.append((len(nodes) + 1, lon, lat, tags))
        return len(nodes)

    def way(points, **tags):
        refs = [node(*p) for p in points]
        if points[0] == points[-1]:
            refs[-1] = refs[0]
        ways.append((len(ways) + 1, refs, tags))
        return len(ways)

    def box(west, south, size):
        return [(west, south), (west + size, south), (west + size, south + size), (west, south + size), (west, south)]
    outline = way(box(111.3, 1.0, 0.3))
    relations.append((7, outline, {'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Sri Aman'}))
    relations.append((8, way(box(111.0, 0.8, 0.9)), {'type': 'boundary', 'boundary': 'administrative', 'admin_level': '5', 'name': 'Sri Aman'}))
    relations.append((9, way(box(111.0, 0.98, 1.0)), {'type': 'boundary', 'boundary': 'administrative', 'admin_level': '4', 'name': 'Sarawak'}))
    way([(111.35, 1.1), (111.5, 1.2), (111.9, 1.2)], highway='trunk', name='Jalan Contoh', ref='A1;AH150')
    way([(111.4, 1.0), (111.4, 1.4)], waterway='river', name='Batang Lupar')
    way([(113.0, 3.0), (113.1, 3.0)], highway='residential', name='Jalan Jauh')
    way(box(111.45, 1.15, 0.0002), building='yes', amenity='clinic', name='Klinik Contoh')
    node(111.46, 1.24, place='town', name='Simanggang', population='30000')
    node(111.62, 1.1, place='village', name='Kampung Tepi')
    node(111.4, 0.96, place='village', name='Kampung Seberang')
    relations.append((10, way(box(116.0, 5.8, 0.3)), {'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Contoh'}))
    relations.append((11, way(box(119.0, 5.0, 0.3)), {'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Sitangkai'}))
    node(116.1, 5.9, place='village', name='Kampung Utara')
    node(116.2, 5.95, natural='peak', name='Gunung Contoh')
    node(119.1, 5.1, place='village', name='Kampung Laut')
    node(114.0, 4.0, place='village', name='Kampung Jauh')

    def tag_xml(tags):
        return ''.join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
    out = ['<osm version="0.6" generator="test">']
    out += [f'<node id="{i}" version="1" lon="{x:.6f}" lat="{y:.6f}">{tag_xml(t)}</node>' for i, x, y, t in nodes]
    for i, refs, t in ways:
        members = ''.join(f'<nd ref="{r}"/>' for r in refs)
        out.append(f'<way id="{i}" version="1">{members}{tag_xml(t)}</way>')
    out += [f'<relation id="{i}" version="1"><member type="way" ref="{w}" role="outer"/>{tag_xml(t)}</relation>' for i, w, t in relations]
    return '\n'.join(out + ['</osm>'])


@unittest.skipUnless(importlib.util.find_spec('osmium'), 'pyosmium is not installed')
class BuildTests(unittest.TestCase):
    def test_a_small_district_builds_and_a_failed_check_keeps_the_last_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'MY-13-SRI-AMAN'
            source = Path(tmp) / 'small.osm'
            source.write_text(osm_xml(), encoding='utf-8')
            with mock.patch.multiple(builder, REGIONS=Path(tmp)), contextlib.redirect_stdout(io.StringIO()):
                with mock.patch.object(builder, 'check', return_value=[]):
                    builder.build('MY-13-SRI-AMAN', source)
                before = (base / 'data' / 'build.json').read_bytes()
                with self.assertRaises(SystemExit):      # the real floors refuse a map this empty
                    builder.build('MY-13-SRI-AMAN', source)
            self.assertEqual((base / 'data' / 'build.json').read_bytes(), before)
            report = json.loads(before)
            self.assertEqual(report['outline']['osm_relation'], 7)
            geo = base / 'data' / 'derived' / 'geo'
            with contextlib.closing(sqlite3.connect(geo / 'national.sqlite')) as db:
                self.assertEqual(db.execute("SELECT layer,cls,name FROM feat ORDER BY layer,name").fetchall(), [
                    ('bldg', 'building', None), ('place', 'village', 'Kampung Seberang'), ('place', 'village', 'Kampung Tepi'),
                    ('place', 'town', 'Simanggang'),
                    ('road', 'trunk', 'Jalan Contoh'), ('waterway', 'river', 'Batang Lupar')])
                self.assertEqual(db.execute('SELECT cls,name FROM poi').fetchall(), [('clinic', 'Klinik Contoh')])
            with contextlib.closing(sqlite3.connect(geo / 'places.sqlite')) as db:
                inside = 'Sri Aman, Sarawak'
                self.assertEqual(db.execute('SELECT name,kind,detail FROM place ORDER BY name').fetchall(), [
                    ('A1', 'road number', inside), ('AH150', 'road number', inside), ('Jalan Contoh', 'road', inside),
                    ('Kampung Seberang', 'village', 'outside Sarawak'), ('Kampung Tepi', 'village', 'Sarawak'),
                    ('Klinik Contoh', 'clinic', inside), ('Simanggang', 'town', inside), ('Sri Aman', 'district', inside)])
                found = "SELECT p.name FROM place_fts f JOIN place p ON p.id=f.rowid WHERE place_fts MATCH '\"sri\"* AND \"aman\"*'"
                self.assertEqual(db.execute(found).fetchall(), [('Sri Aman',)])     # a district's name finds the district, not all in it
                self.assertEqual(*[row[0] for row in db.execute(
                    "SELECT lat||','||lon FROM place WHERE name IN ('Sri Aman','Simanggang')")])

    def test_sabah_is_cut_by_its_box_and_knows_its_districts(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'small.osm'
            source.write_text(osm_xml(), encoding='utf-8')
            with mock.patch.multiple(builder, REGIONS=Path(tmp), check=lambda *a: []), contextlib.redirect_stdout(io.StringIO()):
                builder.build('MY-12', source)
            with contextlib.closing(sqlite3.connect(Path(tmp) / 'MY-12/data/derived/geo/places.sqlite')) as db:
                self.assertEqual(db.execute('SELECT name,detail FROM place ORDER BY name').fetchall(), [
                    ('Contoh', 'Contoh, Sabah'), ('Contoh', 'Contoh, Sabah'), ('Gunung Contoh', 'Contoh, Sabah'), ('Kampung Laut', 'in or near Sabah'), ('Kampung Utara', 'Contoh, Sabah'), ('Sabah', 'in or near Sabah')])


if __name__ == '__main__':
    unittest.main()
