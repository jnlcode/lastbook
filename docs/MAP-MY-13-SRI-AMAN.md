# Sri Aman, Sarawak (MY-13): a trial offline map

The first map built from the Malaysia proposal in [REGIONS-MY.md](REGIONS-MY.md): one district, to see what
OpenStreetMap alone gives in Sarawak before building the whole state. It follows the file formats in
[MAPS.md](MAPS.md) and is kept in its own folder. It is a builder and a testable map set. It is not in the setup
picker and nothing publishes it.

## Build it

Download Geofabrik's Malaysia, Singapore and Brunei extract (`.osm.pbf`, about 256 MB) from
<https://download.geofabrik.de/asia/malaysia-singapore-brunei.html>. Then, from the repository:

```sh
pip install osmium                                       # pyosmium, for the build step only
python3 tools/build_region_my_sri_aman.py build path/to/malaysia-singapore-brunei-latest.osm.pbf
python3 tools/build_region_my_sri_aman.py check          # validates data/; exits non-zero on any failure
python3 tools/build_region_my_sri_aman.py demo           # adds an empty library for trying the map alone
python3 server.py --data derived/regions/MY-13-SRI-AMAN/demo --no-index
```

The program never uses the network. Everything goes under `derived/regions/MY-13-SRI-AMAN/`. A build is staged in
`data.new/` and replaces `data/` only when it passes `check`. `data/build.json` records the source file (size, MD5,
SHA-256, data date), the box, the counts and every output. A build took about 3 minutes on a MacBook.

The source is OpenStreetMap, ODbL 1.0, "© OpenStreetMap contributors".

## The area

The box is the outline of Sri Aman district in OpenStreetMap (relation 15971402, 1,163 km²), widened to hold the towns
of Pantu and Lingga, plus 0.05° on each side: 111.0678, 0.8972, 111.7164, 1.5204 (west, south, east, north). Pantu
and Lingga became [districts of their own in December 2021](https://www.theborneopost.com/2021/12/14/pantu-now-full-district-gps-to-build-new-administrative-complex-says-abg-jo/).
The box does not cover all of either one.

## What the build holds

Built on 31 December 2026 from data of 29 December 2026. The three map files come to 4.4 MB.

| What | Count in the box |
|---|---|
| Road segments | 6,824 (418 road names, 99 road numbers) |
| Buildings | 13,834 |
| Named places (towns, villages, neighbourhoods) | 768 |
| Hospitals and clinics | 6 and 13 |
| Pharmacies | 10 |
| Fire stations and police | 3 and 11 |
| Schools and community halls | 66 and 6 |
| Fuel stations | 12 |

These are counts of mapped objects, unchecked on the ground. A place mapped both as a point and as a building counts
twice.

The place finder takes village, road and building names. "Sri Aman" opens on the town, which OpenStreetMap names
Simanggang. Roads are also found by number, such as `Q548`.

## What it lacks

- **House numbers.** OpenStreetMap has almost none here, so there is no address search.
- **Drinking water points.** None are mapped in the box.
- **Some villages, buildings and tracks.** The map shows only what volunteers have drawn. An empty area is not proof
  that nobody lives there.
- **Relief, contours and flood areas.** No elevation or flood data is in this build.
- **Checked help points.** Nobody has confirmed the pins locally. For example, a Kuching hospital's name is pinned as
  a clinic in Simanggang town.

## Seen in the app

- Simanggang's own label is missing at zoom 10.5 and 16, probably because pins and other labels take the space first.
- The map page still has a "US" button, asks for a "ZIP", lists US place names and credits US agencies. Longer
  distances are in miles. These come from the app, not from this map.
- The date under the heading was fixed text. It now shows the installed map's own data date.
