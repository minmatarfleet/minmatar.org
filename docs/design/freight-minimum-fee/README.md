# Freight minimum fee: what changed, and what it builds on

Status: approved design, not built yet ([#3833](https://github.com/minmatarfleet/minmatar.org/issues/3833)). The screens are
the images in this folder, taken from the real calculator with a prototype change.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| The box's title | A longer sentence, then "You're paying for a 50,000 m³ minimum" | "Paying the 50,000 m³ minimum" | The longer ones wrapped at 1440, where the text has 270px |
| Savings labels | "Saved vs PushX" | "Cheaper than PushX" | A pilot reads it without working it out |
| Savings amounts | In full on desktop (365,000,000), short on phones | Short everywhere (365M) | The full amount pushed Black Frog's onto a second line, in production too |

## Structure

- The box is joined to the Volume field, because that is the number the pilot can change. It isn't in the summary, where
  production has its grey line.
- Line one says what they pay for. Line two says how much more they can add for the same fee.
- It takes the place of the "Maximum of" hint, so the field never has two notes.
- The summary names the fee ("Minimum fee, 50,000 m³") in place of "Cargo size", with no line under it.
- At the minimum or above, the page is as it was.
- The phone has the same parts in the same order. The field is full width there, so the box is too.

## Style

| Element | Look |
| --- | --- |
| Box | 1px `--fleet-yellow` border, filled with `--fleet-yellow` at `--tint-soft`. The field's border turns the same colour |
| Text | `--highlight` at `--step--1` on both lines, the first at weight 600. It starts on the input text's left edge (`--space-s-m`) |
| Savings lines | One line each, never wrapping, icon and text on one centre line, `--space-2xs` between label and amount |

## What it builds on

- `freight/FreightVolumeField` holds the box, and
  `frontend/app/src/pages/partials/freight_quote_component.astro` sends it with each quote. The partial swaps the whole
  field when a route is full loads only, so the box is needed in both places.
- `freight/FreightQuoteResult` has the summary row and the savings lines.
- The threshold is `breakdown.min_fee / isk_per_m3`, rounded up. See `docs/freight/pricing.md`.
