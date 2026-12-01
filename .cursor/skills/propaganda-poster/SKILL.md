---
name: propaganda-poster
description: Make an EVE Online propaganda or recruitment poster with a chat-based AI image model (ChatGPT or any model that takes reference images) - pin down the joke and target, pick a famous poster format as the layout reference, gather in-game ship, structure and logo renders, write a one-change-per-turn prompt sequence, run a final redraw pass to remove AI artefacts, QA the text and colours, and hand off the post copy. Use when asked to "make a poster", a "propaganda poster", a "recruitment poster", an "AI poster" or a "poster for Reddit", or to turn a slogan or in-joke into a poster image. Not for meme videos (use meme-repurpose) or for written lore and stories (use minmatar-lore-writing).
---

# Propaganda Poster

Turn a one-line joke or message into a poster by borrowing a famous poster's layout, swapping in EVE assets, and changing one thing at a time. The workflow comes from Knathuul, a member of the alliance's media group, who shared it with the group in November 2026.

This repository is public and open source. Keep campaign targets, op dates, Discord channel names, pilots' names and enemy groups' names out of this skill and out of anything committed. Reference images, downloaded renders and finished posters stay in the scratchpad; never commit them.

## Ground rules

- **Be honest with the model.** Say what the poster is: fan-made community content for an EVE Online player alliance, made under CCP's [Content Creation Terms of Use](https://support.eveonline.com/hc/en-us/articles/8563917741084-EVE-Online-Content-Creation-Terms-of-Use), using in-game assets for an in-game propaganda poster. Never claim to work for CCP or any other company, and never invent a pretext to get past a refusal.
- **If the model won't reproduce a logo,** leave a plain shape where it goes and composite the real logo over the finished image in an image editor (GIMP, Photopea). Don't argue with the refusal.
- **References are for layout, not for copying.** Keep a real poster's composition, type style and visual grammar. Don't reproduce another real organisation's logos, phone numbers, web addresses or exact wording. Public-domain classics (the WWI "pointing finger" recruitment poster, WPA travel posters) are fine to parody closely.
- **No salt.** The adversary should enjoy our propaganda too. Mock the situation, not real people, and never a real person's identity, country or appearance.

## Tools

| Need | Where |
|---|---|
| Name to type ID | `POST https://esi.evetech.net/latest/universe/ids/` with a JSON list of names; read `inventory_types` (no login needed) |
| Ship or structure render | `https://images.evetech.net/types/<type_id>/render?size=1024` |
| Item icon | `https://images.evetech.net/types/<type_id>/icon?size=512` |
| Alliance or corporation logo | `https://images.evetech.net/alliances/<id>/logo?size=512`, `.../corporations/<id>/logo?size=512` |
| NPC or character portrait | `https://images.evetech.net/characters/<id>/portrait?size=1024`, or an in-game screenshot |
| Alliance logo (clean, transparent) | `frontend/app/public/images/fleet-logo.png` and `fleet-logo.svg` |
| Image model | Any chat model that takes image attachments and edits in place. ChatGPT is the worked example |
| Editor for logo and text fixes | GIMP or Photopea |

Common type IDs: Slasher 585, Rifter 587, Dramiel 17932, Astrahus 35832, Fortizar 35833, Keepstar 35834. Check others against `frontend/app/src/json/eve_sde/invTypes.json`. Renders exist for ships and structures, not for planets or suns.

## Workflow

### 1. Brief

Ask for, or work out, four things before generating anything:

1. **The message in one line.** If it doesn't fit in one line, it won't read on a poster.
2. **The target:** recruitment, a campaign objective, an enemy group, a lossmail, alliance pride.
3. **Where it goes:** Reddit (r/Eve), the alliance Discord, a YouTube thumbnail, a forum post.
4. **The aspect ratio:** 2:3 or 4:5 portrait for Reddit and Discord posters, 16:9 for a thumbnail, 1:1 for an avatar or a square feed. With a reference poster, keep its shape unless the venue needs another; reframing fights the layout you borrowed.

