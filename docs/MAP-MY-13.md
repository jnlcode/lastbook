# Sarawak (MY-13): an offline map

A map of the whole of Sarawak from OpenStreetMap, built from the Malaysia proposal in [REGIONS-MY.md](REGIONS-MY.md)
after a [trial in Sri Aman](MAP-MY-13-SRI-AMAN.md). It follows the file formats in [MAPS.md](MAPS.md) and is kept in
its own folder. It is a builder and a testable map set. It is not in the setup picker and nothing publishes it.

## Build it

Download Geofabrik's Malaysia, Singapore and Brunei extract (`.osm.pbf`, about 256 MB) from
<https://download.geofabrik.de/asia/malaysia-singapore-brunei.html>. Then, from the repository:

```sh
pip install osmium                                       # pyosmium, for the build step only
python3 tools/build_region_my.py build MY-13 path/to/malaysia-singapore-brunei-latest.osm.pbf
python3 tools/build_region_my.py check MY-13             # validates data/; exits non-zero on any failure
python3 tools/build_region_my.py demo MY-13              # adds an empty library for trying the map alone
python3 server.py --data derived/regions/MY-13/demo --no-index
```

The program never uses the network. Everything goes under `derived/regions/MY-13/`. A build is staged in `data.new/`
and replaces `data/` only when it passes `check`. `data/build.json` records the source file (size, MD5, SHA-256, data
date), the box, the counts and every output. A build took 3 to 10 minutes and under 1.2 GB of memory on a MacBook.

The source is OpenStreetMap, ODbL 1.0, "© OpenStreetMap contributors".

## The area

The box is Sarawak's outline in OpenStreetMap (relation 3879784, which takes in coastal waters) plus 0.05° on each
side: 109.4880, 0.8038, 115.7280, 5.1583 (west, south, east, north). It also holds all of Brunei, which lies between
the two parts of the outline, and thin strips of Sabah and Kalimantan.

## What the build holds

From data of 29 December 2026. The three map files come to about 93 MB. The counts are for the whole box, Brunei
included.

| What | Count in the box |
|---|---|
| Road segments | 189,676 |
| Buildings | 167,565 |
| Named places (towns, villages, neighbourhoods) | 3,218 |
| Hospitals and clinics | 50 and 263 |
| Pharmacies | 198 |
| Fire stations and police | 63 and 118 |
| Schools and community halls | 933 and 158 |
| Fuel stations | 260 |
| Drinking water points | 12 |

These are counts of mapped objects, unchecked on the ground. A place mapped both as a point and as a building counts
twice.

The sea comes from OpenStreetMap's coastline. The place finder takes village, road and building names and road
numbers, and says which district each is in.

## What the builder changes

- An unnamed shelter, or one marked as a bus stop or picnic roof, gets no pin. The data has 975 "shelters", 790 of
  them around Miri and nearly all unnamed. Only 5 are left.
- A place mapped as a hospital is sorted by its name. One named as a clinic, dentist, pharmacy or nursing home gets that
  pin instead. Wards, departments, offices, workshops and therapy or medicine centres get none. This goes by name alone.
  Three pins it removed from this map are several kilometres from the next hospital and worth a local check:
  Shou Kang Medicine Center, Sparkle Therapy Center and Medical Reception Station.
- A park or military area that is more than a fifth sea is left out, because the app draws it as solid ground. One is:
  Gunung Melintang, over the border in Kalimantan.

## What it lacks

- **House numbers.** There are too few in OpenStreetMap for an address search.
- **Longhouses, buildings and tracks in the interior.** The map shows only what volunteers have drawn. Bukit Mabong
  district has 8 names in the whole place finder, and Pakan has 1. An empty area is not proof that nobody lives there.
- **Relief, contours and flood areas.** No elevation or flood data is in this build.
- **Checked help points.** Nobody has confirmed the pins locally.
- **A true coast past the western tip.** The extract has no Indonesian coastline, so the app's rough world outline
  shows there and some of Kalimantan is drawn as sea.
- **Clear names around Kuching when zoomed out.** On the whole view "Kota Samarahan" runs across Kuching's pins, and
  "Kuching" sits just above them.
