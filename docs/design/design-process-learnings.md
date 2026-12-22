# Design process learnings

These are lessons from reviews on the design canvas. Each one is a correction a reviewer made more than
once, or a habit that saved a round of comments. Add to this list after each design round, and never record who said
what.

Each entry says what we do and, in a line under it, why.

## Before you share a board

Run this list on every board, at desktop and 390px. Each line is something a reviewer had to ask for more than once,
or that cost a whole redraw.

1. **Purpose:** can you say in one sentence what the pilot came to do, and did the person asking agree to it?
2. **Answer first:** does the page give the answer, or the material to work it out? Count the inputs, options and
   numbers, and remove each one the pilot doesn't need to act.
3. **Half the words:** cut subtext, tags, badges, captions and headings that repeat the content. "Busy" means fewer
   elements, not smaller ones.
4. **One primary action.** Admin and secondary actions are quiet links at the bottom that open a modal. Caveats and
   "how we work this out" go in a modal too.
5. **Every number changes a decision.** Give it its context ("12 of 48 seats"), or remove it.
6. **Their words:** the live page's names and the pilots' names for things, not new ones.
7. **Tables:** the row holds what decides, the breakdown holds the rest, and labels in a column share one width.
8. **Real EVE art:** the right in-game icon for each ship class, role and item. Logos instead of names, Minmatar Fleet
   first, and never full names mixed with tickers.
9. **Colours:** blue is friendly and red is hostile, never green for our side. No decorative bars or gradient headers.
10. **Extremes drawn:** nothing, a normal amount, a very large amount, and the limit reached.
11. **What it replaces:** name the live pages, and where each of their actions goes.

## How we run a design round

- **Agree the purpose before drawing.** Write one sentence, "a pilot comes here to…", from what the person has said
  or written about it (a post, a meeting, a ticket), and check it with them first.
  *Why:* the LP store was drawn around selling LP to us. Its purpose was helping pilots of any militia convert their
  own, so the whole flow was drawn again.
- **Agree which flows to draw.** When asked to find what needs work, show the ranked list and the evidence, then draw
  the ones the person picks.
  *Why:* three flows were drawn in full, desktop and phone, and one was cut before it got a comment.
- **Finished-looking boards first, build after sign-off.** Draw every state on the canvas as it would look in
  production, next to a screenshot of production today. Take comments, and start the code only once the boards are
  signed off.
  *Why:* fixing a board takes minutes. Rebuilding a partial, its endpoint and its tests after a review takes a day.
- **Use the product's own parts.** Use the real fonts (Norwester headings, Montserrat body), the real tokens, real
  portraits and ship renders, and the components the site already has. Never use a generic design system.
  *Why:* reviewers judge what they see. Placeholder art and foreign styles start debates that don't apply to the
  real page.
- **Render and measure each board before sharing it.** Size every board to its content. Check that nothing wraps,
  truncates or leaves an empty column.
  *Why:* empty space and clipped text cost a comment each and hide the real feedback.
- **Draw every tab and state as its own board.** Clicking through a tab works in play mode, but a reviewer
  scanning the canvas needs to see each one.
  *Why:* a tab nobody drew gets no review, and it is usually the one that was wrong.
- **Name the live pages a design replaces.** List what each one does today and where it goes in the new design, or say
  that the page stays as it is.
  *Why:* the character roles grid was drawn on the tab that holds ESI access, set main and remove, without any of
  them, and the reviewer had to ask what happened to those.
- **Update boards in place.** Never fork a v2.
  *Why:* comments are anchored to boards, and a second copy splits the discussion.
- **Answer each comment in its thread.** Leave the thread open when the answer contains a question, a judgment
  call or a warning. Resolve it only when the fix is exactly what was asked.

- **Put the screens in the issue.** Once a design is signed off, commit the screens to `docs/design/<name>/` and show
  them as images in the GitHub issue, with the decisions, the assumptions still to check, and what is out of scope.
  Use at most five images, putting phone screens side by side in one.
  *Why:* whoever builds it may not be able to open the canvas. A sixth image has shown up as raw text, so look at the
  issue once it is open.

## Answers, not tools

- **Do the work for the pilot.** Ask only for what we can't know, then give one answer and the steps to act on it.
  The LP store asks for a militia and an amount of LP, then says what you make, what you need and three steps.
  *Why:* the version with an ISK field, a list of alternatives and a separate how-to page "made me think far too
  much".
- **Split simple from complete.** When some pilots want the answer and others want everything, use two tabs, Basic and
  Advanced. Basic makes the choices, and the safe one is the default. Advanced shows everything.
- **Don't hand a hard choice back.** When the simple view needs a decision, such as splitting a large amount over
  several items, make it automatically and explain it in the `?` modal. Choosing belongs in Advanced.
