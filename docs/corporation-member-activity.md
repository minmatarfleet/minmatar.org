# Corporation member activity: PvP, mining and buyback

A corporation's Members tab (CEO, directors and whoever may see the roster) judges who is active. A PvP corporation looks at fleets, kills and voice; a non-PvP one, like Minmatar Extraction Company (M-EXC), looks at mining and buyback contracts (#3266).

Ticked rows can be promoted, put on leave or taken off leave together from the page's bottom bar (`CorporationMemberBulkActions`, #3000). The website sends them 50 at a time. Each button shows only to viewers `members/access` allows, is dimmed when it fits nobody ticked, asks first and names who changes, and the answer says how many are queued and why each other member isn't; see `backend/alliance/README.md`.

## The setting

`EveCorporation.activity_focus` picks what the tab measures: `pvp` (the default, unchanged), `mining` or `both`. M-EXC starts on `mining` (data migration). The CEO and directors change it with `PUT /api/eveonline/corporations/corporations/{id}/activity_focus` (`can_edit_corporation_settings`); `GET .../members/access` returns it as `activity_focus`.

## Who sees the figures

They are per-pilot ISK and ore, so only the CEO, directors and superusers get them (`can_view_member_economics`); `GET .../members/access` says so as `can_view_economics`. Recruiters and the People and Tech teams see the Members tab with these fields `null` (`mining_scope` stays: it is about the token), and `members/top?metric=mined|buyback` ranks them by fleets instead.

## The figures

All per person: alts fold together and every character carries its person's values, like the fleet figures. Totals cover the last 90 days; the weekly series are 13 weeks, oldest first, like `weekly_fleets`. Only the characters in this corporation count.

| Field | From |
| --- | --- |
| `mined_m3_90d`, `weekly_mined_m3`, `mining_days_90d`, `last_mined_at` | the personal mining ledger (`EveCharacterMiningEntry`). m³ = units × the raw ore's volume; `Compressed X` counts as units × `X`'s volume |
| `mining_scope` | false when no character has a working token with `esi-industry.read_character_mining.v1`: show "No mining access", not zero |
| `mining_fleets_90d`, `last_mining_fleet_at` | fleets with `track_mining` |
| `buyback_contracts_90d`, `buyback_isk_90d`, `buyback_m3_90d`, `weekly_buyback_isk`, `last_buyback_at` | finished item-exchange contracts to M-EXC (`BuybackContract.objects.finished()`) issued by one of the person's characters: ISK is what M-EXC paid (`price`), m³ the asteroid-category `in_contract` ledger lines, read by `counterparty_id` (the issuer) |
| `last_active_at` | the latest of the last fleet, mining day and buyback contract |

They are computed with the rest of the corporation's stats (`stats_cache.compute_corporation_stats`, keys `mining_facts` and `buyback_facts`) and read from the cache; a cache stored before these keys existed returns the fields as `null` (not computed yet, not zero). `GET .../members/top?metric=mined|buyback` ranks by m³ mined or buyback ISK, for activity rewards.

Code: `eveonline/helpers/corporations/mining_activity.py`, `buyback/helpers/member_activity.py`, `eveonline/endpoints/corporations/get_corp_member_details.py`.

## Minmatar standing

Each character's and corporation's standing toward the Minmatar Republic is stored as `minmatar_standing` (#3191): characters by the 24-hour `standings` character-sync section (`esi-characters.read_standings.v1`, in Basic since November 2026, so it fills in as pilots log in again), corporations by `update_corporation` with a director's `esi-corporations.read_standings.v1`. No faction row in ESI's list means 0.

The Members tab shows it per character in the opened row (red below 0, yellow at 0, green above; "—" until it was read) and lists people with any character below 0 under **Needs attention › Negative standing**, lowest first.

## On the website

The CEO and directors pick the view under the corporation page's **Settings › Members view** (PvP, Mining or Both; `corporation_activity_focus_component`). The page passes the focus to the Members table partial (`focus=` on `corporation_members_table_component`), which picks its columns with `member_columns()` (`helpers/corporations/detail.ts`):

| Focus | Columns after the pilot | Also sorts by |
| --- | --- | --- |
| PvP | Fleets with 13 weekly bars, Kills, Last fleet | Voice, Name, Status, Time in corp, Timezone |
| Mining | Mined (m³) with 13 weekly bars, Buyback (ISK, contracts under it), Last mined | Voice, Name, Status, Time in corp, Timezone, Mining fleets |
| Both | as PvP | the PvP ones, Mined, Buyback, Last mined, Last active |

- **The middle column follows the sort**: sorted by voice it shows voice, by status the status. On phones a row has room for one number, the sorted one.
- **A line under the name** only says what is notable: trial bar met, log in with EVE again, no site account, no EVE login, on trial, on leave.
- **Needs attention** lists pilots by problem (`member_attention_groups()`): Trial bar met, Not linked, Log in with EVE again, Negative standing and, for Mining and Both, No mining access. A pilot with two problems is in both groups.
- **An opened pilot** (`MemberDetail`) shows how they compare with the alliance's active pilots, their characters, ships, history and kills. Every figure on the tab covers 90 days (`compare_user_90d()`); the pilot's own Trial tab keeps comparing 30 days.

- **Who gets which view.** Only viewers who may see the figures (`can_view_economics`: CEO, directors, superusers) get the Mining or Both view; recruiters and People/Tech viewers get PvP, because the API sends them `null` (`member_view_focus()`).
- **null is "—", never 0.** Before the first stats refresh after deploy, or for a person whose characters have no figure, the cells read "—" and the person sorts last.
- **Flying and Quiet follow the view.** PvP: 3+ fleets / no fleets in 90 days. Mining: 3+ mining days or mining fleets / no mining day and no mining fleet. Both: flying by either, quiet only when idle at both. A person with unknown (`null`) mining figures is neither. The pilot MCP's `corp_activity_review` applies the same rule to corporations the health review doesn't cover (`backend/agent_access/corp_activity.py`): change both together.
- **CSV export** (`pages/api/corporations/members.csv.ts`) takes the same `focus=`; Mining and Both add mined m³, mining days, mining fleets, last mined, buyback ISK and contracts, last buyback and No mining access (empty cells for `null`).
- **A failed save shows in the form.** Settings › Members view swaps back "Couldn't save. Try again." when the API refuses (403, 404), errors (5xx) or can't be reached, and when the pilot lost the right to edit the settings mid-save.
- **Saving the view** sends a fresh Members table loader into the page's members slot (`hx-swap-oob` on `corporation-members-slot`), so the tab shows the new columns without a reload.

