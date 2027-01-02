# Design process learnings

These are lessons from reviews on the design canvas. Each one is a correction a reviewer made more than
once, or a habit that saved a round of comments. Add to this list after each design round, and never record who said
what.

Each entry says what we do and, in a line under it, why.

## Before you share a board

Run this list on every board, at desktop and 390px. Each line is something a reviewer had to ask for more than once,
or that cost a whole redraw. Reading down the list isn't enough: point at each thing you drew and say which line it
passes. A board that had "passed" still went back for lines 3, 4 and 5.

1. **Purpose:** can you say in one sentence what the pilot came to do, and did the person asking agree to it? Do you
   know what people already like about the live page and the last round of boards, and is it still there?
2. **Answer first:** does the page give the answer, or the material to work it out? Can the pilot see it before they
   save, plan or sign up for anything? Count the inputs, options and numbers, and remove each one they don't need to act.
3. **Half the words:** cut subtext, tags, badges, captions and headings that repeat the content. A page opened from a tab
   starts with its content: the tab is its heading. "Busy" means fewer elements, not smaller ones. Take away each thing
   you added to the live page, one at a time. If the pilot loses nothing, leave it out. Then look at what is left: bare
   rows need bigger pictures and full widths, not more words. In a form or a list of facts, a ship's picture is an icon of 48px at most.
   A list pilots browse to pick a ship keeps large pictures.
4. **One primary action,** and only tabs on the line of tabs. Admin and secondary actions are quiet links at the bottom that open a modal; a whole settings
   page is the gear at the end of the tabs. Caveats and "how we work this out" go in a modal too. No "Cancel" or "Not
   now" on a page the pilot can simply leave.
5. **Every number changes a decision.** Give it its context ("12 of 48 seats"), or remove it. If the live site already
   shows that number, yours must match it.
6. **Their words:** the live page's names and the pilots' names for things, not new ones. A tab gets the shortest that is clear
   ("Fittings", not "Fitting orders"), and says what the pilot does there ("Purchase", not "Market availability"). Does any button promise that someone else will do the work? Does a word already mean
   something else on the site, such as "main"? If you renamed anything the live page already names, put the old name back.
7. **Tables:** the row holds what decides, the breakdown holds the rest, and labels in a column share one width. A column
   counts the same thing in every row (a result column can differ by kind, see "Fleets and doctrines"), and doesn't repeat
   what a map or chart beside it already shows. For each
   amount in ISK, can you say who should see it?
8. **Real EVE art:** the right in-game icon for each ship class, role and item, and the structure's icon wherever a station is
   named. Logos instead of names, Minmatar Fleet first, and never full names mixed with tickers.
9. **Colours:** blue is friendly and red is hostile, never green for our side. No decorative bars or gradient headers.
10. **Extremes drawn:** nothing, the first day (real names, nothing else saved), a normal amount, a very large amount, and the limit reached. Also what we don't know (no
    ESI data for this pilot), a pilot with six characters, one item more than fills a row, and the doctrine with the most roles. For anything with a time,
    also what is happening right now, on the main board, and what reminds people as the time gets closer. For anything that fills the screen, the shortest window too: 1280 by
    700. The longest looks as calm as the shortest.
11. **What it replaces:** name the live pages, and where each of their actions, filters, columns and facts goes. Simpler means
    moved, not dropped. Its background, its largest picture and anything that moves count too: say what happens to each. For a form, list every question it asks today, text fields included, and tick each one off on the board.
12. **The page before and the next page:** draw how the pilot gets here. Open what the main button leads to, and draw it if it
    changes. It must not repeat what the pilot
    has just read. A list isn't finished until the thing it lists is drawn, along with how the pilot gets back to the list.
13. **The phone, drawn for itself:** its own layout with room between elements, not the desktop squeezed. The menu and
    top bar count as part of the screen. Anything shown on hover has another place here, and nothing asks for a link.
    Look at one full screen and count what repeats on every row: a label, a border, a second button. Draw it once or cut it.
14. **Pictures stay behind the words:** the site's own dark skies (`docs/design/guide-covers/README.md`), one brightness across a set and one head size across a row of people, with every
    name and arrow easy to see on top.
15. **Measured, not eyeballed:** every screen in the set uses one grid, so column edges, side-by-side panels and number
    sizes match. Two boxes side by side end level, buttons included. Icons, arrows and labels in a row share a centre line. Every card in a set has the same size, picture crop and
    number of lines. A line drawn around or above things starts and ends on their edges. Measure with a script, and again
    after moving or resizing anything. List every text style on the board with the same script (font, size, weight, color): one
    heading size, one reading size, one small size, and bold on a few things only. Measure the gaps too, on both sizes, before the first share: the page edge, tabs to
    content, between sections, inside cards. The site's defaults are too loose, so use the ones under "Style" in
    `docs/design/buyback-and-orders/README.md`.

## How we run a design round

- **Look for the page it belongs on before you draw a new one.** Name the live page whose job it feeds, and add a tab there. When a
  round adds a list, ask if the one before it is still needed, and take it out in the same round.
  *Why:* a sourcing tool was drawn as a page of its own, then as a third list beside the first. It ended as one tab on the page that
  already had the orders. Because it only added a tab, it was approved at once.
- **Agree the purpose before drawing.** Write one sentence, "a pilot comes here to…", from what the person has said
  or written about it (a post, a meeting, a ticket), and check it with them first.
  *Why:* the LP store was drawn around selling LP to us. Its purpose was helping pilots of any militia convert their
  own, so the whole flow was drawn again.
- **When a page is called ugly, find the job it doesn't do.** Ask, or look at what the person was trying to finish on it, and draw that
  first. The new look comes with it.
  *Why:* a fleet's Invites tab was "lacking some design quality". The next message said why it was open: there was no way to fill the ships
  the fleet needed. A tidier copy of the same tab would have missed it. Built around the job, it was approved in the first round.
- **Settle who gets a new feature first, and whether it replaces anything.** Ask both before drawing. Expect "a few people we add, and
  nothing is replaced", and use the site's one setting for that, not a list for each feature.
  *Why:* ordering fitted ships was drawn for every pilot. It was a new feature for a few people, and two designs on the same day
  needed the same limit.
- **"Add it to" means a new way in, not a new version.** When a tool that works is to be added to another page, write down what
  stays the same and draw only the way in, with the tool as it is. List anything else you would change as an idea, off the boards.
  *Why:* fitting orders were to be added to industry orders. The first round also changed freight, pay, contracts and the create form.
  All of it was taken out, and what was approved is one tab.
- **When a section becomes the main thing to read, give it a tab.** If a round makes one part of an Overview much bigger than its
  neighbours, draw it as a tab from the start, under the name the section has today.
  *Why:* agreements grew from one line to a table for each, and stayed on top of Overview, above contacts and stagings. They were also
  renamed "deals". The one layout comment asked for an agreements tab.
- **Write out the cases before the screens.** When a setting decides who does the work, list each value of it with who acts and what
  they start from, and give each case its own row on the canvas.
  *Why:* the boards were grouped by screen, and the two cases had to be spelled out in a comment: fittings on, the builder; fittings off,
  the order's owner.
- **Draw the one without it.** When a feature suits some doctrines, groups or pages, treat it as an add-on that is off. Draw one that
  doesn't have it, and check that it looks the same as today.
  *Why:* every doctrine was given a default to set, when most have only one set of ships. It came back after the approval: "this is like an
  add-on, not something for all of them".
- **"Very simple" is the spec.** Draw the smallest version first, on the person's own example.
  *Why:* a "very simple toggle" was drawn as a mark on every ship, and took two more rounds. It was approved once it showed
  the ships they had named, swapping.
- **When the site works something out, draw where a person changes it.** A rule gives the starting point. The people who run the thing
  decide, and that screen is part of the first round.
  *Why:* the ships of each variant were worked out from their hulls, with no way to choose them. "Some abilities to set up the ships"
  came after the approval.
- **When the number of users changes, check every part that needs a crowd.** Pooling, sharing, queues, voting and rankings only
  work with many people. Remove them for a small group, and draw what happens instead.
  *Why:* small ship orders shared a freight run. With a few people ordering, nobody would have joined it, so the page needed a
  smallest order.
- **Write out the categories in order, and check them.** When a page is sorted into areas, list every one in the order pilots
  think of them, small to large, including any that is empty today. Look for the ones between two opposites. Then check that the
  site has the data to sort by.
  *Why:* the order of the fittings tabs and a missing one (structures) took three comments, and the site turned out to
  have no tag for the most asked-for area. Other groups were sorted into allies, enemies and neutral, when most relations are
  somewhere in between.
- **Check for work already on the page.** Search the open issues, the approved designs in `docs/design/` and what merged this
  month before you draw it, and look for a list someone has just cleaned up that you can reuse. Look at what merged again before you
  write the issue, and name each part of the boards that is out of date.
  *Why:* four pages went on a canvas, and two were already shipped or approved elsewhere. A stock list was drawn from
  the old table when the page beside it had a newer, better one. A menu on another set of boards was
  removed from the live page an hour after they were shared.
- **When the ask covers "all" of something, draw one of each kind.** Count where it is used, find the shared part behind it, and
  draw the kinds that differ most (a yes or no, a form, a long form, a list, long text). List what the rule leaves alone.
  *Why:* a hundred files open a modal, and twelve screens were enough for approval in the first round.
- **A new frame draws attention to what is inside it.** When a design only changes the frame, look at each content in it on a phone,
  and name what needs a design of its own when you share it.
  *Why:* the only comment on the drawers was about the report inside one, which was cramped before and still was.
- **Keep the canvas to what needs a review.** Take off anything shipped, approved or unchanged, and production screens the
  person has already seen.
  *Why:* the screens waiting for an answer were hard to find among the rest.
- **Give ideas for later a canvas of their own.** When a style is turned down here but liked, move it to a second canvas and say so.
  The first one holds only what will be built.
  *Why:* four saved styles sat under the screens to build, and the canvas had to be split before it could be signed off.
- **Find out whether a screen is bad or only hard to find.** Compare how many people open it with how many need it, and look at the
  addresses people type and at what gets changed some other way, such as in the Django admin. Then draw the way in first.
  *Why:* the settings screens were called hidden and clunky. Most worked once they were open, so they were moved, not redrawn.
- **Agree which flows to draw.** When asked to find what needs work, show the ranked list with the evidence and ask
  which ones to draw. While you wait, finish the first one only, on desktop and phone. Don't draw the rest until the
  person has picked.
  *Why:* it has happened three times. One flow was cut before it got a comment. The next round posted the list, drew all five
  without waiting, and one with 24 boards was scrapped after two rounds of changes. In the third, three of five fully
  drawn flows were cut.
- **One canvas for each design that is signed off on its own.** Flows of one design share a canvas, one per row. Unrelated
  designs don't, even when they were asked for together.
  *Why:* two designs on one canvas had to be split into two before either could be reviewed to the end.
- **Draw the ask before the reward.** When a feature asks pilots for something and pays them for it, draw the asking and the doing
  first, without the pay. Rates, caps, balances and review queues come after someone has decided the reward is needed.
  *Why:* a full round went into SRP credit for sharing videos (rules, a balance, a review queue). The reward was then dropped,
  and a card on every fleet that simply asks was what got approved.
