# Authorization

Authorization answers "what can you do?". Product access goes through one evaluator:

```python
from groups.helpers.feature_access import can_use_feature, require_feature

# boolean check
if can_use_feature(request.user, "fleets.view", fleet=fleet):
    ...

# Ninja endpoint gate: returns None, or
# (403, {"detail": "feature_denied", "feature": code, "reason": why})
denied = require_feature(request.user, "tribes.apply", tribe_group=tribe_group)
if denied:
    return denied
```

Endpoints should use these helpers rather than `user.has_perm(...)`.

### Telling the pilot why

Every `feature_denied` 403 carries a `reason` from `feature_denial_reason(user, code)`, so a pilot learns why the site refused them instead of seeing a bare error:

| `reason` | When |
|---|---|
| `account_inactive` | The account is deactivated |
| `on_leave`, `alumni` | The feature is paused for the pilot's community status (`deny_community_statuses`) |
| `affiliation` | An affiliation-scoped feature the pilot's affiliation doesn't include |
| `not_eligible` | Anything else: a tribe group, a chief seat, a permission, a fleet's audience |

`ErrorResponse` (`app/errors.py`) has optional `feature` and `reason` fields, so endpoints that declare `403: ErrorResponse` keep them. A hand-built denial uses `feature_denied_body(user, code)` rather than writing the dict itself. On the site, the shared API client (`helpers/api.minmatar.org/client.ts`) turns the body into a sentence from `helpers/feature_denied.ts` (`feature_denied.*` in `ui.ts`); a body without a reason gets the `not_eligible` message. To add a capability, register it and gate with `require_feature` (see [Gating a new endpoint](#gating-a-new-endpoint)).

## Request lifecycle

```mermaid
flowchart TD
    Request[API request with JWT] --> AuthBearer["AuthBearer sets request.user"]
    AuthBearer --> Gate["require_feature(user, code, **context)"]
    Gate --> Active{"user.is_active?"}
    Active -->|no| Deny[403 feature_denied]
    Active -->|yes| Super{Superuser?}
    Super -->|yes| Allow[Allow]
    Super -->|no| Lookup["Load active PilotFeature by code<br/>(in-process cache)"]
    Lookup --> StatusCheck{"Community status in<br/>deny_community_statuses?"}
    StatusCheck -->|yes| Legacy
    StatusCheck -->|no| Scope["Evaluate scope<br/>(affiliation / tribe / resource / staff...)"]
    Scope -->|pass| Allow
    Scope -->|fail| Legacy{"Legacy fallback:<br/>feature has legacy_permission set<br/>and user.has_perm() via auth group?"}
    Legacy -->|yes| Allow
    Legacy -->|no or not set| Deny
    Allow --> Owner["Owner / resource checks<br/>(e.g. SRP request owner, post author)"]
    Owner --> Program["Program gates<br/>(e.g. SRP onboarding ack)"]
    Program --> Handler[Endpoint handler]
```

After the feature gate, the endpoint still owns:

1. **Owner/resource checks** — e.g. only the SRP request owner or a processor can see a request; only the post author can edit it.
2. **Program gates** — e.g. SRP onboarding acknowledgment (`onboarding/srp_gate.py`).

## Catalog and database

Features are **defined in code** and **wired in the admin**:

| Piece | Location | Purpose |
|-------|----------|---------|
| `FeatureDefinition` | `backend/groups/features/registry.py` | Source of truth: stable `code`, `scope`, optional `legacy_permission`, default wiring hints |
| `PilotFeature` | `backend/groups/models.py` | DB row synced from the registry; admins wire M2M to `AffiliationType`, `TribeGroup`, `auth.Group` |
| `sync_pilot_features` | management command | Upserts rows from the registry; seeds default M2M **only when empty** |

Adding a feature is a registry entry, a deploy sync, and admin wiring. Deactivating a feature (`is_active=False`) removes it from evaluation without deleting the row.

### Evaluation

A non-superuser is allowed when **either**:

- the feature's **scope** evaluates true for the user (and optional resource context), or
- the user holds the feature's **`legacy_permission`** (optional Django permission fallback)

Inactive users are always denied, including superusers. Pass `allow_legacy=False` to ignore the legacy fallback (useful when verifying that wiring alone is sufficient).

## Scopes

The `scope` on a feature selects the evaluation strategy (`backend/groups/features/types.py`):

| Scope | Grants access when | Example features |
|-------|--------------------|------------------|
| `affiliation` | User's `UserAffiliation` is one of the feature's wired `AffiliationType` rows | `fleets.create`, `srp.view`, `structures.view` |
| `tribe_group_target` | User's affiliation is allowed for the target group: prefer `TribeGroup.allowed_affiliations` when set, otherwise the feature's wired affiliations | `tribes.apply` |
| `tribe_chief` | User is a tribe chief or one of a group's timezone chiefs (of the target `tribe_group=`/`tribe=` if passed, otherwise of any wired tribe group); the feature's staff/legacy permission also grants | `tribes.manage_memberships`, `industry.order.submit` |
| `tribe_membership` | User has an active `TribeGroupMembership` in a wired tribe group | (available for wiring) |
| `resource_match` | User's auth groups overlap the resource's audience groups (e.g. `fleet.audience.groups`; an allied FC's fleet uses its campaign's `ally_fleet_audience`, see `docs/campaigns/ally-fleets.md`), or affiliation matches | `fleets.view`, `srp.submit` |
| `auth_group` | User is in one of the wired `auth.Group` rows | `tech.ops` (Technology Team) |
| `characters` | User owns a character added to the feature, or has a wired affiliation | `freight.ships`, `market.ship_orders` |
| `staff` | User holds `staff_permission` (or the legacy permission) | `srp.process`, `applications.manage`, `moons.manage` |

Context kwargs (`fleet=`, `tribe_group=`, `tribe=`) are consumed by the relevant scope:

- `tribe_group_target` requires a target; without it, access is denied
- `resource_match` without a fleet falls back to an affiliation check
- a fleet list filters with `fleet_audience_q(user)`, the queryset form of the `resource_match` audience check (lifted by the legacy permission, as on a single fleet, and a no-op while `fleets.view` has another scope), so a list never shows a fleet its detail endpoint refuses
- `tribe_chief` without a target checks chief-ship of any wired tribe group

Pass the resource whenever you have it.

### A fleet's own FC

The pilot who created a fleet runs it (its page, scouting, report, pre-ping, tracking, invites and shared combat logs) while they are in the community. On leave and alumni pilots count, and an allied FC's fleet follows its campaign instead. Check it with `is_fleet_fc(user, fleet)` from `backend/fleets/helpers/fc_rights.py`, not by comparing `fleet.created_by`.

### Member-only reads

An endpoint that returns the community's own economy, roster or planning data (blueprints, planetary colonies, fitting buy orders, delivery locations, survey and training pages, the campaign entity search) is for community members, not for any Discord login. Gate it with `community_denied(request.user)` from `groups/helpers/feature_access.py`: it answers 403 unless the pilot holds `fleets.view` (an Alliance, Militia or Associate affiliation). Pass `include_away=True` where a pilot who is on leave or an alumnus keeps the page (surveys, training roles). Do not add a new page-level feature for it. Public marketing and landing data stays public. In tests, `app.testing.make_community_member(user)` gives a user that affiliation.

Industry orders are public, but where one delivers follows that location's audience on the structure browser (`shown_location` in `backend/industry/helpers/delivery_location.py`), and the campaign it is for is named only to those who may know it exists (`is_known_to` in `backend/campaigns/services/disclosure.py`).

### Corporation roles

A corporation role (CEO, director, recruiter) opens corporation admin only while the corporation is in FL33T or BUILD (`is_member_corporation` in `eveonline/helpers/corporations/permissions.py`, inside `user_is_ceo`, `user_is_director` and `user_is_recruiter`): ESI says who leads a corporation, and anyone can found one. Superusers and the People and Tech teams reach every corporation. A corporation's roster (`GET /api/eveonline/corporations/{id}`) is for community members; which of its characters are signed up on the site is for those who see its Members tab or the alliance-wide member lists. Nobody accepts, rejects or transfers their own application, whatever their role; a superuser can, to fix one.

### Evaluator details

Implementation: `backend/groups/helpers/feature_access.py`.

- **Unknown or inactive feature codes** fall back to the registry definition's `legacy_permission` if present; otherwise deny.
- **Feature rows are cached in-process** for 30 seconds in each web and Celery worker (`_CACHE_TTL_SECONDS`), so a wiring change in the admin takes effect within 30 seconds, worker by worker (`clear_feature_cache()` in tests).
- **A rebuild is four queries**, however many features there are: the active features, then one query each for their affiliations, tribe groups and auth groups (`_load_feature_cache`). It reads the prefetched relations with `.all()`. Calling `.values_list()`, `.filter()`, `.exists()` or `.count()` on a prefetched relation skips the prefetch and runs a query for every feature: that cost 3 queries a feature (253 a rebuild, about half the API's database queries) until #3529. `groups.tests.test_feature_codes` (`test_cold_feature_cache_loads_in_four_queries`) and `users.test_me_gates` fail if it comes back.
- **Checking every tribe group for one pilot** (`visible_group_ids`) goes inside `feature_batch(user)` and prefetches `chief_seats`, so the pilot's lookups and the executor are read once, not once per group.

### Community status

Each feature carries `deny_community_statuses` (default: `["on_leave", "alumni"]`). A matching `UserCommunityStatus` fails scope evaluation; the legacy permission fallback may still grant access. `tech.ops` uses an empty deny list so tech staff keep access while on leave.

**Alumni** are former members who aren't coming back. Their corp's CEO (or a superuser) makes them alumni from the corp Members tab with a required write-up (what they did for the alliance, up to 1000 characters). The write-up is kept as the status history reason and sent to the pilot as a Discord DM (`alliance/helpers/status_change.py`). Promote, Put on leave and Take off leave from the Members tab also DM the pilot a short notice (`community.status_changed`, `alliance/helpers/status_notice.py`); the admin CSV upload and automatic affiliation changes do not. Like On Leave, alumni hold only the `Alumni` auth group (and its Discord role), not their affiliation group. Unlike On Leave:

- the status survives leaving the alliance (`reconcile_community_status_for_affiliation` leaves it alone);
- alumni are left out of the alliance health roster, so out of every health count and the trial/leave hygiene lists, and out of the corp page's community and fleet facts;
- only the CEO or a superuser takes someone off alumni (back to active).

**Trial to active** is someone else's call. The corp's CEO and directors, the alliance executors and superusers promote trial members from the corp Members tab, but nobody except a superuser promotes their own account, whichever of its characters holds the role (`groups.helpers.is_self_promotion`). The endpoints refuse with 403 and the Members tab hides the button on the viewer's own row. One rule covers every Promote button, the MCP's `promote_trial_member` and the task behind a bulk promote (`alliance.helpers.access.trial_promotion_rights`): the CEO and directors of the corporation the pilot's main character is in (associates and the holding corporation too), the CEO of FL33T's or BUILD's executor corporation (`user_is_executor_ceo`), and superusers. The People team does not promote, though it still sees the Members tab and records Academy graduation reviews. A pilot with no main character is for executors and superusers. An alt in a corporation gives its leaders no say; a leader still needs to be able to open the list they promote from. Being an executor doesn't open other corporations' Members tabs: there they promote through the MCP tool.

Tasks, task reminders, ESI-health messages and surveys treat alumni like On Leave (`UserCommunityStatus.AWAY_STATUSES`).

### Added characters

A feature in testing takes the `characters` scope: its managers add characters by name, the way campaign coordinators are added
(`campaigns.services.coordinators.lookup`, the site's characters first, then ESI's exact name). One added character lets its owner in
on all of them. `managed_by` in the registry names the feature whose holders change the list; without it only superusers do.

- The list is `FeatureCharacter`, read and changed at `/api/features/{code}/characters`. Every change is in the audit log.
- On the site it is the `FeatureCharacters` block: load `/partials/feature_characters_component/?code=` on the feature's own page, and
  add the feature's name to that partial. A change shows at once, or within a minute on the site's other processes.
- Managers don't see the feature by managing it: they add themselves.
- To open the feature, wire an affiliation to it in the Django admin. The list stays and stops mattering.
- `pilots_given_feature(code)` returns the same pilots, for messages about the feature.

## Identity inputs

```mermaid
flowchart LR
    Char[Primary EVE character] -->|Celery update_affiliations| UA[UserAffiliation]
    UA -->|signals| AG["auth.Group (Discord roles)"]
    TM[TribeGroupMembership] -->|signals| AG
    UA -.wired.-> PF[PilotFeature]
    TG[TribeGroup] -.wired.-> PF
    AG -.wired.-> PF
```

- **`AffiliationType`** (Alliance, Militia, Associate, Guest) — identity bucket derived from the primary character's corp/alliance/faction by a scheduled Celery task. Features reference affiliations; affiliations do not grant product access by themselves.
- **`TribeGroup.code`** — stable key (`industry.mining`, `capitals.dreads`, …) used in feature wiring and reports.
- **`auth.Group`** — primarily Discord role mapping; also usable as a feature wiring target (e.g. Technology Team). Some groups may still hold Django permissions used as `legacy_permission` fallbacks (see [migration.md](migration.md)). **Mutating `user.groups` is subject to fail-closed Discord sync** — see [discord-groups.md](discord-groups.md).

### Setting a corporation's affiliation

A pilot gets the first `AffiliationType`, highest `priority` first, whose lists match their primary character: the character itself, its corporation, its alliance or its faction. A `default` type matches everyone. Most corporations match through their alliance. A corporation outside those alliances (a new Associate corp, for example) is put on a type's own corporation list.

The People Team (`corporations.affiliation.manage`) does that on the site (#3004) on **Alliance › Affiliation types** (`/alliance/affiliation-types/`): pick a type, add or take off corporations; the confirm dialog counts who the change affects. `GET /api/eveonline/corporations/corporations/{id}/affiliations` lists every type with how one corporation matches it. `PUT` and `DELETE .../affiliations/{affiliation_id}` put the corporation on a type's list or take it off, and record who did it in `CorporationAffiliationChange`. Pilots follow at the next `update_affiliations` run (every 30 minutes). Creating, deleting or reordering types, and the character, alliance and faction lists, stay in the Django admin for superusers.

The same people read it per type, for the affiliation types page: `GET /api/eveonline/corporations/affiliation-types` (types by priority with their corporation counts), `.../affiliation-types/{id}` (the corporations on its list with their registered pilots, how many alliances, factions and pilots are also on it, and the last 20 changes), `.../{id}/corporation-search?q=` (known corporations not yet on it) and `.../{id}/impact?corporation_id=&action=add|remove`. The impact is a dry run: it matches the corporation's registered pilots with the same functions the updater uses (`groups/helpers/affiliation_rules.py`), as the lists are and as they would be, and reports who moves between which types, who keeps theirs and why, and how many trials start or end and leaves end. It writes nothing.

### Tribe offboarding

When affiliation changes, signals re-evaluate `tribes.apply` **per membership** (`tribe_group=`). Memberships (pending or active) the user can no longer apply to are inactivated (`tribes/helpers/offboarding.py`). A Celery task (`remove_tribe_members_without_permission`) runs the same per-group check as a safety net. Chief seats end under the same rule (`docs/tribes/interim-chiefs.md`, "When a seat ends by itself").

**Switching `tribes.apply` off** (`is_active` in the Django admin) only pauses new applications. Members and chiefs are checked with `can_use_feature(..., ignore_switch=True)`, as if the feature were on: nobody loses a place because of the switch, and someone who leaves the alliance meanwhile still does.

**Leave** pauses memberships. The clean-up ends the memberships and applications of a pilot On Leave, so their tribe roles go with them. When their status goes from On Leave to active or trial, the `restore_tribe_memberships_after_leave` task puts back what the clean-up ended since that leave started, with the rank and roles, in each active group they may still belong to. What a chief ended, what the pilot left themselves, and anything that ended before the leave stays ended. Leave that turns into alumni gives nothing back.

`TribeGroup.allowed_affiliations` (admin M2M) overrides the `tribes.apply` affiliation list for that group when non-empty. Empty inherits the feature's affiliations (default Alliance + Associate).

## Gating a new endpoint

1. Add a `FeatureDefinition` to `backend/groups/features/registry.py` if the capability is new. Use a stable `code` (`app.action`), pick a scope, and set `legacy_permission` only when an existing Django permission should remain a fallback.
2. Run `pipenv run python manage.py sync_pilot_features` (also part of deploy).
3. Wire affiliations / tribe groups / auth groups in Django admin → **Groups → Pilot features**.
4. In the endpoint, call `require_feature(request.user, "app.action", **context)` and return the result if truthy.
5. Add tests in `backend/groups/tests/test_feature_access.py` and/or the app's endpoint tests.

### Endpoints for outside parties

A few endpoints serve tools of parties that are not pilots, so they have no `request.user` and check no pilot feature. They take a scoped token instead: the campaign timer API (`POST /api/campaigns/{slug}/timers`, `TimerTokenAuth`) accepts only a live `CampaignTimerToken` for that campaign, and `GET /api/campaigns/{slug}/timers` takes the same token (tried before the pilot login) to read the whole board, which a campaign manager mints and revokes in Settings (`docs/campaigns/timer-api.md`). Minting, listing and revoking are pilot-feature checks as usual (`_can_manage`).

## Admin panel

| Admin area | Role |
|------------|------|
| **Groups → Pilot features** | Wire affiliations, tribe groups, auth groups, deny statuses; activate/deactivate |
| **Affiliation types** | Identity rules (priority, corporations, alliances, factions) |
| **Auth groups** | Discord role mapping; optional Django permission assignments for legacy fallback |
| **Tribes / tribe groups** | Chiefs and membership management |

Custom staff admin views (industry orders, doctrines, tribes, onboarding, help tickets) use `user_has_legacy_perm()` and `can_use_feature()` where a matching staff feature exists.

## Frontend

The frontend gates with `can(await get_gates(Astro), '<gate>')`. Each gate in `frontend/app/src/json/feature_gates.json` maps to a feature code, and `GET /api/users/me/gates` returns the user's codes (`get_user_feature_codes`). `FRONTEND_GATE_SOURCE` decides whether the site acts on features or on the legacy permission expression each gate replaced; see [frontend-feature-gating.md](frontend-feature-gating.md).

## Testing

```bash
cd backend
pipenv run python manage.py test groups tribes fleets srp --settings=app.settings_test
```

Evaluator tests live in `backend/groups/tests/test_feature_access.py` and use synthetic users only.