Write the brief back as five lines (message, target, venue, ratio, format) and get a yes before step 2.

### 2. Pick a reference format

Pick a famous, instantly readable format whose grammar carries the joke. [references/formats.md](references/formats.md) lists the formats that work, what each suits, and a starting prompt for each; open it at this step. Reference posters come out better than prompts from scratch, so ask the user for a reference image. If none is given, describe the format in words from the catalogue.

### 3. Gather assets

Resolve names to IDs, then download the renders and logos into a fresh scratchpad folder:

```bash
mkdir -p "$SCRATCH/poster/assets" && cd "$SCRATCH/poster/assets"
curl -s -X POST https://esi.evetech.net/latest/universe/ids/ -H 'Content-Type: application/json' -d '["Slasher"]'
curl -s -o slasher.jpg "https://images.evetech.net/types/585/render?size=1024"
```

Look at each image before handing it over. Renders put the ship on a red-pink nebula, and the camera angle differs by hull (a Slasher faces the camera; a Dramiel is seen from above). Tell the model to use only the ship's shape and markings, not the background, and say which way it should face. Pick the hull whose silhouette reads at thumbnail size.

### 4. Iterate one change per turn

Use the templates in [references/prompts.md](references/prompts.md); open it now. Attach the reference poster and every asset to the **first** message, with the base prompt. Then change one thing per turn, in this order:

1. **Text** first: headline, subline, footer. Text drifts the most, so fix it while the image is simple.
2. **Style**: palette, print texture, era.
3. **Details**: the ship's pose, the background, small props, the in-joke.

Write out every prompt in the sequence ready to paste, numbered, and say which attachments go with which turn. If a turn breaks something that was right, say "undo the last change" rather than describing the fix.

### 5. Recreate pass

When the design is right, ask the model to redraw the whole poster from scratch in the same design (the "recreate" prompt). Several rounds of edits leave seams, smeared edges, and mismatched textures where patches were stitched in. A clean redraw of a settled design comes out more coherent and looks less like AI. Compare the two versions and keep the better one; the redraw can drift on text, so re-check it.

### 6. QA before posting

- [ ] Every word spelled right, checked letter by letter: names, tickers and system names first. If one is wrong, use the fix-the-text prompt; if the model still garbles it, retype it in the editor.
- [ ] Logos are the right ones, not mirrored, not redrawn into something close.
- [ ] Minmatar colours: rust red, black and cream. Amarr gold only on the enemy side.
- [ ] Nothing left over from the reference: no other organisation's logo, phone number, URL or slogan, and no artist's signature or printer's line (vintage posters carry both in small print).
- [ ] At thumbnail size (about 300 px wide) the joke reads in two seconds.
- [ ] No salt: an enemy pilot would laugh and share it.
- [ ] Nothing that's still secret: no target system, op time or staging that the alliance hasn't made public. A campaign the website's campaign pages already name is public; anything else, ask the user.

### 7. Post copy

Hand off the slogan, the Reddit title and the post body to `writing-persuasion` (and `minmatar-lore-writing` for in-character text). A Reddit post links my.minmatar.org or discord.gg/minmatar. Don't post anything yourself; give the user the image path and the copy.

## Example

Brief: "Nanogang recruitment, WWII style, Reddit, 2:3." Format: WWII recruitment poster. Assets: a Slasher render and the alliance logo. Turn 1 attaches both with the base prompt (pilot in a flight suit pointing at the viewer, Slasher streaking behind). Turn 2 sets the headline "FLY FAST. HIT FIRST." Turn 3 asks for a screen-printed texture and faded cream paper. Turn 4 puts the fist logo on the pilot's shoulder patch. Turn 5 is the recreate pass. QA checks "Minmatar" and the URL letter by letter, and the logo is composited in Photopea because the model drew a different fist.
