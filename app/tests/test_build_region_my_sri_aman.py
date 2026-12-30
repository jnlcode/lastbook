#!/usr/bin/env python3
"""Offline Sri Aman map builder: python3 -B -m unittest app.tests.test_build_region_my_sri_aman.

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

import tools.build_region_my_sri_aman as builder
from tools.build_map import gpkg_parts, pack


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


class GeometryTests(unittest.TestCase):
    square = [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)],
              [(0.4, 0.4), (0.6, 0.4), (0.6, 0.6), (0.4, 0.6), (0.4, 0.4)]]

    def test_blobs_read_back_through_build_map(self):
        self.assertEqual(gpkg_parts(builder.point_blob(111.5, 1.25)), [[111.5, 1.25]])
        self.assertEqual(gpkg_parts(builder.line_blob([(1.0, 2.0), (3.0, 4.0)])), [[1.0, 2.0, 3.0, 4.0]])
        flat = [[v for p in ring for v in p] for ring in self.square]
        self.assertEqual(gpkg_parts(builder.area_blob([self.square])), flat)

    def test_stored_lines_read_back(self):
        self.assertEqual(builder.road_points(pack([[111.5, 1.25, 111.6, 1.2], [1.0, 2.0]])), [(111.5, 1.25), (111.6, 1.2), (1.0, 2.0)])

    def test_inside_a_shape_with_a_hole(self):
        self.assertTrue(builder.in_area(0.2, 0.2, [self.square]))
        self.assertFalse(builder.in_area(0.5, 0.5, [self.square]))
        self.assertFalse(builder.in_area(1.5, 0.5, [self.square]))
        self.assertAlmostEqual(builder.area_km2([self.square]), 0.96 * 111.195 ** 2, delta=10)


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
            base = Path(tmp) / 'region'
            source = Path(tmp) / 'small.osm'
            source.write_text(osm_xml(), encoding='utf-8')
            with mock.patch.multiple(builder, BASE=base, DATA=base / 'data'), contextlib.redirect_stdout(io.StringIO()):
                with mock.patch.object(builder, 'check', return_value=[]):
                    builder.build(source)
                before = (base / 'data' / 'build.json').read_bytes()
                with self.assertRaises(SystemExit):      # the real floors refuse a map this empty
                    builder.build(source)
            self.assertEqual((base / 'data' / 'build.json').read_bytes(), before)
            report = json.loads(before)
            self.assertEqual(report['district']['osm_relation'], 7)
            geo = base / 'data' / 'derived' / 'geo'
            with contextlib.closing(sqlite3.connect(geo / 'national.sqlite')) as db:
                self.assertEqual(db.execute("SELECT layer,cls,name FROM feat ORDER BY layer,name").fetchall(), [
                    ('bldg', 'building', None), ('place', 'village', 'Kampung Seberang'), ('place', 'village', 'Kampung Tepi'),
                    ('place', 'town', 'Simanggang'),
                    ('road', 'trunk', 'Jalan Contoh'), ('waterway', 'river', 'Batang Lupar')])
                self.assertEqual(db.execute('SELECT cls,name FROM poi').fetchall(), [('clinic', 'Klinik Contoh')])
            with contextlib.closing(sqlite3.connect(geo / 'places.sqlite')) as db:
                self.assertEqual(db.execute('SELECT name,kind,detail FROM place ORDER BY name').fetchall(), [
                    ('A1', 'road number', 'Sarawak'),
                    ('AH150', 'road number', 'Sarawak'),
                    ('Jalan Contoh', 'road', 'Sarawak'),
                    ('Kampung Seberang', 'village', 'outside Sarawak'),
                    ('Kampung Tepi', 'village', 'Sarawak'),
                    ('Klinik Contoh', 'clinic', 'Sarawak'),
                    ('Simanggang', 'town', 'Sarawak'),
                    ('Sri Aman', 'district', 'Sarawak')])
                self.assertEqual(*[row[0] for row in db.execute(
                    "SELECT lat||','||lon FROM place WHERE name IN ('Sri Aman','Simanggang')")])


if __name__ == '__main__':
    unittest.main()
