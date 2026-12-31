# Peninsular Malaysia (MY-PENINSULA, MY-01 to MY-11): offline maps

Maps of Peninsular Malaysia from OpenStreetMap, as one map of the whole peninsula or one for each state, built the same
way as [Sarawak](MAP-MY-13.md) from the Malaysia proposal in [REGIONS-MY.md](REGIONS-MY.md). It is a builder and a
testable map set, kept in its own folder. It is not in the setup picker and nothing publishes it.

## Build it

[MAP-MY-13.md](MAP-MY-13.md) gives the download and the one package needed. Then, for the whole peninsula:

```sh
python3 tools/build_region_my.py build MY-PENINSULA path/to/malaysia-singapore-brunei-latest.osm.pbf
python3 tools/build_region_my.py check MY-PENINSULA
python3 tools/build_region_my.py demo MY-PENINSULA
python3 server.py --data derived/regions/MY-PENINSULA/demo --no-index
```

For one state, use its id from the table below instead. The whole peninsula took 11 to 17 minutes and about 0.8 GB of
memory on a MacBook, and a state 3 to 9 minutes. The source is OpenStreetMap, ODbL 1.0, "© OpenStreetMap contributors".

## The areas

Each state's box is the one REGIONS-MY.md proposes. The whole peninsula is one box around them: 99.49, 1.11, 104.71,
6.88 (west, south, east, north). It also holds Singapore and strips of Thailand and Indonesia. Boxes are rectangles, so
a state's map also shows parts of its neighbours. Sizes are for the three map files together.

| Id | Map | Size |
|---|---|---|
| `MY-PENINSULA` | The whole peninsula | 632 MB |
| `MY-01` | Johor | 161 MB |
| `MY-02` | Kedah | 87 MB |
| `MY-03` | Kelantan | 37 MB |
| `MY-04` | Melaka | 25 MB |
| `MY-05` | Negeri Sembilan | 174 MB |
| `MY-06` | Pahang | 305 MB |
| `MY-07` | Pulau Pinang | 50 MB |
| `MY-08` | Perak | 124 MB |
| `MY-09` | Perlis | 16 MB |
| `MY-10` | Selangor, Kuala Lumpur and Putrajaya | 251 MB |
| `MY-11` | Terengganu | 42 MB |

## What the build holds

From data of 29 December 2026. The counts are for the whole peninsula's box, Singapore included.

| What | Count in the box |
|---|---|
| Road segments | 1,644,038 |
| Buildings | 1,503,319 |
| Named places (towns, villages, neighbourhoods) | 14,892 |
| Hospitals and clinics | 335 and 3,358 |
| Pharmacies | 1,334 |
| Fire stations and police | 326 and 1,008 |
| Schools and community halls | 7,759 and 1,663 |
| Fuel stations | 3,711 |
| Drinking water points | 620 |

These are counts of mapped objects, unchecked on the ground. A place mapped both as a point and as a building counts
twice.

The place finder also takes the names people use: "Penang" or "George Town", "Melaka" or "Malacca", "Langkawi" without
"Pulau". States and districts can be searched too.

## What the builder changes

The rules in [MAP-MY-13.md](MAP-MY-13.md) apply. The hospital rule matters most here: the first build had 420 hospital
pins, among them wards, a workshop, an optician and pharmacies.

17 parks and military areas that are more than a fifth sea are left out, because the app draws them as solid ground.
Among them are the marine parks at Tioman and Tanjung Piai.

## What it lacks

- **House numbers, relief and flood areas**, as in Sarawak.
- **Checked help points.** Nobody has confirmed the pins locally. Some hospital pins are still doubtful: a few eye and
  kidney centres, four parts of Hospital Tanah Merah, and 17 with no name.
- **A true coast outside Malaysia and Singapore.** The extract stops near the border. Satun in Thailand, Sumatra, Batam
  and Bintan are drawn as sea, and a block of sea off Pattani and Narathiwat is drawn as land. Do not use this map there.
- **Some city names when zoomed out.** On the whole view, Klang, Shah Alam, Petaling Jaya, Kajang, Muar, Butterworth and
  others have no name. Zooming in shows them, and all can be searched.