- **A hard requirement is still an ask.** Draw it first as a request on the page it belongs on, with the site's own "to fix" mark, and
  let everything else keep working. Locking pages or blocking a form is a choice for the person: offer it in words, and draw it only
  after a yes.
  *Why:* "a hard requirement on their account" was drawn as a website that locks until it is done. What was wanted was a box on the
  account page, and a whole row of boards was drawn again.
- **Don't reuse a word the site has given a meaning.** Look up what it does on the live page first. When the person uses it for something
  else, pick another name on the screens, and say what doesn't change.
  *Why:* the character a pilot flies in another group was called their "dual citizen main". It read as if linking it would change their
  main here, and every screen had to be reworded.
- **Ask what to keep before you redraw.** Low numbers show that a page has a problem, not that people dislike it. Ask
  what the person is proud of, then add to that page before you think of replacing it.
  *Why:* a slideshow was replaced with a list because half its visitors went no further. The slides were the
  best-liked part of the site, and the whole row was drawn again.
- **When a new way in ships, take something off the page it starts from.** List what the page showed only because that way didn't exist
  yet, and draw the page without it in the same round.
  *Why:* a quiz that picks a corporation was added as one more button, and every logo stayed. The page was busy again within ten days.
- **Ask what is left over from an old idea.** Before you improve a step on the live page, find out whether anyone still wants
  it. Look for what its answer changes in the code: when it changes nothing, propose removing it.
  *Why:* the Learning Center asked "Who are you flying as?" before showing anything. The answer no longer changed the page,
  and the question came from a concept that was never used.
- **List every kind of the job before drawing.** Write down the variants the live tool and the game have, and what the
  person values most in the tool today, and give each one a place in the first round.
  *Why:* the build planner was first drawn for tech 1 ships. Invention, reactions, and choosing what to react with the
  margins in view (one of the best-liked parts of the live tool) each had to be asked for.
- **On the second comment about one element, try removing it.** Show the board without it before you restyle it again.
  *Why:* one line of facts was restyled four times (its type, its separators, its greyed-out parts, its numbers) and
  then removed. Checklist lines 3 and 5 would have caught it on the first board.
- **Apply a comment everywhere it is true.** A correction to one label, separator or size covers every place that has the
  same thing, on desktop and phone.
  *Why:* a dot was asked for between timezones on one line, and asked for again on the row below.
- **Give a control one look on every size and every window.** When a phone board turns words into an icon, draw it on desktop in the
  same round, and list each window that needs the same control, including any that lacks it today.
  *Why:* "Open full page" became an icon on phones only. The one comment was to make it the standard, and the fittings window turned out
  to have no such link at all.
- **When something has to move, move it as it is.** A comment about where a block sits isn't about how it looks. Keep its
  pictures and layout in the new place, and only change what no longer fits.
  *Why:* picture cards asked to move above the tabs came back as a banner with three buttons. The buttons were "ugly", and the
  cards were what had been liked.
- **Finished-looking boards first, build after sign-off.** Draw every state on the canvas as it would look in
  production, next to a screenshot of production today. Take comments, and start the code only once the boards are
  signed off.
  *Why:* fixing a board takes minutes. Rebuilding a partial, its endpoint and its tests after a review takes a day.
- **For a new look, show many styles of the same thing at once.** Study the posters, newsletters and pictures the community already
  makes, then draw the same few items in each style, side by side. Take the winners through one more round before you draw a page.
  *Why:* badges went through three looks, one at a time: too old, too grim, too colourful. Ten styles on one board found the
  right one in a single round.
- **Explain a term the way the site does.** A dotted underline with a tooltip on the word itself, not a `?` beside the title.
  *Why:* the `?` "looks out of place", and sat far from the column it explained.
- **Use the product's own parts.** Use the real fonts (Norwester headings, Montserrat body), the real tokens, real
  portraits and ship renders, and the components the site already has. Never use a generic design system.
  *Why:* reviewers judge what they see. Placeholder art and foreign styles start debates that don't apply to the
  real page.
- **Draw real alliances with their real logos.** Make up the pilots and the numbers, not the groups, and say so beside the
  screens.
  Check that each one is still with us. A picture or a name left in the code doesn't mean that they are.
  *Why:* made-up alliances with made-up logos were sent back. So was a corporation that had left, picked for its long name.
- **When the subject is sensitive, make a second set for GitHub.** Where we stand with a real group, or where it lives, stays on the
  private canvas. Swap every name, logo, system and pilot for an invented one with a script, then search the visible text, the
  search fields and the quotes for the old ones, and look at each sheet.
  Do this for anything only members can see, such as timers: change the times and the number of rows too.
  For agreements, invent the terms, the audience, the dates and the standings too. An invented name over the real terms still gives them away.
  For a fleet that hasn't flown yet, change the kinds of ship, how many, the day and the place. A new name alone still shows the plan.
  Which real servers gave us more access than needed is sensitive too: leave it out of the issue as well as the pictures.
  *Why:* the swapped screens still had a real group's name typed in a search box, and another's in the name of a structure. Later a real
  logo sat above an invented name, which a search for text can't find.
- **Find each control on the live site before you draw it.** Copy where it sits and how it behaves, not just its look: the
  arrow that opens a row is where that page's other tables have it (the right edge on the market pages), settings are the
  gear at the end of the tabs, and a status uses the lettering the fleet pages use.
  *Why:* one round had all three somewhere else, and each cost a comment. Swapping a disliked badge for plain text
  didn't help either: it was still "ugly" until it used the site's own status style. In another round, a highlight was drawn
  with a key above the list, when the site already had an outline with its label set into the border.
- **Check the boards against Rust before the first share, part by part.** For each part, name the component, and measure its size, colour,
  hover and gaps against two live pages that use it. Using the right component isn't enough: what it sits in can change it.
  *Why:* a caret was the shared icon, but gold and the wrong size, and "is this the same style as we normally do?" came back. The fix was
  still 2px too small, because the button around it shrinks icons, and a full check had to be asked for.
- **List the live card's icons, colors and small charts before you redraw it.** Keep each one by using its live component, or say that
  you dropped it and why. Too much on a page doesn't mean its parts were disliked.
  *Why:* the doctrine type icons were replaced with words without a mention, and had to be asked for. So were the colored
  segments that compare a pilot with others, and the site's timezone labels.
- **Being live doesn't make a badge right.** Don't copy one onto a new tab, and expect the live one to be questioned as well.
  Say in one sentence what it tells the pilot. If you have to read the code to answer, take it off before you share.
  *Why:* the one on the fleet page's Checklist tab was copied to a new tab. The live one was what had to go. Later the numbers on
  the buyback list were kept, and "what are they even for?" came back.
- **Start from the live form's questions.** Open the form's code and write out every question, in order, with its kind (one
  answer, several, text) and the fields that only appear after an answer. Draw them all, or say which one goes and why.
  *Why:* a redrawn application had only its buttons and lists. Both text boxes were gone without a word, and one question
  that takes a single answer said "pick at least one".
- **Show the whole page.** Capture and draw the full height, not the first screen. Put production today in one row of the canvas
  and the proposals in the row under it. When the feature is new and replaces nothing, leave that row out: don't show the nearest
  page instead.
  *Why:* a proposal cut off at the first screen hid that the comments on the live page applied to it too. The freight calculator
  sat on the jump planner's canvas as "today", and only raised the question of why it was there.
- **For a change across many pages, one row a page: today, then proposed.** Show both in the order a pilot meets them: on arrival,
  scrolled, at the bottom. Put the rules in a row of their own at the top.
  *Why:* boards sorted by state had to be sorted again by page before the change could be judged.
- **Talk a site-wide pattern through before drawing it.** Bring outside design guidance for and against, say what you would do, and
  let the person push back.
  *Why:* the bottom bar's job was settled in one conversation, and its first drawing only needed details changed.
- **Read every comment before you act on the first.** They come in bursts, and a later one often narrows or reverses an
  earlier one. Open each thread in full, because a second comment can sit under the first, and look once more before you answer.
  *Why:* a page was nearly thrown away over a comment that the next one, a minute later, took back. Another time a list was
  redrawn when the second comment in its thread asked for it to go.
- **Ask when a short message could mean add or remove.** "Also the X" follows on from the message before it, which may be a comment on the
  canvas. If both readings fit, ask in one line before you draw either.
  *Why:* "also the history tab" was read as bringing it back, then as taking it out. The second guess was drawn and shared, and was wrong.
- **A full line typed in a comment is the text.** Use it as written, and fix only punctuation. When a comment gives the meaning instead,
  offer one line and expect theirs back.
- **Read the comments again just before you share, ask for sign-off or write the issue.** New ones arrive while you draw. List every
  open thread on the canvas, not only the one you were told about. "Good after those changes" means all of them.
  *Why:* a page was sent for sign-off with four unread comments on it. One of them chose a different layout. Another time the issue
  was written with two comments still unanswered, and had to be changed.
- **Compare each change with the last version they liked.** Put the two side by side before you share it.
  *Why:* ship cards that had been praised came back "significantly worse" after three small fixes. Each fix was right alone.
- **"I liked the old one" means bring the old one back.** Find it in git, draw it as it was, and only then add what is new. Say
  what you changed on it.
  *Why:* the old SRP cards were praised for sorting ships by fleet role. They came back as small tiles in a new style, and
  the whole round was rejected.
- **New pictures for a set don't replace the ones already liked.** When asked for more that fit, keep each one nobody complained about
  and add to it.
  *Why:* the ask was for drawings that fit each value, and redrawing the one that already did was undone.
- **Give "a way to see all of it" a place in the view they like.** Try a "Show all" on the card before you draw a second view of
  the same things.
  *Why:* a switch to a list of all ships was drawn beside the role cards and cut in the next round.
- **Use the other design's part, not a copy.** When two designs in progress show the same thing, draw both from one source,
  and name the shared component in both issues.
  *Why:* a doctrine had its own window for a fit while a better one was being approved for the fittings page.
- **Say which part of the board you think a comment means.** A pin on a flat screenshot names the board, not the spot. Write
  your reading in the reply, and look at the live page's boards too, since a comment there is about the new design.
  *Why:* "cut this" and "that label" were guesses. One was only confirmed hours later, and the other never was.
- **Let people comment on a part, not only on the picture.** When a board is a screenshot, lay a labelled, see-through box over
  each part of it (tab, card, button, sentence), so a comment says what it is on.
  Cover every line, the small print too, or a "remove this" on the bare spot says nothing about what to remove.
  *Why:* three "cut this" comments on one flat picture had to be guessed, and the first guess took out the wrong text.
- **Render and measure each board before sharing it.** Size every board to its content. Check that nothing wraps,
  truncates or leaves an empty column. Measure tables at 1280 as well: columns that fit at 1440 can cut the names there.
  *Why:* empty space and clipped text cost a comment each and hide the real feedback.
