# Sabah and Labuan (MY-12): an offline map

A map of Sabah and Labuan from OpenStreetMap, built the same way as [Sarawak](MAP-MY-13.md) from the Malaysia proposal in
[REGIONS-MY.md](REGIONS-MY.md). It is a builder and a testable map set, kept in its own folder. It is not in the setup
picker and nothing publishes it.

## Build it

[MAP-MY-13.md](MAP-MY-13.md) gives the download and the one package needed. Then:

```sh
python3 tools/build_region_my.py build MY-12 path/to/malaysia-singapore-brunei-latest.osm.pbf
python3 tools/build_region_my.py check MY-12
python3 tools/build_region_my.py demo MY-12
python3 server.py --data derived/regions/MY-12/demo --no-index
```

A build took about 3 minutes and 1 GB of memory on a MacBook. The source is OpenStreetMap, ODbL 1.0,
"© OpenStreetMap contributors".

## The area

The box is the one REGIONS-MY.md proposes for Sabah and Labuan: 114.97, 3.96, 119.42, 7.54 (west, south, east, north).
Sabah's own outline is cut off in the extract, so it is not used. The box also holds part of Brunei, Lawas and Limbang
in Sarawak, and thin strips of Kalimantan and the Philippines. Search results name the district. A place outside every
known district says "in or near Sabah": 107 did in the first build, among them villages in Indonesia and some Malaysian
islands just offshore.

## What the build holds

From data of 29 December 2026. The three map files come to about 76 MB. The counts are for the whole box.

| What | Count in the box |
|---|---|
| Road segments | 151,051 |
| Buildings | 98,378 |
| Named places (towns, villages, neighbourhoods) | 2,467 |
| Hospitals and clinics | 35 and 130 |
| Pharmacies | 67 |
| Fire stations and police | 36 and 70 |
| Schools and community halls | 579 and 79 |
| Fuel stations | 224 |
| Drinking water points | 10 |

These are counts of mapped objects, unchecked on the ground. Some places count twice: Hospital Semporna has two pins.

"Labuan" opens on the town, which OpenStreetMap names Bandar Victoria. Named mountains can be searched, with or
without "Gunung", but are not drawn.

## What the builder changes

Besides the shelter and hospital rules in [MAP-MY-13.md](MAP-MY-13.md):

- Two hospital pins are left out by name: "Infapro", a forest project, and "South Mangsee PHILIPPINES ISLAND".
- Parks and military areas that are more than a fifth sea are left out, 10 of them, because the app draws them as solid
  ground. The park around Pulau Gaya and Manukan is one. So is an extension of Gunung Mulu park at the map's edge, which
  is inland: the false sea past the border is the likely reason.

## What it lacks

- **House numbers, relief and flood areas**, as in Sarawak.
- **Checked help points.** Nobody has confirmed the pins locally.
- **A true coast outside Malaysia.** The extract has little Indonesian or Philippine coastline. Nunukan, Mapun and
  Balabac are drawn as sea, and the coast south of Tawau past the border is wrong.
- **Some town names when zoomed out.** Lahad Datu, Semporna, Ranau and Beaufort are not named on the whole view.
  "Kudat" sits across the bay from its town there.
