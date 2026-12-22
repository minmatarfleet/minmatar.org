# Learning Center: what changed, and what it builds on

Status: approved design, not built yet ([#3804](https://github.com/minmatarfleet/minmatar.org/issues/3804)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

## What changes from the live page

| Part | Today | Approved | Why |
| --- | --- | --- | --- |
| "Who are you flying as?" and "Change experience" | Before anything else | Gone | An old concept we didn't end up using |
| First tab | Fleet roles | Guides | Guides are what pilots come to read |
| Line under the title | "Fleet roles, mentors, guides and skill plans…" | Gone | The tabs say it |
| Fleet roles | A heading and a line under the tab, then the cards | The cards | The tab already says it |
| Finding a guide | Category chips over one long list | Search, six most read, then a tile for each category | Fewer things to look through |
| Coming back | Nothing | On trial: "Keep reading" and the eight Start here guides, with how far each is read | The front page doesn't say where they stopped |
| The end of a guide | The text stops | The next guide, then the fleet schedule | Reading leads to flying |

Mentors and Skill plans keep their pages. They only lose the line under the title.

## Structure

- One column 1152 wide holds the title, tabs, search and tiles, so every edge lines up.
- Search is 64 high and full width. A result names the part of the guide first and the guide second, and opens at that part.
- Tiles are three across, 16 apart: 210 high for Most read, 140 for categories, 260 for Fleet roles. Start here is four across, 170 high.
- A tile is a picture with its name at the bottom left. Ships sit on the right over a dark left half, so the name stays readable.
- Reading progress is a 5 high `--fleet-yellow` line on the bottom edge of the tile. No percentage.

**Phone.** Most read and Fleet roles are one across (118 and 150 high). Categories and Start here are two across. The tabs
shorten to Guides, Roles, Mentors and Skills so all four fit without "More".

## What the site has to build on, and what it lacks

- **Tabs:** `LearningTabs` and `SectionTabs`. **Nothing found:** `EmptyState`. **Role tiles:** `RoleTile`.
- **Reading progress:** `backend/page_progress/` stores the sections a pilot has read, for one page per request. The front page
  needs several guides at once.
- **Links to a part of a guide:** ship guides already have an `id` on each ship.
- **Search:** there is no guide search yet.
- **Most read:** the site doesn't count reads. PostHog does.
