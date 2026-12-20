# Design process learnings

These are lessons from wireframe reviews on the design canvas. Each one is a correction a reviewer made more than
once, or a habit that saved a round of comments. Add to this list after each design round, and never record who said
what.

Each entry says what we do and, in a line under it, why.

## How we run a design round

- **Wireframes first, build after sign-off.** Draw every state on the canvas, take comments, and start the code only
  once the boards are signed off.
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
- **Update boards in place.** Never fork a v2.
  *Why:* comments are anchored to boards, and a second copy splits the discussion.
- **Answer each comment in its thread.** Leave the thread open when the answer contains a question, a judgment
  call or a warning. Resolve it only when the fix is exactly what was asked.

## Layout

- **Use tabs, not a page that scrolls forever.** A review pane that grew past one screen became Qualifications /
  Background / History tabs.
  *Why:* chiefs read one question at a time ("do they qualify?", "who are they?", "have we seen them before?").
- **Hide a tab that would be empty.** With no earlier decisions, there is no History tab, not one that says "none".
- **Keep the same layout for the same job.** Members uses the same queue-and-review layout as Requests, with
  different filters, header buttons and tab names.
  *Why:* a chief learns one screen. Two layouts for "look at a pilot and act" doubled what they had to learn.
- **Keep the list in view while the detail scrolls.** The queue is sticky so the next pilot is one click away.

## Content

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