- **Measure new wording before you share it.** Put it in the narrowest place it appears, with the longest number it can hold,
  and shorten it until it stays on one line. Do the same with wording from a comment, and say what you shortened. The
  narrowest place can be a desktop column, not the phone.
  *Why:* a one-line note fitted at 390px and wrapped at 1440, where the field is half a card wide.
- **Answer "how do we standardize this?" with one board: today's rows stacked, then the same rows redrawn.** Measure the part on every
  page that has it (height, width, side, icon) before choosing sizes, then prove the rules on the pages that differ most.
  *Why:* one misaligned menu turned out to be three search heights across the site. The rows side by side made the case, and
  the standard was approved in the first round.
- **Measure a shared part in every place that shows it.** Find each page that uses it, and any second page the site sends some
  screens to.
  *Why:* a fifth tab fitted on a fit's page and fell into "More" in the narrower viewer over the list. Very wide screens open a
  third page for the same fit, with no tabs at all.
- **Limit the space as well as the text.** When something runs into its neighbour, measure every item in the set in a short laptop
  window (1280 by 700), with the tabs and bars pinned over the page. Then set how tall each part may be, not only how long the words are.
  *Why:* the ask was to shorten a slide's description. All 13 slides ran under the row below them, even those with no description.
- **When a limit cuts what people wrote, say what goes.** Give the limit in sentences beside the characters, name the lines that are
  lost and whether they show anywhere else, and put the same limit in the form so the writer picks what stays.
  *Why:* "how many sentences is 160 characters?" was the only question before the yes.
- **Check the lines around your change, not only your change.** Look at the whole panel for text that wraps or doesn't line
  up, even when the live page already does it, and fix it on the board.
  *Why:* two savings lines beside a new note broke differently. The live page did it too, and it still cost a comment.
- **Show motion moving.** Record a loop or a hover as an animated picture and use it as the board, and say what is only drawn still.
  *Why:* a still can't show whether an ambient effect is calm or distracting.
- **Draw every tab and state as its own board.** Clicking through a tab works in play mode, but a reviewer
  scanning the canvas needs to see each one.
  *Why:* a tab nobody drew gets no review, and it is usually the one that was wrong.
- **Name the live pages a design replaces.** List what each one does today and where it goes in the new design, or say
  that the page stays as it is.
  Read them out of the code, not off a screenshot: menus, filters, bulk forms and hidden states too. Make the list before drawing,
  and put it in the README as "Where everything went".
  List every other page with the same list too, and say for each one: replaced, kept in the new look, or left alone. Draw the ones
  that change.
  *Why:* the character roles grid was drawn on the tab that holds ESI access, set main and remove, without any of
  them, and the reviewer had to ask what happened to those. A simpler members list later lost a filter, the kill split, standings and
  three actions, and "I don't want them to lose any actions" came back. A timers design went to sign-off with
  one page. The older one was to go and the campaign's own was to match, and both had to be said afterwards.
- **To retire a page, show a home for every tool on it, and what is lost.** Read each tool's code for what only it does, count who opens
  it, and ask for one yes to everything you would drop.
  *Why:* two of six tools were said to be covered elsewhere already. One of them was the only way to find moons nobody had scanned. With the
  losses and their use listed, the whole page was approved in two short replies.
- **Keep a page's name when you move it.** A different word in the request can be shorthand, so draw the live name and ask about the new one.
  *Why:* "contacts" stood in a list of cards, and Affiliations was redrawn under that name. The one comment was to change it back.
- **Update boards in place.** Never fork a v2.
  *Why:* comments are anchored to boards, and a second copy splits the discussion.
- **Draw where the flow really starts.** Look at how people reach it today, in Discord too, and at what our automatic replies
  tell them. Then draw that step on the same canvas, and plan how each place's link is told apart.
  *Why:* a quiz was drawn from the website's button. The reply people get in Discord, and links that show where someone came
  from, both came up after the first share. That reply was still giving old instructions. Later a whole new page was shared
  without the card or menu link that opens it, and "how would people get to this?" came straight back.
- **Follow a link until someone gets the credit.** When a design shares or invites, find the system that already counts it. Try one
  address of each kind of page to see what it records, and draw where the pilot sees the result, in the first round.
  *Why:* the first boards put the referral code in every link and stopped there. Battle reports, scans and fleets recorded
  nothing, and one fit counted as "all fits".
- **Check how the way in changes the page it sits on.** One more card, tab or menu link is a change to a live page. Draw that page
  at both sizes with the real words in it, and for the people who won't see the new one.
  *Why:* a sixth card on the Market page left one alone on a second row, and four in a row broke its text.
- **Search the boards for what a cut version left behind.** After a decision removes a part of the design, search every board
  for its words and numbers, on phones and behind dialogs too.
  *Why:* a reward's amount stayed on later boards after the reward was gone.
- **Answer each comment in its thread.** Leave the thread open when the answer contains a question, a judgment
  call or a warning. Resolve it only when the fix is exactly what was asked.

- **When a yes comes without answers, keep what was drawn and say so.** Name each unanswered question in the issue, with what the boards
  show, as the part that is easiest to change. Ask three at most, and never one that stops the build.
  *Why:* a redesign was signed off with one word after three questions. Without a note, whoever builds it would take all three as decided.
- **Put the screens in the issue.** Once a design is signed off, commit the screens to `docs/design/<name>/` and show
  them as images in the GitHub issue, with the decisions, the assumptions still to check, and what is out of scope.
  Use at most five images: one sheet of captioned screens per part of the flow, and one for phones. Every screen on the
  canvas is on a sheet. Give the files names of six letters at most when the folder's name is long.
  *Why:* whoever builds it may not be able to open the canvas. A sixth image, and two with long file names, have shown up
  as raw text, so look at the issue once it is open.
- **Give the shared parts one issue and the pages that use them another.** The second lists every page as a checklist, by layout.
  *Why:* a new standard was going into one issue. The parts can be built and checked long before the last page has moved.
- **Write who sees each thing before you draw a page about other people.** For every list, name who can open it, what the server leaves
  out for them, whether the pilot can opt out, and what a total gives away when only a few pilots are in it. Do the same for each
  Discord message, because it leaves the site. Put the answers on a board and in the issue as rules to build.
  *Why:* a message asking a pilot to move a capital named the system it was in. It was found in a security check after the boards were approved.
- **Write who fills each thing in, not only who sees it.** Name the people who find it out during play, and check that they can add it.
  *Why:* a page for what we know about other groups could be edited by commanders and diplomats, and not by the scouts.
- **When a design asks someone for access, list what we ask for beside what we use.** Take the first from the code that asks, the second
  from every call that needs it, and compare both with what is live. Then draw one choice for each thing it does, least first, with the
  other site's own name for it underneath.
  *Why:* the bot's links asked for everything at once, and the text beside one said it couldn't do something it had asked for. One list,
  used for every kind of server, was approved in the first round.
- **Draw how to take access away, not only how to give it.** Show the people who already gave too much how to reduce it, what stops
  working when they do, and the order that avoids it.
  *Why:* without Administrator a bot loses every private channel, so changing only the new links would have left the old ones as they were.
- **Look up who already holds a permission before you reuse it.** Its name says what it was for, not how many people have it now.
  *Why:* a page with sensitive data needs a list of people chosen for it.
- **Say how a new page is found, or that it isn't yet.** Ask whether it goes in a menu at launch. When it doesn't, write in the issue that
  it has no menu entry, tab, link or message, and who can still open it. An address nobody knows isn't protection.
  *Why:* the boards showed new tabs on live pages, and the wish was to keep them out of every menu for now.
- **Check each picture as someone outside the alliance before it goes on GitHub.** The repository is public. Replace pilot
  names, portraits, deployment stations and anything else the site only shows to members, and look at the signed-out board for the
  same things.
  *Why:* a fitting page showed the deployment station in every state, signed out too. It was found while exporting the
  screens, after the design was approved. Figures you worked out from the database for the boards, such as what a typical
  member does in a month, aren't public either: use made-up ones in the exported screens and say so. Sample data counts too,
  because it is often copied from production: compare it, and use round numbers. One set had made-up pilots beside the real
  stock levels and an order's real prices. Export from a copy of the boards' source with every place, count and
  portrait swapped, then search that copy for the real names. A made-up name still needs a made-up face: draw simple ones.
- **Write down the design's structure and style, not only the lessons.** Put a README beside the exported screens: what changed
  from the first boards and why, the grid and sizes, how the phone differs, the tokens, and which components it builds on and
  what they lack. `docs/design/fittings-page/README.md` and `docs/design/share-the-fight/README.md` are examples.
  *Why:* pictures don't say why a card has one button or which component already does the job. It was asked for after the
  retrospective had been written.
- **A number nobody has decided is a question.** A price, a fee or a deadline we made up for the boards goes under "To settle"
  in the issue, and the person is asked for it when the board is shared. Look in the database first, since it may already be
  a setting. If it is one, or should be, say in the issue where it is changed.
  *Why:* a price on a finished-looking board reads as a decision, and gets built. One we asked about was already in the
  site's settings.
- **Set each milestone from how often people do that thing.** Count how many pilots reach each step today, for each achievement on its
  own. The first step is within reach, and hardly anyone is at the last.
  *Why:* one set of milestones was drawn for every fleet role. Damage is flown ten times as often as capacitor warfare.

- **Say who sees it first.** When a new feature moves ISK or ships between pilots, or asks people to trust it, draw the setting
  that shows it only to pilots we add, and what everyone else sees. Use the shared "Who can see it" setting
  (`docs/design/ship-hauling/README.md`), not a new one.
  *Why:* two designs in one day were approved with the same request: add a setting so only the people we pick see it for now.

## Answers, not tools

- **Do the work for the pilot.** Ask only for what we can't know, then give one answer and the steps to act on it.
  The LP store asks for a militia and an amount of LP, then says what you make, what you need and three steps.
  *Why:* the version with an ISK field, a list of alternatives and a separate how-to page "made me think far too
  much".
- **Show the result before asking for a commitment.** The pilot sees the profit first. Making a plan is an optional next
  step.
  *Why:* the first planner boards only showed a profit once a plan existed. Checking an item is a job of its own.
- **Give the verdict, then only what is wrong.** The title is the answer ("It doesn't fit"), and the one number shown is the
  shortfall ("16.5 over"). When it all fits, the bars are enough. Put the ways to fix it right under the problem.
  *Why:* used, total and left were on every line, and only the overage was wanted. The skills that would fix it were at the
  bottom of the card.
- **Ask a setup question once.** A screen that asks what the pilot does is for the first visit. After that the page opens on
  their last pick, with tabs to change it.
- **Say what is wrong in one sentence, with one button that fixes it.** "Your Guardian is in Amamake" and Send by freight. Leave
  out the price, the hull and the other reasons when the next page has them.
- **Show the options side by side with what each one costs.** When a pilot has to choose, such as where to build, list
  every option with the final result and the cost that differs (freight), best first.
- **Suggest the better choice beside the number it changes.** One button with what they gain: "25 wastes less, +1.0M each".
  It opens the comparison, and the pilot still decides. Show one suggestion at a time, and none when nothing is better.
