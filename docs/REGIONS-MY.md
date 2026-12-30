# Detailed maps for Malaysia: a proposal

This is a proposal for discussion, not a decision. It answers, for Malaysia, the questions [MAPS.md](MAPS.md) asks before
coverage can go beyond the United States: which open source replaces each federal list, under what licence, what a "state"
is there, and how addresses are written. It follows the shape of [REGIONS-TH.md](REGIONS-TH.md) and adds detail to the
short Malaysia entry in [REGIONS-GLOBAL-BASE.md](REGIONS-GLOBAL-BASE.md). The machine-readable version is
[regions-my-proposed.json](regions-my-proposed.json).

Nothing here changes the app, the engine or a build. No code reads the JSON, and nothing here ships.

**How things were checked.** Work was done on 30 December 2026. Each source carries one of these marks:

- **measured**: the file was downloaded and the figures here were computed from it;
- **read**: the page was read, in some cases from a stored copy, but its data file was not opened;
- **from REGIONS-TH.md**: a worldwide source described there. Its coverage of Malaysia was not checked;
- **not checked**: the row says what is missing.

## What a region is

Malaysia has 13 states and 3 federal territories, 16 units in all. The proposal is **13 maps**: one per state, with
the federal territories joined to the state around or beside them.

- **Selangor, Kuala Lumpur and Putrajaya** share one map. Selangor's box already contains both territories, so separate
  maps would repeat the same data and stop at a boundary people cross every day.
- **Sabah and Labuan** share one map. Labuan is about 91 km² and lies just off Sabah's west coast.

ISO 3166-2 codes (`MY-01` to `MY-16`) are proposed as ids. They cannot be confused with the bare US state codes in
`STATE_CODES` (`engine/address_search.py`). The codes were read from Wikipedia's copy and matched the `shapeISO` field of
geoBoundaries' state file; the ISO site was not checked.

### The 16 units

Boxes are west, south, east, north, from COD-AB (measured). Postcodes are distinct codes in the federal directory
(measured).

| Code | Name | Area, km² | Districts in COD-AB | Postcodes | Box |
|---|---|---|---|---|---|
| `MY-01` | Johor | 19,144 | 10 | 215 | 102.4783, 1.2644, 104.5513, 2.9347 |
| `MY-02` | Kedah | 9,503 | 12 | 159 | 99.6407, 5.0869, 101.1307, 6.5448 |
| `MY-03` | Kelantan | 15,119 | 10 | 138 | 101.3369, 4.5491, 102.6678, 6.2449 |
| `MY-04` | Melaka | 1,654 | 3 | 120 | 101.9714, 2.0470, 102.5910, 2.4938 |
| `MY-05` | Negeri Sembilan | 6,669 | 7 | 155 | 101.7113, 2.3764, 102.7005, 3.2784 |
| `MY-06` | Pahang | 35,856 | 11 | 211 | 101.3312, 2.4583, 103.6348, 4.7764 |
| `MY-07` | Pulau Pinang | 1,057 | 5 | 144 | 100.1754, 5.1298, 100.5504, 5.5858 |
| `MY-08` | Perak | 20,883 | 10 | 223 | 100.0953, 3.6654, 101.7521, 5.9329 |
| `MY-09` | Perlis | 816 | 1 | 79 | 100.1213, 6.2544, 100.3748, 6.7210 |
| `MY-10` | Selangor | 7,826 | 9 | 276 | 100.8091, 2.5937, 101.9699, 3.8657 |
| `MY-11` | Terengganu | 12,894 | 7 | 161 | 102.3838, 3.8904, 103.6909, 5.8443 |
| `MY-12` | Sabah | 73,988 | 25 | 434 | 115.3072, 4.1120, 119.2697, 7.3806 |
| `MY-13` | Sarawak | 123,812 | 31 | 244 | 109.5360, 0.8552, 115.6810, 5.0022 |
| `MY-14` | W.P. Kuala Lumpur | 272 | 1 | 273 | 101.6028, 3.0301, 101.7575, 3.2349 |
| `MY-15` | W.P. Labuan | 91 | 1 | 25 | 115.1210, 5.1861, 115.2748, 5.3919 |
| `MY-16` | W.P. Putrajaya | 62 | 1 | 73 | 101.6435, 2.8649, 101.7248, 2.9445 |

### The 13 maps

Each box is widened by 0.15° and rounded outward to 0.01°, the margin used for US states. 21 of the 78 pairs of
maps overlap, which is expected between neighbours.

| Map id | Covers | Box with margin |
|---|---|---|
| `MY-01` | Johor | 102.32, 1.11, 104.71, 3.09 |
| `MY-02` | Kedah | 99.49, 4.93, 101.29, 6.70 |
| `MY-03` | Kelantan | 101.18, 4.39, 102.82, 6.40 |
| `MY-04` | Melaka | 101.82, 1.89, 102.75, 2.65 |
| `MY-05` | Negeri Sembilan | 101.56, 2.22, 102.86, 3.43 |
| `MY-06` | Pahang | 101.18, 2.30, 103.79, 4.93 |
| `MY-07` | Pulau Pinang | 100.02, 4.97, 100.71, 5.74 |
| `MY-08` | Perak | 99.94, 3.51, 101.91, 6.09 |
| `MY-09` | Perlis | 99.97, 6.10, 100.53, 6.88 |
| `MY-10` | Selangor, Kuala Lumpur and Putrajaya | 100.65, 2.44, 102.12, 4.02 |
| `MY-11` | Terengganu | 102.23, 3.74, 103.85, 6.00 |
| `MY-12` | Sabah and Labuan | 114.97, 3.96, 119.42, 7.54 |
| `MY-13` | Sarawak | 109.38, 0.70, 115.84, 5.16 |