- **Say what it costs up front.** Next to the result, show what the pilot needs to start, in plain words ("ISK
  required", not "Pay first").

## Layout

- **Start from the live table.** When redrawing a table pilots already use, keep its columns, names and labels, and
  list each one you change with a reason.
  *Why:* a redraw renamed Depth and dropped LP per week. The feedback came back in the live table's terms, and both
  were restored.
- **Keep the row for what decides.** Three numbers at most. Amounts, quantities and costs go in the breakdown that
  opens on click.
- **Labels in a column are all one width.** Thin, Steady and Deep line up whatever their length.
- **Use tabs, not a page that scrolls forever.** A review pane that grew past one screen became Qualifications /
  Background / History tabs.
  *Why:* chiefs read one question at a time ("do they qualify?", "who are they?", "have we seen them before?").
- **Hide a tab that would be empty.** With no earlier decisions, there is no History tab, not one that says "none".
- **Keep the same layout for the same job.** Members uses the same queue-and-review layout as Requests, with
  different filters, header buttons and tab names.
  *Why:* a chief learns one screen. Two layouts for "look at a pilot and act" doubled what they had to learn.
- **Keep the list in view while the detail scrolls.** The queue is sticky so the next pilot is one click away.

## Content

- **Drop a number nobody acts on.** "Share of weekly sales" was correct and helped no one. If a limit matters, apply it
  and show the result.
- **Use the in-game icon.** Take ship class and role icons from the current EVE set (the npm package
  `@eve-online-tools/eve-ship-tree`), and check each is the right class.
  *Why:* a FAX drawn with the armor icon, and a carrier with the supercarrier's, were noticed at once.
- **Draw the large case and the limit.** Show what happens with fifty times the usual amount, and when there is nothing
  left to suggest.
  *Why:* the first question on a finished-looking board was what it does with a lot of LP. It left most of it unused.
- **Show each fact once.** When a count appeared in a heading and again in a summary line, the reviewer asked for
  one to go.
- **Put one fact on each line.** "Corp · tenure · applied date · waiting" on one line was "too much in one little
  line". Keep the line that drives the decision (how long they've waited) and move the rest to hover text.
- **Show the evidence, not just the verdict.** "Has a dread" became an expandable list of every capital on every
  character, with its location and whether it counts. One required skill became a table of every skill with each
  character's level.
- **Show the whole account.** List every character on the account, including the ones that didn't apply.
- **Use binary status words.** The queue reads Qualified (green) or Unqualified (warning), with no softer
  in-between labels like "needs a look".
- **Fit the content to the stage.** A request shows the trial summary and background. A member shows Activity
  (inside the group and across the alliance) instead, because their trial no longer matters.
- **Choose the window that matches how chiefs think.** Comparisons use the last 90 days, against the pilot's own
  corp.
- **Name things the way chiefs talk.** "Decided" became "Audit log", the first member tab became "Capabilities", and
  decline reasons use the chiefs' own words ("Needs more alliance activity", "Still on trial").
- **Prefill text, but let the chief edit it.** A chief sets the welcome note once in Settings, and each approval
  starts from it.

## Colour

- **Orange is reserved for colour-blind mode.** Show a shortfall (a skill one level short) in faded text with
  "· short", not in a new warning colour.
- **Keep to the site's colours.** Green means yes, fleet-red means a destructive action, and the fleet-yellow chip
  means a warning. Buttons are solid fills, and transparent is the only quiet variant.

## Messages to pilots

- **Every decision tells the pilot.** Approving or declining sends a Discord DM. It is on by default because a pilot
  who applied is waiting for the answer, and pilots can turn it off in their notification settings.
- **A decline names a reason and a date.** The pilot sees why, the chief's message, and the date they can apply
  again. The Apply button shows the same date until it passes.

## From board to build

- **Draw the state after an action.** For every button that changes something, draw what the page shows next:
  the confirmation, where the selection moves, what the other party sees.
  *Why:* the boards stopped at the dialog. The build found that nothing confirmed a decision and had to invent it.
- **One rule behind every label.** When a list chip and a detail pane both say "qualified", they come from the same
  check, with the same inputs (here, where the hull is).
  *Why:* the first build's chip ignored location, so a pilot showed qualified in the list and "doesn't count" in
  the pane.
- **Compare the build with the boards in screenshots, state by state.** Seed invented data that reaches every state
  the boards show, take the same screenshots, and put them side by side.
  *Why:* type sizes, column widths and button sizes drift quietly. Side by side, the drift is obvious.
- **Try keyboard shortcuts after clicking every control near them.** A shortcut that stops working once a filter has
  focus is a shortcut nobody trusts.
  *Why:* J and K stopped working after a filter chip was clicked, because the handler ignored every input.