- **Work the example out before you draw it.** Run the real numbers for the case the person gave.
  *Why:* the example was 24 instead of 20. The numbers showed 24 still wasted nearly as much, and 25 was better.
- **Ask whether a number leads to what people will do.** Before you rank a page by it, say in one sentence why a high number means a pilot
  should act, and look for a case where it doesn't.
  *Why:* ships were ranked by how many we lose, and a lost ship isn't always one that someone would buy or fly.
- **When a page ranks people, test the ranking on what already happened.** Compare two or three signals against past results, keep the
  one that separates people best, and show it as a plain chance ("7 in 10") with the rule one click away. Say who may see it.
  *Why:* pilots to invite were sorted by where their ship was, then by name. Fleets flown at the same time of day told best who comes, and
  turned "invite some people" into "25 to fill it".
- **"Can I buy it?" is a count for each place we live in.** One row a place, one column a way to buy, large counts and the lowest price
  under them. Leave out the parts.
  *Why:* the first tab listed every module with its price and stock. Two stacked lists came next, and were still slow to scan.
- **When pilots weigh it differently, show the facts and leave out the verdict.** A verdict fits a check with one right answer, such as
  whether a ship fits. What to build or sell depends on the pilot, so show the amount and where it comes from.
  *Why:* two rounds sorted ships into groups such as "Running out". What was wanted was how much ISK moves, and how.
- **Run a matching rule on every set of answers.** Before you draw a result, count how often each option comes first, and list
  the ones that never do and what they are missing. Show a miss on the result as plainly as a match.
  *Why:* in a quiz that picks a corporation, three could never win because their profiles were empty. No board would have shown it.
  Run it again when a question changes from one answer to several. A fixed bar that worked for one answer passes everyone once
  people pick more, so compare with the typical one instead: with several times of day picked, "30% of their kills" fitted every
  corporation in 474 of 765 sets of answers.
- **Use the pilot's own numbers, and never flatter them.** Where we hold their skills or stock, use those. A default that
  assumes the best case shows a profit they won't make.
  *Why:* the live planner assumes maximum refining skills, and nearly half of our builders are well below that.
- **When the pilot can't do it well, show who can help.** Put people with the skills under the pilot's own characters, with
  what the pilot gains and a button that asks them. People choose to be listed.
- **Split simple from complete.** When some pilots want the answer and others want everything, use two tabs, Basic and
  Advanced. Basic makes the choices, and the safe one is the default. Advanced shows everything. When the detail answers
  separate questions, name the tabs after those instead (Where, Build or buy, Invention, Refining).
- **Don't hand a hard choice back.** When the simple view needs a decision, such as splitting a large amount over
  several items, make it automatically and explain it in the `?` modal. Choosing belongs in Advanced.
- **Guide with the next action, not with narration.** One step open at a time, with its button and the values to copy. If
  the text explains what the interface is doing, cut the text or fix the interface.
  *Why:* a walkthrough where each step explained itself read as "AI trying to over-explain everything".
- **Walk a first-timer through it.** Find out how many people doing this are new to it. When it is most of them, the
  first visit is a set of steps, with every value they must copy into EVE on one screen. Regulars get the short version.
  *Why:* 63 of 101 sellers in 90 days were new, and the first boards only worked for someone who knew the process.
- **Advice that costs ISK errs very low.** Start from one day of sales, rounded down to a plain amount (10, 25, 50, 100), and let
  the pilot raise it. Count what is already on the market, and leave out anything that doesn't sell steadily.
  *Why:* a hauler who follows an optimistic number is left holding the stock. A slow week of sales was still too much.
- **When everyone gets the same advice, show who has taken it.** Let a pilot say what they will bring, show it to the others, and
  let it lapse after a few days.
  *Why:* a list of what the market needs would have sent ten pilots to buy the same item.
- **Say how likely it is, beside what it earns.** High, Medium or Low, worked out from past weeks, with the rule on hover.
  *Why:* a profit was shown with nothing on whether the item would sell.
- **Show a loss before the button, with the way out.** "You lose 8.2M. Haul it yourself to make 13M." Draw it with the good result.
  *Why:* small orders lose ISK to the minimum freight fee, and only the profitable one had been drawn.
- **Put a limit on the field that causes it, with what to do.** When a minimum or a cap changes the price, say it at the input
  and give the amount: "Add 40,000 m³ for the same fee". Take away the hint it replaces, and the note when it no longer applies.
  *Why:* a grey line in the summary, away from the field, already said the minimum fee applied. It wasn't clear enough.
- **A shortcut finishes the job.** A quick-pick button fills in the whole usual answer, not one part of it. Take the list
  from what pilots really use, keep it to about four, and put it in one row under the fields it fills.
  *Why:* a freight calculator had one set of station buttons under From and another under To. One row of popular routes
  replaced both.
- **Offer the assistant where the job is.** When Claude can do something through our MCP, say so at the top of the page where people do it
  by hand, and make asking the main action. Leave it off where clicking is quicker, and where it would pay people or give access.
  *Why:* the first boards showed the assistant only in a flow of its own, so nobody on a settings page would have known.
- **Mark what finishes in game before you list the actions.** Paying SRP, accepting a corporation applicant and delivering a job
  all need someone in EVE. Give an assistant the lookups and the requests, and leave the approval to the person who does it.
  *Why:* a tool list had an SRP approval in it. The site would have said paid when nobody had sent the ISK.
- **For "everything", start from the full list.** Take every action the site has from the code, and give each one an answer: in,
  or out and why. Share the ones left out too.
  *Why:* the first list covered only settings, and had to be widened to the whole site.
- **Try a limit on past changes before you propose it.** Count how many real ones it would have stopped.
  *Why:* a 20% cap on price changes sounded careful. It would have stopped more than half of the SRP changes people had made.
- **Recommend from what went wrong before.** Find the problem in past orders (paid too much, had to buy something else) and rank by
  that. How often something is used doesn't say it needs help. Put the reason in the row: "Spiked in 3 of 7 orders".
  *Why:* a buying list first recommended whatever was used most. The items worth buying ahead were the ones that spiked or ran out.
- **Say what to do ahead of time, then let them act on it.** For a cost that comes from doing everything at once, a better list on
  the day is too late. Recommend early, and turn the recommendation into the job with one button.
  *Why:* the first boards sorted an order that already existed into what to buy now and what to wait for.
