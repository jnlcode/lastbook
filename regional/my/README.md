# Malaysian guides: drafts

Four English guides for Malaysian households. They are drafts: nothing in this folder is packaged with the app or shown
in it.

| Guide | Covers |
| --- | --- |
| `topics/my-jungle.json` | Lost in the forest, direction, plants to avoid, snakebite, water, heat |
| `topics/my-dengue.json` | Fever care, warning signs, mosquitoes at home |
| `topics/my-haze.json` | Cleaner air indoors, masks, people at greater risk |
| `topics/my-flood.json` | Rising water, landslides, clean-up, leptospirosis |

`my-sources.json` lists the eleven new sources they cite, with address, licence, checksum and what is still missing. It is
written as a library manifest. Every other citation is a page that a shipped guide already uses.

## Before these can be used

- **Save the web pages.** The seven web pages (six CDC, one US Forest Service) were read online as text, not saved. Save each from a browser, then check
  every note and limit against the saved copy.
- **Get the Think City toolkit.** No file was obtained, so its page numbers are the printed ones, given in the notes. Ask
  Think City for the file and whether it may be redistributed. It is the only source here limited to non-commercial use.
- **Two reviewers.** A Malaysian first aider or disaster worker for all four guides, and a botanist for the plant items.

## The 1943 plant manual: use the excerpt only

TM 10-420 has good drawings of plants to avoid, but other pages give unsafe advice. It says there is little reason to
fear snakes or poisonous plants, suggests watching what monkeys eat, and says rengas fruit can be eaten safely. Do not
add the whole manual to a library. `my-plants-to-avoid` is file pages 133 to 138 only.

The botanist should check that excerpt too. It calls the tree nettle's sting "normally not dangerous", and page 6 ends
with the first lines on Semecarpus, a rengas relative, without its warning.

## Left out on purpose

- **Edible wild plants.** None are named until a botanist has checked them.
- **Rengas, leeches and malaria.** No source good enough to cite was found yet.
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
