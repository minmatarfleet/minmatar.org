# Fitting detail view: what changed, and how it is built up

Status: built ([#4062](https://github.com/minmatarfleet/minmatar.org/issues/4062)). The screens are the images in this
folder: `desktop.webp`, `phones.webp`, `cases.webp` (many slots, drones, capitals, signed out, wide screens, the edit page) and
`today.webp`. Sizes are measured on the boards, in pixels: use the nearest token, not the number. Pilots, prices, stock, SRP and
skill points are made up, and so is the Azariel fit.

Since then the line with the price, the stock and SRP was removed from the page and the viewer, at BearThatCares' request.

It replaces the detail page designed in [fittings-page](../fittings-page/README.md) and the separate 3D page for very wide screens.
The list and the way in stay as they are, and so does the History tab from [fitting-history](../fitting-history/README.md).

The newer version is built, and wins where they differ: [fitting-viewer](../fitting-viewer/README.md).

## Redrawn on 2026-12-30

Reviewed on the live site, the ring looked "ugly on desktop". The approved redraw is
[Fit ring on desktop](https://claude.ai/artifact/FcNVPcRAHZsZyXXBnsc1yV). Where it differs from the rest of this page, it wins:

- **Each slot is a piece cut from the ring,** and its icon tilts with it. Square boxes on a circle looked crooked.
- **Every rack is centred on its own side,** so the ring is symmetrical, and reads left to right or top to bottom.
- **Nothing is in the ring's corners.** PG and CPU are two bars under it, grey, and red only when over.
- **No Visual / EFT switch.** It looked like a second set of tabs. The EFT text is a closed row under Cargo hold.
- **Drones are a closed row** with their icons and counts, instead of icons inside the ring.

## What changed between the first boards and the approved ones

| Part | Today | First boards | Approved | Why |
| --- | --- | --- | --- | --- |
| Modules | A list by slot | Several layouts, one of them a ring | A ring around the ship, as in the game, or the EFT text | Pilots already know the ring |
| CPU and power grid | Two bars in a panel, no numbers | Numbers inside the ring | Two bars on the ring, used / total at its lower right corner | It has to say how much is in use, and nothing may cover the ship |
| Description | All of it, above the tabs | All of it, in Overview | The first paragraph, then Read more on its own line | The long ones push everything else down |
| Drones | Rows in the list | Large icons with counts | Four small round icons on the ring, or three and "+4" | Too busy, and some fits have ten kinds |
| Does it fit me | A panel beside the list | A panel, then a line on Overview | Skill plan, with one red line under the ring when it is over | All of it is about one pilot, so it lives in one tab |
| Skill plan | Minimum and Optimal tabs | The same | Skills to train, a dropdown (Ready to fly, Fully trained), a Total row, then the swaps | "Minimum" doesn't say for what |
| Text | | Too many sizes, weights and colors | One heading size, one reading size, one small size | Nothing stood out |

## Structure

- **Header:** title and share, Copy fit on the right, then the price with the stock beside it in small grey.
- **Tabs:** Overview (description, Used for, Who flies it), Skill plan, History. The ring stays on the right while tabs change.
- **When it is over for the pilot:** the CPU bar and its number turn red, the modules to swap get a gold outline, a line under the ring
  says by how much and links to the swaps, and Copy with swaps becomes the red button. The ring still shows the fit as it is.
- **Skill plan:** pilot, Skills to train with its dropdown and Copy skill plan, the skills, Total, then Swap 2 modules to fit. Signed out
  it is every skill at V, and the total is in skill points.
- **Under the ring:** Cargo hold, pods and refits as closed rows with a count.
- **Module names:** on point or keyboard focus. In EFT they are all written out.
- **Phone:** title, price and the Visual / EFT switch, ring, closed rows, tabs. Copy sits in the bottom bar. A tap on the ring picks the
  nearest module and opens a drawer with its name, slot, CPU and power grid, and arrows to the next one. "See swaps" scrolls to them.
- **Very wide screens:** the same page with a larger ring.
- **Edit page:** one line under Description says that Markdown works. It already does.

## The ring

- Slots start where the game has them: high at the top, mid on the right, low at the bottom, rigs on the left.
- **They never overlap.** Measure the space between neighbours by the larger of their horizontal and vertical distance, because the
  icons are squares on a circle: spacing by angle overlaps at 45 degrees. The icon shrinks until every group fits.
- Icon size: 50 on desktop, 42 in the viewer, 64 on very wide screens, 38 on a phone. The most any ship has is 25 slots (the
  Azariel), which is 27 on a phone. Our fullest fit has 24.
- Subsystems sit on the left with the rigs.
- Power grid is the upper bar and CPU the lower one, and the numbers are in the same order. Each bar has the game's icon at its end: a
  Power Diagnostic System and a Co-Processor.
- Capitals show power grid in thousands: "2,850k / 3,000k".

## Style

| Element | Look |
| --- | --- |
| Title | 48, phone 34, heading font |
| Headings | 24, phone 22, heading font, white |
| Reading text | 16, white |
| Beside it (stock, "for Damage Control II", column names) | 14, grey |
| Bold | Only the price, buttons, new module names, CPU and power grid in use, the total, and the red line |
| Gold | Only small accents: the open switch, carets, outlines |
| CPU bar | `#46908d`, with its label in `#6fbdb9` |
| Power grid bar | `#cc6a30`, with its label in `#e8955c` |
| Over | `#fd2d2d` for the bar, `#ff7a62` for text |
| Description | At most 680 wide |

The game's own bar colors are `#2a504f` and `#541208`. On our black the red one had a contrast of about 2 to 1 and looked like "over".

## What the site has to build on, and what it lacks

- **`FittingDetails` is used by the page and the viewer** (`FittingView`), so one change covers both. Doctrines, fleets and the role
  guides open the same viewer.
- **Used and total are already sent:** `cpu_used`, `cpu_output`, `power_used` and `power_output` in the fitting check, for the pilot or
  for every skill at V. So are the swaps, the fit with swaps, and the training days.
- **CPU and power grid of one module,** for the phone drawer, are not in the response yet.
- **`/ships/fittings/render/`** goes: `FittingLink` and the fit's page send windows over 1820px there. Keep the address and redirect it.
- **The ship** is a cut-out picture on the boards. The 3D model of today's wide page needs a graphics card and has no phone version.
- **The stock line** folds contracts and market orders at one place into one price. The Buy panel also lists the deployment, for members.
- **Minimum and Optimal** are named in `fitting_view.*` and `training.*`, and are used on Training and Fleet Roles as well.
- **Tests that look for today's page:** `frontend/app/testing/e2e/specs/opened_fit.e2e.mjs`, `fittings_page.e2e.mjs` and
  `structure_fittings.e2e.mjs`, and the `FittingViewLink` stories.

## Not drawn

- Structure fits (they have a service rack and no pilot), an empty description, and a fit the check can't read.
- Color-blind mode, where the site's red becomes an orange close to the power grid bar.
- The viewer's share and Open full page icons, and Edit at the foot of the page. Keep all three.
