# Idle assets

Ships and fitting items pilots own and nobody uses (issue #3880, [design](design/idle-assets/README.md)). Built so far: a pilot's own pages,
`/assets/` (Idle) and `/assets/everything/`; `/assets/corporation/`, `/assets/alliance/` and `/assets/settings/` for leaders, organizers and superusers; and Freight's
`/market/freight/exports/` for freighter pilots.

## Hidden for now

Where our ships sit is the most sensitive thing on the site. The pages have no menu entry, no tab or link anywhere, and are kept out of search
(`NOINDEX_PATH_PREFIXES`). Every page and endpoint asks the feature `idle_assets.view` first
([feature catalog](auth/feature-catalog.md)), which has no groups: only superusers get in. To let people try it, add a group to the feature in the
Django admin. Exports ask `idle_assets.export` as well, which nobody has either; no other Freight page shows its tab. The older `/account/` asset pages stay as they are.

## What a pilot sees

| | |
| --- | --- |
| Idle | A hull none of the pilot's characters flew in one of our fleets for 90 days. ESI doesn't say when a ship was last flown, or which of two Typhoons was, so this is per hull. A ship in a system we fly from isn't idle |
| Bring them to the fight | Idle capitals and doctrine ships, to the deployment their doctrine is flown at, else to the home staging. Only deployments the viewer may know about (`stagings_for`). A capital opens the jump planner, the rest the freight calculator, filled in |
| Our fitting orders need these | Items lying where we build that a draft fitting order still has to buy (`market/helpers/fitting_buy_needs.py`: swaps applied, nothing before the owner said what they have, once they copied the Multibuy, or when the order wasn't touched for 30 days), never the pilot's own order. The pilot contracts them to whoever made the order, oldest first, for 90% of the Jita price (`PAYS_PERCENT`). The site holds and moves nothing |
| Turn the rest into ISK | What is left, by place. Asset safety is a place of its own, with the 15% it costs to free |
| Everything | Every ship by place. Supercarriers and titans are only here, never on Idle |
| Worth | The hull alone, at the Jita guide price ([market-pricing.md](market-pricing.md)): assets don't say how a ship is fitted |

Corvettes, capsules and shuttles are left out of Idle.

**Keep mine to myself** (`PrivateAssets`) is for the pilot's own choice of who may see where their ships are. It leaves them out of Corporation and Alliance, totals included, and of
the list of pilots who own a ship a private fleet needs (`fleets/helpers/ship_targets.py`) and out of how many of the pilots an FC is about to invite own one.
Superusers still see it, and the page says so. The older character assets view doesn't ask it yet: CEOs and directors with
`characters.view_staff` still see every ship of their pilots there. **Settle that before `idle_assets.view` gets a group.** Checks a pilot asks for themselves, such as applying to a tribe, still read their ships.

## Who sees other pilots' assets

`scope_for(user, "corporation" | "alliance")` (`backend/idle_assets/helpers/scopes.py`) says what a person may see, on every request; without a scope every endpoint answers the
same 404 as for something that doesn't exist. Every list, total and ask is worked out inside that scope, so an id from the browser can't reach past it.

| | |
| --- | --- |
| Corporation | CEOs and directors, for the corporations they lead, while that character is still a member. Never the feature `characters.view_staff` |
| Alliance | Organizers (`AssetOrganizer`) whose main is in the alliance, and superusers. Superusers edit the list at `/assets/settings/`. It is a list, not a Discord role's group, so nobody gets in by being given a role |
| Left out, totals too | Private pilots, supercarriers and titans (superusers see both), pilots who left, ships in asset safety, and ships in the system of a deployment the viewer may not know about |
| Capitals | By place, with how many haven't flown for 90 days |
| Doctrine ships | Idle doctrine hulls away from every staging the viewer knows |
| Items | What draft fitting orders still need and pilots have where we build, never for the pilot's own order |

## Asking pilots

`POST /api/idle-assets/{scope}/asks` looks every pilot, kind and place up in what the sender may see (`backend/idle_assets/helpers/asks.py`). A pilot is asked about the same pile once in 30
days, three times a week at most by everyone together, and one person can ask 60 a day. While the pages are hidden, pilots who can't open them get no message.

The message goes out as `assets.ship_ask` or `assets.item_ask` (`notify_user`, so a pilot can turn it off). It names the ship but never where it is, or which staging
it should go to: Discord isn't ours. A note that names either is refused. The page tells the pilot both. **I'll move it** and **Keep it there** answer in Discord; **I'll sell it** opens the page. The sender
sees the answer next to the pilot's name.

## Freight Exports

A freighter pilot buys ships nobody flies at an NPC station, to sell in Jita. The site holds and moves nothing: every sale is an item exchange the pilot makes in game.

| | |
| --- | --- |
| Who | `is_hauler` (`backend/idle_assets/helpers/exports.py`): both features, and a main in the alliance. Asked on every request, and of an offer's hauler whenever a pilot sees or accepts it, so losing the role ends their offers too |
| Station totals | Idle ships with a Jita price. Never private pilots, the hauler's own ships, capitals (freighters too), doctrine hulls, asset safety, structures, or a system with a staging or deployment, known to the hauler or not. Five pilots or more; pilots in fives and the rest to two figures, all rounded down |
| Offer | 50 to 100% of Jita and a budget, for 10 days. Three open and three a day for each hauler, one a station; a pilot gets two a week from everyone. One whose budget can't pay for any of a pilot's ships neither reaches nor shows to them. The message (`assets.export_offer`) never names the place |
| Yes | Once, with the kinds the pilot ticks. The server looks up the ships, the price, the budget and the offer again, under a lock. The hauler then sees the pilot and what they ticked, nothing else. One contract for each character. The price is fixed then and shown on the contract; nothing binds the pilot before they make it in game |
| Contract ready | `backend/idle_assets/helpers/export_contracts.py` reads it from the contracts we mirror: from that character to the buyer, those hulls and nothing asked in return, at that station and price. Nobody can set it. A yes without a contract ends after two weeks, or when the hauler loses the role. Ships bought are not offered again until the seller's assets were read since |
| Stop buying | Nobody else can say yes. Pilots who did can still send their contract |

A contract can be made from anywhere: the client asks which station the items are in. The buyer's contracts are read every 15 minutes while someone who said yes
may send one (`Audiences.export_buyers` in `backend/eveonline/character_sync.py`).

## Kept out of analytics and error reports

`AssetsRoot.astro` and the dialogs carry `ph-no-capture`, so PostHog records no click there; `analytics_redact.js` takes `pilot=` out of every address.
`scrub_whereabouts` (`backend/app/monitoring.py`) drops local variables and the request body from errors under `/api/idle-assets` or in `idle_assets`.

## The record

`AssetsRecord` keeps who opened the names behind a list, who asked how many pilots about what, and who added or removed an organizer, who made an export offer and who opened the names of its sellers. It never says which pilot
has a ship where. Only superusers can read it, in the Django admin.

## How it works

- Analytics (`frontend/app/public/js/analytics_redact.js`) records no clicks on these pages, and drops the pilot, ship and system from the jump
  planner's and freight calculator's addresses.
- `backend/idle_assets/helpers/` has the ships with when they were last flown and the doctrine hulls (`ships.py`), the places, the items, and what a
  pilot's pages show (`mine.py`) or other people see (`others.py`). There is one file per endpoint under `/api/idle-assets`. Answers are worked out per request from the signed-in user
  and never cached.
- The asset sync (`eveonline/helpers/characters/assets.py`) keeps four more things per ship: `root_location_id`, the station or structure it lies in;
  `in_asset_safety`; `quantity`, because packaged ships stack; and `here_since`, when the site first saw it there. ESI has no such date, so it starts with the first
  sync after this shipped. No extra ESI calls.
- `CharacterStock`, the build planner's materials, now also keeps items that open fitting orders need. It covers the systems we build in only.
- Packaged ships inside a station container aren't read (`non_ship_location`), so no page here shows them.
- A structure nobody of ours can read has no name. The page calls it "A structure we can't read".

Tests: `backend/idle_assets/tests/`, `frontend/app/testing/e2e/specs/idle_assets.e2e.mjs` (seeded by `_idle_assets.py`).
