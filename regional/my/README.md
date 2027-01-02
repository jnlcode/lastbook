# Malaysian guides: drafts

Four English guides for Malaysian households. They are drafts: nothing in this folder is packaged with the app or shown
in it.

| Guide | Covers |
| --- | --- |
| `topics/my-jungle.json` | Lost in the forest, direction, plants to avoid, snakebite, water, heat |
| `topics/my-dengue.json` | Fever care, warning signs, mosquitoes at home |
| `topics/my-haze.json` | Cleaner air indoors, masks, people at greater risk |
| `topics/my-flood.json` | Rising water, landslides, clean-up, leptospirosis |

`my-sources.json` lists the nineteen new sources they cite, with address, licence, checksum and what is still missing. It is
written as a library manifest. Every other citation is a page that a shipped guide already uses.

## Malaysian sources first

Malaysian sources come first in each list, and US ones follow.

**Five Ministry of Health files can go in a library, unchanged:** the dengue, haze, flood, leptospirosis and malaria ones.
The ministry's [Info Sihat FAQ](https://infosihat.moh.gov.my/faq.html), question 2, says media on that portal may be
republished without its approval if nothing is altered, and that it encourages this. Any change to content, design or
pictures needs its approval first. So use the whole file as downloaded, with its own notices: no cropping, no translated
version, no re-saving. The FAQ does not mention offline copies by name. The ministry was asked about that on 30 December
2026 and has not answered yet. The files are not in this repository, because of their size (35 MB).

The other Malaysian sources are "all rights reserved", so their files must not go in a library until the owner agrees in
writing. Until then the app hides those readings and shows the US ones. The warnings drawn from them stay, in our own
words, without a link.

Where the two differ:

- **Dengue.** The Ministry of Health adds difficulty breathing to the warning signs. Both lists are kept.
- **Leptospirosis.** The ministry's poster gives 5 to 14 days before symptoms. A 2026 Negeri Sembilan health department
  statement and the CDC give 2 to 30 days. The guide uses the longer range, so nobody is told too early that they are safe.
- **Haze.** The guide adds the Malaysian index bands. The ministry's English leaflet says N95 or P100; its older Malay
  version says a 3-ply mask. The guide follows N95.
- **Flood food safety.** Page 22 of the ministry's flip chart says to trust looking, smelling and tasting. The FDA sheet
  says appearance and smell cannot be relied on. That page is not cited. Ask the reviewer.

## Before these can be used

- **Ask the owners.** Ministry of Health (only its haze index web page is left), Department of Irrigation and Drainage
  Sarawak, Malaysia Biodiversity Centre and Think City. Think City encourages educational sharing with credit, but no
  file was obtained.
- **Save the web pages.** Nine pages were read online as text, not saved: six CDC, one US Forest Service, one Sarawak
  and one Malaysia Biodiversity Centre. Save each from a browser, then check every note and limit against it.
- **Two reviewers.** A Malaysian first aider or disaster worker for all four guides, and a botanist for the plant items.

## The 1943 plant manual: use the excerpt only

TM 10-420 has good drawings of plants to avoid, but other pages give unsafe advice. It says there is little reason to
fear snakes or poisonous plants, suggests watching what monkeys eat, and says rengas fruit can be eaten safely. Do not
add the whole manual to a library. `my-plants-to-avoid` is file pages 133 to 138 only.

The botanist should check that excerpt too. It calls the tree nettle's sting "normally not dangerous", and page 6 ends
with the first lines on Semecarpus, a rengas relative, without its warning.

## Left out on purpose

- **Edible wild plants.** None are named until a botanist has checked them.
- **Leeches and malaria treatment.** No source good enough to cite was found yet.
- **The ministry's 2017 snakebite guideline**, as a guide page.
  [This copy](https://www.lsms-my.com/static/Guideline_%20Management%20of%20Snakebite%20%282017%29.pdf) (113 pages) is a
  separate clinical reference: it is written for hospital staff, covers antivenom and has no first-aid chapter for the
  public. It is not on the Info Sihat portal, and its snake photos belong to named photographers, so the permission above
  does not cover it. The snakebite pages stay the IFRC's. The guideline agrees with them on keeping the limb still at
  heart level (file page 63). It also says tissue damage from cobra and pit viper bites generally rules out pressure
  bandages (file page 36).
- **Tropical seeds.** The shipped `grow` guide covers saving seed in general; nothing found yet covers local crops.

## Trying them out

1. Put the files in a library at the `path` given in `my-sources.json`, and fill in each missing `sha256`.
2. Copy `my-sources.json` to `library-data/manifests/` and run `python3 engine/library.py build`.
3. Copy `topics/*.json` to `content/topics/` and run `python3 tools/validate_topics.py --data /path/to/LastbookData`.

Without a library, `python3 -B regional/my/check.py` checks the structure and that each reused page is one a shipped
guide already cites. It does not check what a page says.

Expect some search tests to fail after step 3. The drafts answer some searches a shipped guide answers today: "haze" opens
the haze guide instead of the shelter one, and "lost in the woods" opens the jungle guide. Decide each one then, and
never let a draft push a general emergency guide out of first place.