- **Say what it costs up front.** Next to the result, show what the pilot needs to start, in plain words ("ISK
  required", not "Pay first").

## Layout

- **Start from the live table.** When redrawing a table pilots already use, keep its columns, names and labels, and
  list each one you change with a reason.
  *Why:* a redraw renamed Depth and dropped LP per week. The feedback came back in the live table's terms, and both
  were restored.
- **Give a new list the row grid of the page it goes on.** Use the same columns and picture size as the rows around it, and keep
  the pictures inside the row's padding.
  *Why:* a new list on the Fleets page had its own columns and pictures that touched the edge, and "looks off" beside the rest.
- **A new job lives in one place.** Put it on the page of the thing it belongs to, and let Discord bring people there. Don't add a
  second list of it somewhere else.
  *Why:* scouting requests were drawn on the fleet and again on the Fleets page. The second list was cut.
- **Keep the row for what decides.** Three numbers at most, in the full version too, and each one ranks the list. Amounts,
  quantities and costs go in the breakdown that opens on click.
  *Why:* the advanced version of a market list had ten columns, "death by columns", when only the simple one had been kept to three.
- **A list longer than one screen has filters, sorting and a way to load more from the first round.** Take the controls from the live
  list pilots already filter. When a filter names the chart's colors, it can be the color key as well.
  *Why:* a list of 37 ships was drawn with search alone, and filters, scrolling and better columns each took a comment.
- **A list of events is one row each: when, what, who.** Everything else opens on a click, on desktop too. "What" names the thing that
  changed, not how many things did.
  *Why:* a fit's change history was drawn with every module swap open on desktop, and closed rows only on the phone. The
  reviewer asked for the rows. When the phone's board is the calmer one, start the desktop from it.
- **Draw the plain list well before you try something clever.** When a list is hard to read, the first board is one row for each
  item, with better pictures, type and spacing. Put grouping, cards or a timeline beside it, not in its place.
  *Why:* a list of timers came back grouped by place, as cards and as a timeline. The answer was simple rows, one for each timer,
  with "a bit more design love".
- **Start a row with what the pilot acts on.** For something in space, that is where it is, down to the planet. Its name comes second.
  *Why:* most rows began with the same words, "Orbital Skyhook", and the place had to be asked for.
- **Something that has started isn't done.** Give what is open right now its own section at the top, with a countdown to when it
  closes. Look in the code for when that is. Leave the section out when it is empty.
  *Why:* the live page called a timer done the moment it came out, the first boards did the same, and it is the minute pilots need it.
- **An owner's logo sits small in the corner of the picture.** About 24px, with a soft dark spot behind it, and none when the owner
  is unknown. It doesn't need a column.
  *Why:* it moved from a column to the picture, and was then still too big.
- **Ask for an amount after the pick, not in the list.** The list is for choosing. The next step has the amount, filled in and
  editable, beside what it costs and earns.
  *Why:* a "Bring" column told every pilot the same number before they had picked anything.
- **Name a repeated label once, in the heading.** On a phone, "+28%, 6 days" under each name is enough when the heading says
  "Markup, days of supply".
  *Why:* the words on every row were most of what made the phone list too much to read.
- **Decide who sees each amount.** Reward, collateral and similar figures go in the breakdown, and only the people who
  work with them can open it. Everyone else gets no arrow. Write in the issue that the server leaves them out too.
  *Why:* a contracts table was redrawn twice, first to move the details into the row's breakdown, then to move the ISK
  there as well.
- **Labels in a column are all one width.** Thin, Steady and Deep line up whatever their length.
- **Use tabs, not a page that scrolls forever.** A review pane that grew past one screen became Qualifications /
  Background / History tabs.
  *Why:* chiefs read one question at a time ("do they qualify?", "who are they?", "have we seen them before?").
- **Hide a tab that would be empty.** With no earlier decisions, there is no History tab, not one that says "none".
  The exception is a tab people look for on every item, such as a fit's History: keep it, with one line that says nothing has changed.
- **One extra action gets one line.** Put the example in the field as its hint, name the action on the button, and stop there: no
  heading, card or list of suggestions. Each state is the same line with a different button. On a phone it is only the button.
  *Why:* a banner for asking Claude came with all of those, and was sent back to be streamlined.
- **A call to action sits above the tabs.** It is about the whole page, so it doesn't belong inside Overview. Use one card, tick off
  what is done, and take the card away when nothing is left to do. What people hand in gets a tab of its own.
  *Why:* the ask was drawn as part of Overview, and had to be moved.
- **For something every page gets, attach it to a part every page has.** Before you give a button one fixed place, open ten pages and
  look for that place on each. If the layouts differ, use the title, not a corner or a row of buttons.
  *Why:* share was drawn as a boxed button at the top right of every header. The pages have no common place for buttons, so it
  became a small icon on the end of the title.
- **Under a title there are only tabs.** The main button goes beside the title, search and switches on the first line of the list, and
  rare tools at the foot of the page. Another page of the same kind is a tab, not a button.
  *Why:* buttons, search and switches were squeezed around the tabs, in a different place on each page.
- **Start from one of the five page layouts.** List, one thing, form, guide or menu page, with the spots and sizes in
  `docs/design/page-layouts/README.md`. Say so when a page needs something they don't have.
  *Why:* production had titles at three heights and header buttons at five, because every page placed its own.
- **Tabs are quieter than the title, and start on its left edge.** Smaller type, grey until open, one line under them all.
  *Why:* a large title over large gold tabs looked untidy even with every button in the right place.
- **A page inside a section keeps the section's title.** The open tab says which page it is.
  *Why:* Battle reports had its own title, so the heading changed and moved when the tab did.
- **One bar at the bottom, and it never repeats a button on the screen.** It has the page's action once the title's button has
  scrolled away. Unsaved changes and picked items take it over. News and rankings don't belong in it.
  *Why:* five different strips shared that place, and the first drawing of one bar still showed the same red button twice.
- **News for everyone arrives and leaves again.** One card slides into the corner above the bottom bar, with a close button and a timer.
  Say when it leaves, when it comes back, and what makes it stop for good. The design is in `docs/design/deployment-update/README.md`.
  *Why:* a red banner covered every page until it was hidden. The small tab that replaced it was too easy to miss, and five more fixed
  places were turned down for something that pops in.
- **Name a button by what it does, with the same words on the page and in its form.** Create something new, add what is already in
  EVE, submit what needs approval, save a change.
  *Why:* "New report" opened a form that ended in "Build report".
- **A page that collects things opens on the newest, and its tabs are kinds.** Put the newest of the main kinds at the top, then give each
  kind a tab. A series is a filter inside its kind, shown by its logo. Show posters whole, and give a report its headline.
  *Why:* the content page had a sliding row for each of about 14 series, and the newest video was five screens down. The new order was
  approved in the first round.
- **Break up a second row of buttons by who uses each one.** Under the tabs, write down who needs each button and how often it is
  opened. What everyone needs is the page itself, what waits for an answer is a count on the tab, one person's settings are the
  gear, and what a manager runs goes in Admin.
  *Why:* five buttons sat under the Mentors tab, on three rows on a phone, and most pilots needed one of them. A nicer row would have
  kept the problem. Giving each a home of its own was approved in the first round.
- **An action in a row of tabs goes last and looks different.** Give it an outbound icon, and let it open the job at once.
  Don't put a page about the action behind the tab first.
  *Why:* Apply sat between two tabs, opened a page about applying, and had a second button in the header.
- **A form's button comes after the last question.** The bottom bar may hold the same button while that one is out of view, and
  never a count of what is left. What is missing shows on the question itself: an outline and one line that says what to do.
  *Why:* a bar that counted the answers left was questioned at first sight.
- **Keep the same layout for the same job.** Members uses the same queue-and-review layout as Requests, with
  different filters, header buttons and tab names.
  *Why:* a chief learns one screen. Two layouts for "look at a pilot and act" doubled what they had to learn.
- **One action on each item in a list.** It opens the item, and copy, share and the rest live there. When someone asks for
  another button on a card, draw the page it opens as well, and ask whether the button belongs there instead.
  When opening it is the only action, make the whole card the link and leave the button out: a white caret at its right edge says it opens.
  *Why:* fitting cards went from Copy, to Copy and Share, to a single View, and then to a caret.
- **Tabs that fit can still be too many.** Keep about four in the row, the ones most pilots came for, and put the rest under More at
  every width. Order the first-visit choices the same way.
  *Why:* nine fittings tabs were measured, fitted in one row, and were drawn that way. The answer was four and a More menu, so that
  pilots aren't faced with too many choices.
- **A small tool for the whole page is an icon after share.** Download, for example: the same size and grey, on the end of the title,
  with its words in the menu it opens. Look at the header's leftovers when you redraw what is under it.
  *Why:* Download stayed between the title and the search for three rounds, on a line of its own on phones, until it was asked about.
- **Open an item over its list.** Use the site's viewers (`FittingView`, `ContentViewer`), so Back returns the pilot to the same
  place. A shared link opens the full page. Draw both.
  *Why:* the page for one fitting was drawn on its own first, and the way back to the list had to be asked for.
- **Label a group once.** When neighbours share a highlight, put one outline and one label around all of them. The highlight is
  for telling items apart, so it goes away on the item's own page.
- **Fold what only some pilots need.** Refits and missing skills are closed rows with a count, not blocks of text.
- **Leave out what the main button already carries.** When Copy brings something along, don't list it as well. Keep a row only for what
  has a Copy of its own.
  *Why:* a fit's cargo was a closed row in two designs. "It can just be in the copy fit, they don't need to view it."
- **Give the thing its room and the answers a fixed column.** On a detail page, the long list goes on the left and the panels
  that answer questions go in one fixed column on the right, in the order a pilot asks them.
- **Use the picture pilots know from the game.** When the game already shows the same thing, such as a ship's fitting, draw it the
  game's way before you invent a layout, with the same places for each part. Then check each part of it on our page: the game's
  "free / total" wasn't understood, and its colors were too dark on our black.
  *Why:* several layouts for a fit were drawn, and the fitting ring won at once because "people are very familiar with this".
- **Decide the text styles before you draw the board.** Write down one size each for the title, headings, reading text and side
  notes, and what may be bold. White is for reading, grey for what sits beside it, red for a problem, gold for small accents.
  *Why:* after many small fixes a page had text "all over the place", and nothing in it came first.
- **What is about one pilot goes in one tab.** Whether it fits them, what they are missing and what to swap belong together. The first
  tab keeps what is true for everyone, with one line that links there when something is wrong.
  *Why:* the pilot picker and the swaps were each drawn on the first tab, and each had to be moved.
- **One switch on a page that looks like tabs.** Make the second a dropdown beside the heading it changes.
- **A total is the last row of its list.** Not a heading above it.
- **Long text shows its first paragraph, then Read more on a line of its own.**
  *Why:* "show all of it" was asked for, and taken back on seeing it.
- **Separate with one thing.** A fill, a line or a gap, not all three. Cards are a fill with no border, and plain rows are a line
  with no fill. Leave a bigger gap between rows when a label sits on an outline, so it never touches the card above.
- **Pictures first when pilots choose a ship or a doctrine.** Small pictures with names beat rows of text and a list with a
  preview, even when the rows fit more on the screen.
- **A name goes on a large picture, and under a small one.** Below about 100px high, show the whole ship with nothing on top.
- **A long name goes under its picture, not beside it.** In a card narrower than about 250px, a name beside a logo gets half the width.
  Try the longest real names, and one written with spaces between its letters.
  *Why:* alliance names had 110px and broke into up to four lines, so cards in one row had different heights.
- **One group per line, named at the top of its row.** Don't centre the name beside its items, because it drifts when they wrap.
  Don't let small groups share a line either.
- **Make the way between pages quieter than the page.** A switcher is one thin row: grey pictures, and colour only on the open
  one. Leave out types, states and outlines.
- **Set a group's name into its line.** The line then groups and names at once, and saves a row. Draw it as a bracket that turns
  down at both ends, starting on the first item's edge and ending on the last one's.
  *Why:* it took six versions. The last comment was that the lines were right "but crudely done": they didn't meet anything.
- **Search belongs on a long list.** A page or a tab short enough to look over doesn't need its own. Count what one tab holds before you
  draw it: about a dozen picture cards need no search.
  *Why:* thirteen doctrines had a search box, and it was "not needed". In tabs, the longest list is nine cards.
- **Don't box a group that grows.** Draw the group with one item more than fits its row. If the box is then mostly empty, use a tab or a
  heading. Groups on one page share the same columns.
  *Why:* an outline was approved around exactly four doctrines. The fifth arrived within ten days, sat alone in a box of empty space, and
  the page was "visually weird".
- **Tabs for places are our staging and our deployment.** The deployment comes first while there is one. What has no place goes in the
  home staging's tab, not in a tab of its own, and what flies from both is in both.
  *Why:* a third tab, "Elsewhere", was drawn for doctrines nobody had placed yet. It was the one thing cut.
- **Keep the list in view while the detail scrolls.** The queue is sticky so the next pilot is one click away.
- **Picking several is in plain view.** When people act on many rows at once, every row has its checkbox and ticking one opens the
  bottom bar with the count and the actions. Dim an action that fits nobody ticked. The confirm names who changes and counts who won't.
  *Why:* a calmer list hid picking behind a "Pick pilots" link, and the checkboxes and the bar had to be asked for.
- **An opened row is laid out on the row above it.** A strip of the short facts, then two or three headed columns that start on the row's
  own column edges, then the actions at the foot. On a phone the columns fold, with one open.
  *Why:* the same facts as one loose block "need to be more structured", and then took another round to line up.
- **An action in a row looks like a button.** Give it a fill or a border. Coloured text at the end of a row reads as a label.
- **A card's action goes at its foot, after what it acts on.** The button names the action ("Offer minerals"), and side by side
  cards keep their buttons on one line.
  *Why:* grey buttons beside the card titles were in the wrong place, didn't stand out, and didn't line up.

- **New information wears the page's own style.** On a page with a strong look, set additions in the type, sizes and
  spacing it already has, with no panels or label-and-value rows from elsewhere.
  *Why:* the right fonts and colours still looked "clunky" beside the slides, because the layout came from another page.
- **Close the empty space around a block, not only inside it.** Measure from the last thing above the block to its
  first pixel, on desktop and phone. A block has no padding of its own when the page already spaces it, and a picture
  is cropped to its drawing, so it starts on the page margin and nothing pads it out.
  *Why:* the empty states were liked, but the page's padding, the block's padding and the picture's see-through edges
  added up, and the round had to be redone for spacing.
- **Say when a small fix reaches every page.** If tightening one screen means changing a shared layout, say so with the
  design and check several other pages before building it.
- **A small fact goes inside the card it describes.** "Last updated" belongs in the small line of the stat card, where the
  other cards have theirs, not on a line of its own.
  That line says when, not a second figure.
  *Why:* it was moved from under the title to above the table before it landed there, and later a total had to come out of it.
- **A table of a trip reads in the order it happens.** Join the stops with a line, and put the columns in the pilot's order:
  arrive, wait, leave, then what is there. Draw the time they compare as a bar on one scale, beside the figure.
  *Why:* the jump planner's stops had the right facts as loose text, and the table was the one part sent back.
- **On a phone, a table row is a few short lines.** Name and main figure on the first line, the rest under it.
  No button on a closed row: a tap opens the details and the actions.
  *Why:* a grid of labels and values, one per column, was "rough" to read. A button on every row was too much as well.
- **On a phone, side panels become tabs.** Stacked under the main content, they make a page that never ends. One strip of tabs
  at a time: a second strip becomes a dropdown, and search becomes an icon.
  *Why:* the phone screens repeated the desktop cards and panels and came back as "excessively busy".
- **On a phone, open one group at a time.** The first starts open. Rare groups share a row, and the description goes last.
  *Why:* a doctrine with ten roles was 2,300px of cards on a phone. It is now about 1,000.
- **Count a phone page in screens, and split a long one.** Past about three screens, a report becomes tabs that stay under the title,
  and a guide or newsletter becomes closed rows, which double as its contents. Open with the answer. Name what you left out on phones.
  *Why:* two reports were 23 and 15 screens long. As tabs of one or two screens they were approved in the first round.
- **Cut off the last item of a row that slides.** A hard edge through a name shows there is more. A row that fits exactly looks
  finished.
- **On a phone, every modal is a drawer from the bottom edge.** That covers confirmations, forms, long text and lists, and posts and
  reports too. Use the sizes in `docs/design/phone-drawers/README.md`, and draw forms with the keyboard open.
  *Why:* modals hung from the top, floated in the middle or filled the screen, depending on which component drew them.
- **A panel on a phone keeps its button in view.** Draw it from the bottom edge over a dimmed page, with the title and the main button
  fixed and only the middle scrolling. Measure it at the height the browser leaves (about 393 x 695, and 360 x 560 for a small phone), not
  at the full 844.
  *Why:* a filters panel fitted on its board, and its button was cut off in a real browser.
- **Cut the chrome before the pictures.** Item and ship icons are how pilots read a list, so they stay, smaller, when borders,
  boxes and second buttons go.
  *Why:* the calmer phone screens dropped the module icons, and they had to come back.
- **Resize a control when you move it.** Arrows drawn for the middle of a slide were far too big beside a row of logos.
- **A row for moving along shows a few, with the open one in the middle.** Five and two arrows are enough, on phones too. What was written
  under every item moves to the open one, and is said once.
  *Why:* 13 logos with timezones under each made a page "very busy". Five were approved in the first round.
- **Leave out what doesn't apply.** Don't grey it out.
  *Why:* a greyed-out timezone didn't read as "they don't fly then".

- **Standardize the layout, not the atmosphere.** Pages share a grid, a header and buttons. Each keeps its own background and one large
  picture. Compare how much of the first screen is art before and after, and look at three pages of a set together.
  *Why:* each redesign was approved, and two weeks of them left the site with less character. The art on the fittings
  list went from 63% of the first screen to 12%, and nothing in these notes protected it.
- **Look at a shared background behind every layout it sits under.** Dark on the left where the title is, and the subject where no
  content covers it.
  *Why:* the covers never changed, but new layouts put their content over the brightest part.

- **Cutting words can leave a page looking unfinished.** Use large ship renders, picture cards and rows that fill their
  width. A thin row with a small thumbnail looks like a placeholder.
  *Why:* the simplified planner came back as "primitive", and its list of plans as "very low quality".
- **A large number on its own looks unfinished.** Give it something to compare with, such as the same figure for each of the
  last three months in small bars. If the panel then outgrows its neighbours, give it a row of its own.
  *Why:* three bare numbers in a card were "primitive". With charts, the card left the two beside it half empty until it
  took the full width.
- **One set of columns for the whole page.** Every section uses the same column edges, not only the cards within one section.
  *Why:* each section was tidy alone, and the page still came back as not lined up.

## Content

- **An empty page is a screen of its own.** Say what is missing in one line, add one light line, and offer one next
  step, or none when the header already has the button. Hide what has nothing to work on: counts, search, filters,
  stat tiles. A search with no match names what was typed and offers "Clear search".
  *Why:* every empty page had its own grey sentence under a "Showing 0" and a search box.
- **One row of filters with one All.** When a list has two rows, look in the data for how they overlap. A choice in one row is often a
  part of a choice in the other, and can join it as a kind of its own. Let several be picked, so no combination is lost.
  *Why:* fleets had a row for who runs them and a row for their type, each with an All. Every recent tribe fleet had the same type, so
  one row could say both.
- **Draw every menu open, over its real list, with something picked.** Look for edges past the button or the page, rows hidden by the
  table's headings, and numbers on the other filters that no longer match the list.
  *Why:* the live menu ran off the page. On the first drawings, the table's headings covered another menu's first rows, and "All 17" sat over 7 results.
- **Show a filter only when it would change the list.** Leave out choices with nothing behind them, and the whole row when there is one
  kind. Count how often that is before you draw, and make the usual week the first board.
  *Why:* a page with one fleet on it had nine filter buttons, three of them faded at 0.
- **Draw the picture for the page it is on.** Pick the prop by what is missing (a clock for timers, a wrench for
  orders), in the same style as the original. One pose may cover one meaning, such as every search with no match.
  *Why:* the first round reused three poses on eighteen pages, and new ones that fit were asked for.
- **Look at every picture we have before you pick one.** Put all the site's post pictures on contact sheets
  (`/api/blog/posts?page_size=300` lists them), and choose for how well each fits and how good it looks. Try the page's own picture first,
  read the words on a poster, and check its size. Show the picks as a set.
  *Why:* covers were taken from the posters a page already linked. The style was liked at once, and the covers were sent back for "the best
  possible". A poster naming the very system, and the page's own drawing, had both been missed.
- **A cover says its topic without the title.** Hide the name and ask someone what the page is about. Show the thing itself (rising gold
  for ISK, a camera frame for recording), and a face only when the page is about people.
  *Why:* a cover about earning ISK "didn't seem very ISK clear", and a portrait on a guide to recording fights was weird.
- **Don't draw what isn't written.** A "coming soon" entry gets no picture or card. Suggest cutting it.
  *Why:* a guide that had waited for its text got a new cover, and was cut entirely.
- **Fit a poster to the frame without cutting its words.** Set each crop by hand. When a crop would cut the lettering, extend the
  poster's own border. Don't show the same picture twice on one screen.
- **Keep a mascot drawing to one idea.** Thin line arms, a plain body, at most two props and nothing bulky, like the drawings already on
  the site. Look at it at the size it is used, on a phone.
  *Why:* one drawing took three rounds. Each round took away props, sleeves or outlines.
- **A joke or a reference has to land at a glance.** Draw the one or two things everyone knows it by (the hair, the jacket, the walk),
  not a scene that explains it.
  *Why:* a version with sunglasses wasn't recognised, and one with a jukebox and a catchphrase was too much.
- **The mascot stays on its own page.** Cards that lead to that page sit beside other cards, so they keep the EVE art of the set.
  *Why:* a mascot on one of five Alliance cards was turned down at once.
- **Say which place a location is.** Pick up, deliver to and refine in are three different places. Name the job in the label, and
  put the place the pilot has to go to first.
  *Why:* a form opened with "Location: Amamake", where the ore is refined, while the stock was in Amo.
- **A merged list says which kind each row is.** When two lists become one, add a Type column and a filter.
  *Why:* buys and sells looked the same once they shared a table.
- **Let people offer what goes out of date.** When a page depends on balances someone has to keep up, show what is needed and let
  pilots offer what they have.
  *Why:* an order listed Loyalty Point stockpiles that were no longer kept up to date.
- **Drop a number nobody acts on.** "Share of weekly sales" was correct and helped no one. If a limit matters, apply it
  and show the result.
- **Line up group portraits by the head, not the picture.** Give each row one head size, crop at the shoulders, cover no
  face, and fade the foot into the card. Look at the phone size first.
  *Why:* portraits scaled to one height had heads of different sizes, hidden faces and people cut off at the edges.
- **Use the in-game icon.** Take ship class and role icons from the current EVE set (the npm package
  `@eve-online-tools/eve-ship-tree`), and check each is the right class.
  *Why:* a FAX drawn with the armor icon, and a carrier with the supercarrier's, were noticed at once.
- **One kind of drawing in a set.** Cut every subject from the same kind of source, give them one tone range and one size, and
  look at the whole set small.
  *Why:* three flat drawings among engraved EVE art were "significantly lower quality". Styles were turned down for uneven
  pictures as well.
- **A badge says what it is without a hover.** One subject, its name in big type, and a ground colour for its kind. Try it at the
  smallest size it is used.
  *Why:* the badges were liked, and nobody could tell which was which.
- **Look at a new emblem for old meanings.** Check it against extremist and military symbols: a dark shape in a pale disc on red, or
  bent arms round a hub. Change it if someone could take it for one.
- **Assume there can be several.** For each thing a page shows one of, ask whether there can be more. Draw two, and say what tells
  them apart. Ask the same about a question's answers, above all about habits.
  *Why:* a group's page had room for one staging. Many groups have one for capitals and another for the rest. "When do you play?" took
  one answer, and most pilots have several.
- **Say whose time it is, on every time.** Show the pilot's own time and EVE time side by side, each with its name and the time it is
  now. Write the pilot's in their own 12 or 24 hour style, and make EVE time quieter, not yellow, which reads as picked.
  *Why:* the live quiz said "18:00 to 23:00" and turned it into EVE time behind the page. Most pilots convert times all day, so
  nobody could tell which one it was.
- **In a list of times, show EVE time only.** Say "EVE time" once, in the heading, and put the pilot's own time on hover, or in the
  opened row on a phone. Both side by side is for when a pilot picks a time.
  *Why:* two times on every row were cut to one, because the countdown already says how long there is.
- **One question per list of choices.** Hours and days are two questions, so give each its own direction in a grid. Cover the
  whole range with no gaps, and split a choice that holds two kinds of people.
  *Why:* "Weekends" sat beside "Evenings", so a weekend evening was both. "Daytime" ran from 9 to 17, left out the early morning, and
  mixed mornings with afternoons.
- **Next to a person, show how to reach them.** Use the Discord name when we have it, and let it open a message.
  *Why:* contacts at other groups were drawn as a name and a role, which nobody can write to.
- **Call a guess a recommendation.** Name it after what the reader does with it, and show the evidence behind it.
  *Why:* a tab of guesses was called "Likely", which says how sure we are and not what to do.
- **Draw the large case and the limit.** Show what happens with fifty times the usual amount, and when there is nothing
  left to suggest.
  *Why:* the first question on a finished-looking board was what it does with a lot of LP. It left most of it unused.
- **Draw the first day.** Beside the board with everything filled in, draw the page as it is the morning it goes live: the real groups or
  pilots, their real names, and nothing else saved yet. Then follow how the first piece of information gets in, and who enters it.
  *Why:* the affiliations list was approved with agreements and stagings on every card. It went live with names only, every enemy said
  "Staging not known", nothing on the list added a group, and the people who scout couldn't write anything down.
- **A choice says what it is for.** Read each option without its heading. "Ready to fly" and "Fully trained" stand alone, "Minimum"
  and "Optimal" don't.
- **Show each fact once, across the whole flow.** When a count appeared in a heading and again in a summary line, the
  reviewer asked for one to go. The same goes for two pages in a row: the first gets the pilot to click, and the details
  belong on the second. Two tabs are the same: give each one a job (Overview is what to bring, Participants is who is
  coming), and keep the other's content off it.
- **Round in the simple version, exact in the full one.** 890K in Basic, 894,000 in Advanced.
  *Why:* exact figures looked like a live ticker to pilots who only needed the size of it.
- **Set the unit letter apart from the amount.** One decimal, a small gap, and the letter lighter: 79.5 B. Look at it at the size and in
  the font it is used.
  *Why:* "80B" read as 808.
- **Use the trade's own term for a measure.** Look up what traders or the industry call it: "Days of supply", not "Runs out in".
- **Put the live figures and the archive in one place.** The current month opens the page, and the past reports are listed under it.
  *Why:* a tab of sales and the monthly reports told the same story in two places.
- **Mark the days with missing data.** Hatch them and say so in one line. Check how complete the data is before you draw a chart.
  *Why:* four days of failed checks looked like a fall in sales.
- **Check a new number against the live site.** Before you show a count, find where the site already shows it and use the
  same source.
  *Why:* a board said 78 US pilots where the corporation's own page said 84, and the numbers had to be corrected after
  they were shared.
- **When you add up sources, look for one event in two of them.** Pull the largest items and follow a few by hand. Write the rule that
  counts each once in the issue.
  *Why:* a ship order handed over by contract was in both totals, and one large delivery put its hull at the top.
- **Work out every choice with a script before you draw it.** When a page offers plans to compare, calculate all of them with the
  real formula, the awkward cases as well, and check that the advice still holds.
  *Why:* a plan to rest on the way was drawn for a pilot who already had jump fatigue. The sums showed that waiting before the
  first jump is what helps, and the whole screen had to change.
- **When the site picks for the pilot, let them see every other choice.** Show the best few, a link to all of them with the same
  facts side by side, and what the page looks like after they switch.
  *Why:* the jump planner offered two or three other stops, and pilots need any system in range.
- **Say what a number counts, in its label.** If the label can't say it in a few words, the number is probably the wrong one.
  *Why:* "123 fleets" on a corporation's page read as its own fleets. It was alliance fleets that any member had joined.
- **An award's name says what was won.** "Top solo pilot" and "Plexer" need no explaining. If a name needs a second line, it is the
  wrong name.
  *Why:* "Closer" and "Warlord" both had to be asked about.
- **Show what is given differently from what is earned.** A position someone holds is an ID card. A thing they did is a stamp.
  *Why:* tribe chiefs were drawn as achievements beside fleets flown.
- **Swap a reason for the number that shows it.** "Covers about 55% of a fitted ship" says more than a sentence on why a role is
  covered. Say in the issue how it is worked out and what it leaves out.
  *Why:* a line of reasoning on each card was "text we don't need anymore".
- **Show a pilot their own total beside the average.** One figure, one bar for them, one for the average, over the same period.
  *Why:* a page about what the alliance pays never said what the pilot had been paid, or whether that is a lot.
- **Keep one line on what a program is for.** When you cut the copy on a page, check that the purpose and the link that explains
  it are still there.
  *Why:* the redrawn SRP page had lost "Learn more", and what the program is about had to be asked for.
- **Check the guides against what the site does.** Search them for the rule a screen shows. When they disagree, ask which is right
  and list every guide to correct in the issue.
  *Why:* three guides said damage ships are never covered, while the site had amounts and paid claims for some.
- **Show what is normal for one person, in a month.** Totals and shares say how big a group is. Someone deciding whether to join
  wants to know what a typical member does. Use the median and whole months, and count quiet members as zero.
  *Why:* a chart of pilots by fleets flown was replaced by fleets, kills and voice for a typical pilot, first over 90 days
  and then by month.
- **When a label changes, check the data behind it.** Write what is missing in the issue.
  *Why:* "Fleet turnout by hour" became "Combat activity by hour", and the chart has no kills in it. Hours in voice turned out
  to cover only one of the two places pilots talk.
- **Keep warnings apart from small print.** The line about losing your account sits on its own, not among the terms.
- **Put one fact on each line.** "Corp · tenure · applied date · waiting" on one line was "too much in one little
  line". Keep the line that drives the decision (how long they've waited) and move the rest to hover text.
- **Show the evidence, not just the verdict.** "Has a dread" became an expandable list of every capital on every
  character, with its location and whether it counts. One required skill became a table of every skill with each
  character's level.
- **Show the whole account.** List every character on the account, including the ones that didn't apply.
- **Let a status open to its reason.** Show the three largest causes with their amounts, and the rest behind "16 more". Take them from
  the rule that sets the status, not from a list that sounds close.
  *Why:* "in demand" gave no reason. The live pop-up listed everything an item could go into, when the rule was what had been ordered.
- **Never write a figure into the copy when a setting holds it.** Compare the page's text with the live settings, and draw the figure
  from there.
  *Why:* a page promised "full Jita buy" while the settings paid 95%, and named one of the two stations it accepted.
- **Use binary status words.** The queue reads Qualified (green) or Unqualified (warning), with no softer
  in-between labels like "needs a look". The reason is one click in, not another label.
- **Mark the exception, not every item.** When most ships aren't ready, mark the ones that are. If a mark is on nearly every
  card, a smaller mark isn't the fix.
  *Why:* "Not ready" became warning icons, then better icons, and then all of them were removed.
- **Say who something is for before it opens.** A logo on the card, its meaning on hover, and a short question when someone
  outside the group opens it. No line of text on every card.
- **Fit the content to the stage.** A request shows the trial summary and background. A member shows Activity
  (inside the group and across the alliance) instead, because their trial no longer matters.
- **Choose the window that matches how chiefs think.** Comparisons use the last 90 days, against the pilot's own
  corp. Every number on the page covers the same days, even when a live part of it covers fewer. Say in the issue what has to change.
  *Why:* a pilot's comparison covered 30 days beside fleets and kills over 90, because the live page did.
- **How long matters more than since when.** Write time in a corporation as "2 yr 4 mo 6 d" and put the date on hover, with another
  place for it on phones.
- **Name things the way chiefs talk.** "Decided" became "Audit log", the first member tab became "Capabilities", and
  decline reasons use the chiefs' own words ("Needs more alliance activity", "Still on trial").
- **Prefill text, but let the chief edit it.** A chief sets the welcome note once in Settings, and each approval
  starts from it.
- **A picture that stands for all of us says what we are proud of.** Ask what the alliance wants to be known for, look at how it already
  describes itself, and show three headlines side by side in the first round.
  *Why:* a home page picture went through "Faction warfare" and "The fleet never sleeps" before "Where the content is". We fight in faction
  warfare, but that isn't who we are, and "content-driven alliance" was already on the live page.
- **"What to expect" means words, not figures.** Before a click, one small line says what is on the page ("Four questions, then your
  match"). Leave metrics out unless someone asks for them.
  *Why:* live numbers were put on link pictures when a few plain words were wanted. The ISK destroyed was taken off a campaign's card too.
- **Make a picture of a page from the page itself.** When something already has a look people like, such as a corporation's slide,
  take the picture's art, order and words from it, so it can be made automatically for all of them.
  *Why:* a corporation's picture was a ship and a name. The slide already had its people, ships, logo and tagline.
- **A picture on a small card needs one thing to look at.** Shrink it to the size it is shown before you use it. If you can't say what
  it is, soften the background, keep the subject sharp and crop closer. Give the card a button that says where it goes.
  *Why:* a campaign's art looked good as a cover. On a card it was only fire texture, "hard to tell what it is and not appealing to
  click". The same art was chosen once the fire was softened.
- **Read the owner's rules before you use someone else's logo.** Say what they allow, and use the name in words when the logo isn't
  allowed. CCP's are in `docs/desktop/ccp-third-party-guidelines.md`.

## Colour

- **Orange is reserved for colour-blind mode.** Show a shortfall (a skill one level short) in faded text with
  "· short", not in a new warning colour.
- **Measure a color from the game on our black before you use it.** Lighten it until it reaches 3 to 1 for a bar and 4.5 to 1 for
  text, and compare it with our red.
  *Why:* the game's power grid red was almost invisible, and what could be seen of it looked like a warning.
- **Keep to the site's colours.** Green means yes, fleet-red means a destructive action, and the fleet-yellow chip
  means a warning. Buttons are solid fills, and transparent is the only quiet variant.

- **Colour the number that ranks a list.** In a table of profits, colour the profit by how good it is, so the best and
  worst stand out without reading. Colour only that number and its margin, and put the cut-offs in the `?` modal. The
  build planner uses orange for a thin margin, which is an exception to the orange rule above.
- **Colours that tell kinds apart have to look different at a glance.** Check them side by side, as thin as they are drawn, with a colour
  blindness checker. Two pale tints of the site's colours aren't enough.
  *Why:* pale blue, pale gold and grey ran together in a 12px bar.

- **New art keeps the original artist's palette.** Measure the site's first pictures (hue, strength of color, brightness) before you draw,
  and make a set differ by its subject, not its color. The skies and limits are in `docs/design/guide-covers/README.md`.
  *Why:* a set drawn to be distinct gave each picture its own bright sky. It was sent back as too colorful, and the same drift had been
  flagged before.
- **A style rule that slipped twice becomes a check.** Draw it as a page in the component library with a do and a don't, find a number
  that the original work passes, and fail the pull request that breaks it. Say what the number can't judge.
  *Why:* the style had been written down once, was applied to one page, and new pictures kept drifting.

## Messages to pilots

- **Every decision tells the pilot.** Approving or declining sends a Discord DM. It is on by default because a pilot
  who applied is waiting for the answer, and pilots can turn it off in their notification settings.
- **A Discord post is about one thing, and keeps itself up to date.** Give each fleet, order or ticket one post, and edit it as things
  change. Draw what the second and third press of the button do to it, and how people hear about a change, because an edit notifies nobody.
  *Why:* the board for scouting showed one post with three asks. Pilots ask one at a time, so one fleet filled the channel with four posts.
- **When someone has to do something before a set time, plan the reminders in the first round.** Say when each goes out, to whom,
  and what makes it unnecessary. One to the group while nobody has the job, one to the person who has it.
  *Why:* the post was approved with "we probably need some reminders up to the fleet time".
- **A decline names a reason and a date.** The pilot sees why, the chief's message, and the date they can apply
  again. The Apply button shows the same date until it passes.

- **A post for a group goes to the channel that group already set.** Use its own settings for the channel and the role, and check
  that they are filled in. If they are empty, say so in the issue, because nobody would see the post.
  *Why:* the boards showed a post in a channel and listed "which channel?" as an open question, when the group had a setting for it.

## Between a pilot and the alliance

- **Start the job where it comes up.** A loss is claimed on the page of the fleet it happened in, not on a separate form that
  asks for a link to it.
  *Why:* most covered losses were never claimed, though the fleet's page already knew about every one.
- **Clear isn't the same as effortless.** Before you smooth out a flow that spends the alliance's ISK, ask which step should
  stay deliberate. Explain the rules and the deadline, and keep the pilot submitting it.
  *Why:* the aim for SRP was that pilots understand it, not that every loss is paid without a thought.
- **Ask how an exchange works before drawing it.** Who pays first, by what means (contract, transfer), who receives it when
  one person orders for others, what costs extra, and what someone outside the alliance does.
  *Why:* buying LP was drawn with payment last and for members only. Both were wrong, and every screen after the order
  changed.
- **When a plan needs other people, draw their side and their pay in the first round.** Show what they pay, what we pay, what they
  make and what we promise, with one worked example at real prices.
  *Why:* buying parts slowly was drawn as a list for one buyer. Who does it, and what they earn, was the next question.
- **Collect real agreements before you draw a form for them.** Ask for two or three, and check that the form can hold each one:
  several parties, one evening only, some things allowed and others not, or one side promising more than the other. Until you have
  them, the list of kinds is an open question.
  *Why:* the form was drawn first, and the first question was whether it fits the agreements we already have. It didn't: a week after
  it went live it needed fixed terms, a column for each side and other audiences, and nobody had saved an agreement in it.
- **When two sides can promise different things, draw one table:** a row for each term, a column for each side. Show it the same way
  in the form and on the page, and write "No promise" where a side gave nothing.
  *Why:* uneven deals were the hard part of the ask, and this was approved in the first round.
- **Look up every audience before you ask who may see something.** For each one, name the role, tribe or setting that decides it, and how many
  pilots are in it. Put that beside the question.
  *Why:* "should Diplomats see it?" came back with "I don't think we have a diplomats role". We did, as a tribe group with two pilots.
- **Don't say "none" to someone who can't see what there is.** Leave the whole tab or section out. An empty one would be wrong, and they might act on it.
- **Say when the pilot does all the work.** On a tool that only plans, put the steps they do themselves first, and repeat it where they
  act. Name the button after what it makes ("Make purchase list") and the total after who pays ("You pay in Jita").
  *Why:* "Order fittings" read as if someone would buy, move and fit them.
- **Show every step from the start.** A tracker lists what is done, what is happening now and what comes next, including the
  steps that are ours.
  *Why:* a page that only showed the current step was the first thing sent back.
- **Look for what already does part of the job.** Read the live page's other tabs and what the bot sends before you add a
  reminder, a step or a figure. Then show what already happened ("We reminded your recruiters on Dec 20").
  *Why:* a design for waiting applicants began with a button to nudge recruiters. The bot had been doing it, and the steps and
  the answer time were already on the Apply tab.
- **Ask only for what is used at that moment.** Write down who reads each field and when. If they will find out another way by
  then, leave it out.
  *Why:* scouts were asked for ship scans hours before a fleet that would do its own when it got there.
- **Let pilots pick instead of paste.** Offer what we already know, such as their losses during the fleet. A pasted link is the
  fallback.
  *Why:* a pilot on a phone doesn't have the link.
- **Work without the data.** When we can't see a wallet or a hangar, the pilot types the number and carries on.
  *Why:* the first boards for selling LP assumed we always knew the balance.
- **Finish the walkthrough for them.** When the last step is asking staff for something, the site opens the ticket with
  everything already checked and filled in.
- **Teach the part that happens outside the site.** When we ask for something made in another program, draw the guide with it:
  the program, the exact settings to copy, the file size, the folder it lands in, and a short test. Say so when nobody has tried
  the steps yet.
  *Why:* the first boards asked for a video and never said how to record one. That had to be asked for.
- **Follow the file all the way to the person who uses it.** Draw where it starts, how it gets to us, and how our own team gets it
  out again. Check the outside service's terms for that last step, not only for the upload.
  *Why:* "how do they upload it?" and "how do we get the video out of YouTube?" were both asked after the screens looked finished.
- **When other people are in it, tell them first and give them a way out.** Put the notice where they join (the ping, the voice
  page), and a link to ask for removal on the thing itself.
- **Ask for support after the good moment.** A pilot who has just submitted a loss sees what pays for it and how to help. It
  never stands between them and the claim.

- **Ask which actions need a second person, one by one.** List them, and give each its own answer. Put the ones that move
  prices, reach many pilots or give access behind an approval, and let a person's own decisions go straight through.
  *Why:* an assistant's changes were drawn as all applying at once, then as all waiting for a chief. Neither was right, and
  the screens were drawn three times.
- **Look up what can be undone before you promise Undo.** `docs/operations/reversibility.md` says it for each kind of action.
  *Why:* freight rates were drawn as safe to change because they had Undo. A quote a pilot has already used can't be taken back.
- **An approval is one list and one button.** Batch what was asked for together, show every change from and to, and let the
  approver leave some out.

- **Check what the game allows before you draw a safeguard.** Look up the contract type, what it can hold and whether it takes
  collateral, and say on the first share what the site can only flag.
  *Why:* the ask was for collateral on fitted ships. The only contract that can carry them has none, so the limit had to become a
  cap on bookings.
- **After the pilot commits, show what they committed to.** Take the form away, and leave one button to start another.
  *Why:* the first boards kept the whole picker under a booking. It repeated on four screens, and doubled the length of the phone's.

## Fleets and doctrines

- **Use the site's own groups.** Roles come from the doctrine (`backend/fittings/helpers/fleet_roles.py`), and fleet types from
  the fleet. Look up the list in the code before you draw a set of cards.
  *Why:* a fleet page was drawn with three roles when doctrines have up to six.
- **Draw for pilots with many characters first.** One press signs up everyone in what they flew last time, and changing one
  character is one press more. Then check that one character isn't slowed down by it.
  *Why:* the first version asked for a ship per character, one dropdown at a time.
- **Count the columns on the largest case.** A grid of characters by ship worked for a small doctrine and ran out of room on
  an armor doctrine. A grid by role has at most six columns.
- **Show the result each fleet was run for.** When a list mixes kinds, name what each kind is for, and show that in its row and
  in the totals. Look for the number on the thing's own page first: the site may already have it.
  *Why:* mining fleets were listed with ISK destroyed and an efficiency of 0%, while the ore they mined was one page away.
- **Once it is over, drop what was there to help people join.** Who may come and what kind of fleet it is matter before a
  fleet. After it, the list needs when, who led it and how it went.
  *Why:* past fleets still carried "Open to the alliance" and "Members only" tags, and they crowded the title.
- **Put a switch on the page of the thing it changes.** When a setting swaps what a doctrine, a fit or a group is made of, the toggle sits on
  its own page and the swap happens there. Forms and fleets then follow it.
  *Why:* the first boards put the choice in the forms. "Just like a toggle on the doctrine page itself" was the whole correction.
- **Check if a default depends on the place.** We live in more than one staging, and the same doctrine fights differently in each.
  *Why:* one default for each doctrine was drawn, and Amamake needed its own.
- **What a fleet has to know goes in its top card, the ping and the in-game message.** Draw all three in the same round.
  *Why:* a setting on the form alone doesn't reach a pilot who only reads the ping.
- **Follow the format they already write in.** For reports, read recent ones, compare them with how the job is done elsewhere,
  and keep their headings. Fill in the times and numbers, and leave the story to the writer.

## From board to build

- **Draw the state after an action.** For every button that changes something, draw what the page shows next:
  the confirmation, where the selection moves, what the other party sees.
  *Why:* the boards stopped at the dialog. The build found that nothing confirmed a decision and had to invent it.
- **Draw a pop-up the second time it opens.** Show it closed halfway and opened again, opened after a send, and after a send that
  failed. It opens empty, and keeps what was picked only when the send failed.
  *Why:* the invite pop-up kept old picks after it was closed, and lost them all when a send failed.
- **Confirm every action in the same way.** Done is a toast, a failure in a form stays in the form, and a decision is a dialog. Name which
  one each button gets before the build (`docs/design/inviting-members/README.md`).
  *Why:* about 125 files wrote their own line of feedback, and a small one above the tabs was missed after a send.
- **List every action, not only the messages you can see.** For a site-wide rule about feedback, go through everything that submits, and give
  each one a verdict and its new words. Include those that say nothing.
  *Why:* a search for status lines would have missed 82 of 261 actions, which finish without a word.
- **Something that locks people out stays a pop-up.** A toast is for what has happened. Don't make a warning quieter when ignoring it costs
  pilots their access.
  *Why:* the pop-up about expired tokens was drawn as a toast with a Fix button. It was the one change sent back.
- **Try a shared part over each kind of window.** Open it above a dialog, a full-screen viewer and a phone drawer, and look.
  *Why:* the live toast was hidden behind an open fit, because native dialogs sit above everything else on the page.
- **Show what is on its way in the list it will join.** Someone invited, ordered or booked goes in the list people open to look for them,
  with how long is left.
  *Why:* waiting invites had a tab of their own, and the members page seemed to say that nothing had been sent.
- **When something leaves a list once it's seen, draw every way it can leave.** Say what counts as seen, that it stays for the whole visit,
  how to get it back, and what the page looks like when nothing else is left. Then look in the code for a timer that removes it first.
  *Why:* cancelled fleets were to go once seen. The live list already dropped them after 24 hours, so a pilot who didn't look that day never
  learned that the fleet was off.
- **Draw each page while it loads.** Show the same boxes and headings, with bars only where fetched numbers will be. Check that
  nothing moves when they arrive.
  *Why:* the Market Report's boards had no loading state. The build filled in three plain blocks, and the page jumped.
- **Look at the page again once people have put real entries in it.** Load them into the boards, and read each label, gap and filler line
  against them. Expect to remove some.
  *Why:* an agreements table was approved with long made-up terms. Real ones were one or two promises, so most of the page was row labels and
  "No promise".
- **When a page shows one of something, draw the place that shows all of them.** Do it in the same round, with who may see each row.
  *Why:* each group had its own agreements tab, and nobody could read every agreement without opening every group.
- **Run each kind of entry through every short form of it.** Write out what the tile, the row and the search result say for each kind.
  *Why:* the list had words for two of the three promises, and a promise not to warmonger showed nothing.
- **When people can group things, follow one member everywhere it shows.** Draw the group, then the member's own page, its search result, its
  old place in the list, what it had before, and how it leaves.
  *Why:* most of a coalition's questions were about the alliances in it, such as whose standing counts.
- **One rule behind every label.** When a list chip and a detail pane both say "qualified", they come from the same
  check, with the same inputs (here, where the hull is).
  *Why:* the first build's chip ignored location, so a pilot showed qualified in the list and "doesn't count" in
  the pane.
- **When a live page feels off, open its approved boards first.** The fix may already be drawn. Start from them, and change only what
  the live page has taught since.
  *Why:* four of the five faults in one filters panel weren't on its approved board.
- **Write the background and the motion into the README and the issue.** Name the file, how dark it is, what moves, and what phones and
  reduced motion get.
  *Why:* the approved boards of the fit page had a red nebula behind them. No text said so, and the build used another picture.
- **Compare the build with the boards in screenshots, state by state.** Seed invented data that reaches every state
  the boards show, take the same screenshots, and put them side by side. Do it on phones too, with every panel and dialog open.
  *Why:* type sizes, column widths and button sizes drift quietly. Side by side, the drift is obvious. An approved
  filters sheet was built with the desktop dialog, and its wrapped choices and tight rows came back as "clunk on mobile".
- **Check the gaps again when something is hidden.** A count or search box that hides itself can leave its spacing
  behind. Measure the page with it hidden as well as shown.
- **Try keyboard shortcuts after clicking every control near them.** A shortcut that stops working once a filter has
  focus is a shortcut nobody trusts.
  *Why:* J and K stopped working after a filter chip was clicked, because the handler ignored every input.
