# Moving ships by capital

Freight › Ships (`/market/freight/ships/`, #3883) moves pilots' doctrine ships between staging and a freight location
in another pilot's carrier, dreadnought or force auxiliary, fitted and with their ammo. Approved screens:
[design/ship-hauling](../design/ship-hauling/README.md).

Code: `backend/freight/ships/` (`rules.py` what can move, limits and places; `service.py` every change; `follow.py`
matching EVE contracts; `messages.py`, `tickets.py`; `state.py` and `overview.py` what the pages read), endpoints in
`backend/freight/endpoints/ships/`, tests in `backend/freight/tests_ship_hauling.py`. Pages:
`src/pages/partials/freight_ships_component.astro` and `freight_ship_haulers_component.astro`.

## A haul

1. **Book.** The pilot picks doctrine ships from their own assets, then a run with room. One booking per character, since each character sends its own contract.
2. **Send.** The page gives every field of a private item exchange: to the hauler, 0 ISK, 3 days. Each ship and the description are named `{Character} - {Destination}`. The last day to send is the day before the capital leaves; a booking not sent by then ends once the site has read the hauler's contracts again, and its room is free.
3. **Check.** The booking is matched to the pilot's contract and its items are read. A wrong ship, a price, a request for items, another location, cargo other than ammo, modules, boosters, drones, fighters and subsystems, or contents that go over the hauler's limit show "Don't accept" with the reason. "Ask … to send it again" messages the pilot.
4. **Move.** The hauler accepts in EVE, and presses "I'm in Huola" there. Bookings that aren't on board end after the next contracts read, since one may have just been accepted.
5. **Hand back.** The page lists the contracts to send back, asking the fee. When the pilot accepts, the haul is delivered. A contract that asks for more than the fee tells the hauler, not the pilot; ships handed back at the origin end the haul without a delivery.

Pilots and haulers see the day a run leaves, never a time or a jump route. Late, or anything wrong, "Get help" opens a
help ticket with the haul filled in.

## Limits

All in Freight settings › Ship haulers, logged in the change log:

| Setting | Starts at |
| --- | --- |
| New hauler can carry (each hauler can have their own) | 2B |
| Most on the way at once, all haulers | 10B |
| Fee | 50 ISK/m³, assembled |
| Deliver within | 3 days of leaving |

A booking counts from the moment it is made until it is delivered. A ship's value is its dearest doctrine fit at Jita
prices, because assets give the hull alone. Every change that spends room locks the `FreightSettings` row, so two
bookings can't take the same room, and a hauler can't have two live runs. Once a contract is read, the larger of its contents and
the booked value counts. A hauler's first offer waits for a freight manager.

Places are active freight locations outside high security space; every route starts or ends at staging.

A haul no contract will finish (the capital died, the ships went back another way) holds its room until a freight manager
presses "End haul" under the hauler in the settings.

## Contracts

A contract is matched by its two characters, its date and the exact ships in it, for every booking before anything
looser, so two bookings can't swap contracts; then by its description. Only a contract whose items were read moves a
booking on. A booking ended while the hauler already had the ships comes back for four days.

`freight.tasks.follow_ship_hauls` runs every 10 minutes: it matches contracts, ends unsent bookings, finishes runs, asks
for haulers and tells waiting pilots. It reads contracts character sync stored and makes no ESI calls. Characters in a
live haul are in the `ship_haulers` audience ([character sync](../architecture/character-sync.md)), read every 15 minutes.

## Who can see it

While the tab is in testing, `freight.ships` is open to the characters added to it
([added characters](../auth/authorization.md#added-characters)). Freight managers add them on Freight settings, **Ships** tab,
under "Who can see Ships": search by name, as on a campaign's roles, and it saves at once.

- One character lets its pilot in on all their characters. A character that isn't on the site yet gets in once it signs in.
- The cross takes a character off. Leaving the alliance doesn't: remove them by hand.

A pilot taken out keeps seeing ships they have on the way. Asking for haulers goes by direct message to testers with a
capital; once everyone can see Ships it goes to the capitals channel, at most once a day for each route.

## Before opening it to everyone

- Flag the capitals channel "receive ship haul requests" in the admin (Discord › Channels).
- Decide who pays when a capital dies. Until then the page says it isn't decided, before pilots book.
- Agree the fee: 50 ISK/m³ is a placeholder.
- Open it in the Django admin: Pilot features, `freight.ships`, add the Alliance affiliation. No release is needed.
