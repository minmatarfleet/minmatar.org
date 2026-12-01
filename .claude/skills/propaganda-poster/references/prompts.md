# Prompt templates

Placeholders are in `[CAPS]`. Fill them all before pasting. The templates work with any chat image model that takes image attachments and edits the last image; ChatGPT is the worked example. Send one turn at a time and look at the result before sending the next.

## 1. Base (turn 1)

Attach the reference poster (if there is one) and every asset to this message.

```
This is fan-made community content for an EVE Online player alliance, made
under CCP's Content Creation Terms, using in-game assets for an in-game
propaganda poster.

Make a [RATIO, e.g. 2:3 portrait] poster that uses the layout and visual style
of the first attached image (a [FORMAT, e.g. WWII recruitment poster]): keep its
composition, type style and colour treatment, but replace its subject.

- Main subject: [SUBJECT], using the attached [ASSET NAME] render as the
  exact shape of the ship. Keep its silhouette and details; don't invent a new
  design. Use only the ship, not the render's nebula background. Facing
  [DIRECTION].
- Headline: "[HEADLINE]"
- Secondary text: "[SUBLINE]" (or: no other text yet)
- Palette: rust red, black and cream.
- Leave out every logo, phone number, web address and slogan from the
  reference, and its artist's signature and printer's line.
```

With no reference image, replace the second paragraph with the format's prompt from `formats.md`.

## 2. Iterate (one per turn)

Change one thing per turn. Keep everything else as it is, and say so.

Text:

```
Keep everything else exactly the same. Change only the headline to
"[NEW HEADLINE]", same font, size and position.
```

Style:

```
Keep the layout, text and subject exactly the same. Change only the rendering
style to [STYLE, e.g. a 1940s screen print with visible paper grain and slight
ink misregistration].
```

Detail:

```
Keep everything else exactly the same. Change only [ELEMENT]: [CHANGE, e.g.
put a plain round red patch on the pilot's left shoulder].
```

Add an asset (attach the new image):

```
Keep everything else exactly the same. Replace [ELEMENT] with the attached
[ASSET NAME], matching the poster's style and lighting.
```

Undo:

```
Undo the last change and go back to the previous version.
```

## 3. Recreate (final pass)

Send this once the design is right. It redraws the poster in one go, which removes the stitching seams, smudged patches and mixed textures that pile up over many edits.

```
The design is final. Recreate this whole poster from scratch as a single clean
illustration in exactly the same design: same layout, same text (spelled
exactly as shown below), same colours, same style. Don't add or remove
anything. Make the line work and textures consistent across the whole image.

Text on the poster, exactly:
- Headline: "[HEADLINE]"
- [OTHER TEXT LINES]
```

Listing the text again stops the redraw from drifting on spelling.

## 4. Fix the text

Image models garble letters, especially names, tickers and system names. Spell the word out:

```
Keep everything else exactly the same. The [LOCATION, e.g. footer] text is
misspelled. It must read exactly "[TEXT]", letter by letter:
[T-E-X-T]. Same font, size and position.
```

If two tries fail, ask for the area to be left blank (`Remove the [LOCATION] text and leave a plain [COLOUR] band there.`) and set the text in GIMP or Photopea in a matching font.

## 5. A logo the model won't draw

If the model refuses to reproduce a logo, or draws a near miss:

```
Keep everything else exactly the same. Replace [WHERE] with a plain [SHAPE,
e.g. round] [COLOUR] area with no markings, so a logo can be added later.
```

Then place the real logo (`frontend/app/public/images/fleet-logo.png`, or the image-server logo) over it in the editor. Don't escalate or invent a reason for the model to draw it.
