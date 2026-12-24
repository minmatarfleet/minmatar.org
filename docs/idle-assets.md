# Idle assets

Ships and fitting items pilots own and nobody uses (issue #3880, [design](design/idle-assets/README.md)). Built so far: a pilot's own pages,
`/assets/` (Idle) and `/assets/everything/`. What organizers, CEOs and directors see, and Freight Exports, come in later pull requests.

## Hidden for now

Where our ships sit is the most sensitive thing on the site. The pages have no menu entry, no tab or link anywhere, and are kept out of search
(`NOINDEX_PATH_PREFIXES`). Every page and endpoint asks the feature `idle_assets.view` first
([feature catalog](auth/feature-catalog.md)), which has no groups: only superusers get in. To let people try it, add a group to the feature in the
Django admin. The older `/account/` asset pages stay as they are.

## What a pilot sees

| | |
| --- | --- |
| Idle | A hull none of the pilot's characters flew in one of our fleets for 90 days. ESI doesn't say when a ship was last flown, or which of two Typhoons was, so this is per hull. A ship in a system we fly from isn't idle |
| Bring them to the fight | Idle capitals and doctrine ships, to the deployment their doctrine is flown at, else to the home staging. Only deployments the viewer may know about (`stagings_for`). A capital opens the jump planner, the rest the freight calculator, filled in |
| Our fitting orders need these | Items lying where we build that an open fitting order still has to buy, never the pilot's own order. The pilot contracts them to whoever made the order, oldest first, for 90% of the Jita price (`PAYS_PERCENT`). The site holds and moves nothing |
| Turn the rest into ISK | What is left, by place. Asset safety is a place of its own, with the 15% it costs to free |
| Everything | Every ship by place. Supercarriers and titans are only here, never on Idle |
| Worth | The hull alone, at the Jita guide price ([market-pricing.md](market-pricing.md)): assets don't say how a ship is fitted |

Corvettes, capsules and shuttles are left out of Idle.

**Keep mine to myself** (`PrivateAssets`) leaves a pilot out of everything other people see, totals included. Superusers still see it, and the page
says so.

## How it works

- `backend/idle_assets/`: `helpers/ships.py` (ships, last flown, doctrine hulls), `helpers/places.py`, `helpers/items.py`, `helpers/mine.py` (what a
  pilot's pages show) and one file per endpoint under `/api/idle-assets`. Answers are worked out per request from the signed-in user and never cached.
- The asset sync (`eveonline/helpers/characters/assets.py`) keeps three more things per ship: `root_location_id`, the station or structure it lies in
  even inside a container; `in_asset_safety`; and `here_since`, when the site first saw it there. ESI has no such date, so it starts with the first
  sync after this shipped. No extra ESI calls.
- `CharacterStock`, the build planner's materials, now also keeps items that open fitting orders need. It covers the systems we build in only.
- A structure nobody of ours can read has no name. The page calls it "A structure we can't read".

Tests: `backend/idle_assets/tests/`, `frontend/app/testing/e2e/specs/idle_assets.e2e.mjs` (seeded by `_idle_assets.py`).
