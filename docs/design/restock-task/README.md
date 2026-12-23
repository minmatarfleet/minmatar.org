# Restock task

Status: approved design (Dec 23, 2026). How it works is in [fittings.md](../../fittings.md#restocking-deployed-ships); the
screens are the images here, taken from the built component. The pilots are made up.

The first version said "Restock 9 ships" over one long paragraph of items, and a pilot couldn't tell what to do. The row
now says what to bring. Opened, it has two steps: what to buy, and which ship gets what.

- **Row:** "Refill 5 of your ships in Assah", then "They are running low. Bring 375 Nanite Repair Paste and 18 Einherji I."
- **1. Buy these:** the total per item, with "Copy for multibuy".
- **2. Take them to Assah and load each ship:** ship, pilot, item, what is left in the ship, and what to add. Ships of one
  hull and pilot that need the same share a line.
- **Foot:** the task closes by itself, and when the hangars were last read.
- **Phone:** each ship is a stacked row, with "Add 225" and "25 of 250 left" on the right.

![The opened task on desktop](desktop.webp)

![The opened task on a phone](phone.webp)

![A ship with an empty slot, on a phone](empty-slot.webp)
