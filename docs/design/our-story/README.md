# Our story: what changed, and how it is built up

Status: built ([#4024](https://github.com/minmatarfleet/minmatar.org/issues/4024)). The screens are the images in this
folder. The text, pilots and posters are the site's own. Sizes are measured on the boards at 1440 and 390, in pixels: use the
nearest token, not the number.

## What production has today

- `/alliance/story/` opens chapter 1. The first sentence of the story is 2,949 down on desktop and 2,558 on a phone.
- Over 60 days about 32 people opened chapter 1, and about 4 opened chapter 2.
- The posters and comics the chapters mention are text links. One picture is on the page, in chapter 1.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Style and layout | Hero, a band for each era, covers | The same | Liked at once |
| Covers | Mostly posters the chapters already linked | The best fit out of all 241 pictures on the site's posts | "The best possible cover images" |
| Rat Genesis | The skull poster | The chapter's own chronicle picture, cropped to the banner | It is the founding, drawn for that chapter |
| Amarr Collapses | The Curse of Turnur | The skull poster | It shows the Amarr march |
| Chapter 1's page | Its cover beside the text | No cover there | The whole picture is already in the text |
| The lightsaber poster | Chapter 7's cover | Among the pictures inside the chapter | The episode 7 cover is the only full cover in the series |

## Structure

**Front page.** The hero, then a band for each era over that system's sky. The era's name, years and one line sit in the left
column, and its covers in the other three. Amamake's empty space holds "Be in the next chapter", for signed-out visitors only.

**Chapter.** Back link, title, dates, verse, text. The first picture comes after the first paragraph, so the page opens on words.
The right column has the cover and the part titles, and follows the reader. Then pictures, people, and the next chapter.

**Phone.** Another structure, not the desktop stacked:

| Desktop | Phone |
| --- | --- |
| Covers in three columns | One row for each era that slides sideways |
| Start reading in the hero | The bottom bar |
| An era's line under its name | None |
| The whole chapter | One part at a time, with Next part in the bar |
| Part titles in the right column | Part 1 of 5, which opens a drawer |
| People with a description | Name and one line |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Column | 1152, from the page layouts (#4006) | 16 from the edge |
| Front page grid | 4 columns of 264, 32 apart | Covers 148 by 207, 12 apart |
| Cover | 264 by 370, square corners, no border | 148 by 207 |
| Cover beside a chapter | 320 by 448 | 80 by 112, beside the title on part 1 |
| Chapter title | 48 on 56 | 34 on 38 |
| Story text | 720 wide | Full width |
| Names in the text | White and bold, was red | The same |
| Verse and quotes | Lora italic in gold, with a 96 portrait beside a quote | The same, smaller portrait |

## As built, where it differs from the boards

- The site's breadcrumbs lead back to Our story, so there is no second "Our story" link above a chapter's title.
- Buttons, the share icon and type sizes are the site's own.
- Videos show their still beside the posters, and the two posts without a picture stay links under them.
- In the content viewer a chapter is whole on phones too: the bottom bar is the page's.

## Adding a chapter

Write it in `frontend/app/src/data/rat-chronicle/` and add it to `index.ts`. It needs a cover at
`frontend/app/public/images/rat-chronicle/covers/<id>.webp`, 640 by 896, cropped by hand from a poster of the time; give each
post in its `pieces` a `picture` in `frontend/app/public/images/rat-chronicle/pieces/`, 360 wide. A new era needs its line and its sky in `eras.ts`.

## What the site had to build on, and what it lacked

- **The writing:** `src/data/rat-chronicle/` has everything but a cover for each chapter, and one line and a sky for each era.
- **Cover shape:** posters range from 0.61 to 0.80 wide for their height, and the covers are 0.71. Set a crop for each. Where a crop
  cuts a word, add to the poster's own border instead (chapters 4, 5 and 9). `object-fit` alone cuts the lettering.
- **Files:** post pictures are on Reddit's servers, and some are only 636 wide. Save our own copies from the originals.
- **Skies:** `home-auga`, `home-vard` and `home-amamake` exist. There is none for Sosala, so `home-amarr` stands in.
- **Progress:** the reading progress the page keeps today is enough for Continue chapter 4.
- **The front page's address:** `sitemap_xml.ts` leaves `/alliance/story/` out because it redirects, and
  `content_viewer_sources.ts` opens chapter 1 for it. Both change. Chapter addresses, old ones included, stay.