### Boundary points to settle

- **Boxes take in neighbours.** Rectangles around Sarawak and Sabah include land in Brunei and Indonesia, Johor's
  includes Singapore, and the northern states' include Thailand. Decide whether to clip or to keep the extra area.
- **An extra feature in COD-AB.** The state file has 17 features, not 16. The seventeenth is coded `XSI` and named
  "Spratly Islands". It is left out here. Whether any map should show it is a boundary policy question.
- **Perak.** The two boundary files differ by 0.265° on Perak's western edge, against 0.094° or less for every other
  unit. An offshore island present in only one file is a likely cause, but that was not confirmed.
- **Districts may be out of date.** COD-AB lists 144 districts for the 16 units and dates its boundaries from February
  2021. Compare them with the current official lists before using district names in search.

## Sources, layer by layer

| Layer | Proposed for Malaysia | Licence | Checked |
|---|---|---|---|
| Boundaries | [COD-AB Malaysia](https://data.humdata.org/dataset/cod-ab-mys), from UNHCR: states and districts | CC BY-IGO | measured |
| Boundaries, second source | geoBoundaries gbOpen, MYS, ADM1, from OpenStreetMap, 2017 | ODbL 1.0 | measured |
| Roads, water, named places, points of interest | [Geofabrik's Malaysia, Singapore and Brunei extract](https://download.geofabrik.de/asia/malaysia-singapore-brunei.html), 244 MB | ODbL 1.0 | page read; file not downloaded |
| Postcodes | [Federal postcode directory](https://data.gov.my/data-catalogue/poskod), data as of June 2026 | CC BY 4.0 | measured |
| Terrain | Copernicus DEM GLO-30 | Copernicus WorldDEM-30 | from REGIONS-TH.md |
| Land cover | ESA WorldCover 2021 | CC BY 4.0 | from REGIONS-TH.md |
| Buildings | Google Open Buildings v3; Microsoft Global ML Building Footprints | CC BY 4.0 or ODbL; CDLA Permissive 2.0 | from REGIONS-TH.md |
| Health facilities | [OpenStreetMap health facilities on HDX](https://data.humdata.org/dataset/hotosm_mys_health_facilities), updated 3 December 2026 | ODbL | record read; file not opened |
| Village clinics | [Klinik Desa list](https://archive.data.gov.my/data/en_US/dataset/klinik-desa/resource/60a50d22-0b5c-4f7f-aab4-1a8d96e5f5bf), with latitude and longitude columns, March 2021 | "Creative Commons Attribution", no version seen | record read; values not seen |
| Flood relief centres | no open file with coordinates found in a brief search | | not checked further |
| Address points | none found: [Overture's address theme](https://docs.overturemaps.org/guides/addresses/) covers 41 countries, including Singapore but not Malaysia or Brunei | | read |

Other federal datasets may carry the
[Government Open Data Terms of Use 1.0](https://www.dosm.gov.my/assets/img/article/Terms-of-Use-Government-Open-Data-1-Appendix-B.pdf),
which allow commercial and non-commercial reuse with credit to the source and a link to the terms (read).

### The postcode directory

The file has 2,932 rows and 2,930 distinct five-digit codes (measured).

- **No coordinates.** It gives state, city and code only, so it can support a text search but cannot place a point.
- **Leading zeros.** Perlis uses 01 and 02, and part of Kedah uses 05 to 09. Read the column as text.
- **Cleaning.** One row has spaces after "Negeri Sembilan" and duplicates code 71000. Code 40160 appears under both
  Shah Alam and Sungai Buloh, which may be correct.
- **The first two digits do not fix the state.** The prefix 34 appears in both Kedah and Perak.

## How addresses are written

From the [Universal Postal Union sheet for Malaysia](https://www.upu.int/UPU/media/upu/PostalEntitiesFiles/addressingUnit/mysEn.pdf),
dated February 2010 (read):

- **Order.** House or lot number and street, then the housing estate or village, then postcode and town, then state:
  "66 Jalan Kenari, Taman Kenari, 43000 KAJANG, SELANGOR".
- **The postcode comes before the town**, not after the state as in a US address.
- **Rural addresses may have no street**: "20, Kampung Masjid, 34500 Batu Kurau, PERAK".
- **Common words** include *jalan* (street), *taman* (garden, used in estate names), *kampung* (village) and *batu*
  (milestone).

With no address points, a first map should offer search by place, road, estate and village name, not by house number.

## Still undecided

1. **Thirteen maps or sixteen**, and whether the joined maps should keep the state's id.
2. **Clip or keep** the parts of each box that lie in another country.
3. **The `XSI` feature**: whether any map shows it.
4. **Trial area.** A rural district in Sabah or Sarawak is suggested, because thin data is most likely to show there.
   That expectation has not been measured.
5. **Flood relief centres and rural water points**: which agency could supply them, and under what terms.

## What was not checked

- Geofabrik's file could not be downloaded, so nothing here says how complete OpenStreetMap is in any state.
- No national terrain, water, land use or building dataset was looked for.
- Map labels in Malay, Chinese and Tamil were not sampled.
