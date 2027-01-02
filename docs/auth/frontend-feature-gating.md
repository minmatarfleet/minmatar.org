# Frontend feature gating

The site gates pages, partials, nav, tiles and buttons through **gates**. Each gate maps to a PilotFeature. A runtime switch decides whether the site acts on the feature or on the Django-permission expression the gate replaced. This lets us move frontend gating to features in steps that can each be undone, with no change for users until the switch is flipped.

This is step 3 of [migration.md](migration.md).

## How it works

```mermaid
flowchart LR
    Page[Astro page / partial / component] -->|"can(gates, 'fleets.view')"| Gates["helpers/gates.ts"]
    Gates -->|once per request| API["GET /api/users/me/gates"]
    API --> Features["features: get_user_feature_codes()"]
    API --> Legacy["legacy: get_user_permissions() + is_superuser"]
    API --> Source["gate_source: FRONTEND_GATE_SOURCE"]
    Gates --> Manifest["json/feature_gates.json"]
```

### Backend

- **`GET /api/users/me/gates`** (`users/endpoints/get_me_gates.py`, `AuthBearer`) returns:
  - `features`: every registry code the user may use, evaluated without a resource.
  - `legacy`: the same permission list the profile API returns (`users.helpers.get_user_permissions`) plus `is_superuser`. That list includes a feature's old permission when affiliation wiring passes (also for `fleets.view`, which is `resource_match` but gates its pages on the affiliation alone, so the Fleets pages open for every wired affiliation; the fleet API still checks each fleet's audience), and `freight.change_evefreightroute` for the Freighters chief and that tribe's chief, so `/market/freight/routes/` opens while the site is still on legacy gates. Other tribe screens stay on the permission actually assigned to the user, except `or_feature` gates (below), which also read `features`.
  - `gate_source`: `legacy`, `shadow` or `features`, from the `FRONTEND_GATE_SOURCE` setting (env var; default `legacy`). Unknown values fall back to `legacy`.
  - `is_alliance_member`: whether the pilot's affiliation is Alliance (`universe.access.is_alliance_member`). It only decides what a page offers, such as Bring your corporation on Our corporations; it is not a permission.
- **`get_user_feature_codes(user)`** (`groups/helpers/feature_access.py`) runs `can_use_feature` for every code inside one batch.
  - Within the batch, these lookups are loaded once and memoized: affiliation, community status, auth groups, active tribe memberships and chiefships. The call takes 7 queries.
  - Outside a batch nothing is memoized, so long-lived user objects never see stale data.
  - Tests pin it to the exact per-code `can_use_feature` answer for every archetype.
  - With no resource context:
    - `resource_match` falls back to affiliation.
    - `tribe_chief` means "chief of any wired group".
    - `tribe_group_target` never passes on its own; a matching `legacy_permission` still grants it, as in `can_use_feature`.
- No per-user result cache, so permission changes still show on the next page load, as before.

### Frontend

- **`src/json/feature_gates.json`**: one entry per gate. Each entry records:
  - the `feature` that owns the gate
  - the `legacy` expression it replaced: `perms` (any-of), `superuser` (OR the JWT superuser claim), or `custom`. `or_feature` also lets in holders of the gate's feature in legacy mode, for access no permission can express. Today that is `structures.locations.manage`: the Freighters chiefs hold it through their seat, and its permission also opens `market.manage`, so the profile list can't carry it for them.
  - a `parity` class wherever features mode can answer differently
- **`src/helpers/gates.ts`**
  - `get_gates(Astro)` fetches the gate context at most once per request and memoizes it on `Astro.locals`. Requests without a session cookie never call the API.
  - `can(gates, '<gate>')` answers a gate.
  - `can_custom(gates, '<gate>', legacy_check)` handles gates whose old check was more than permission strings. Today that is only `content.manage`: superuser, or an active Thinkspeak membership.
- **Sitemap entries** use `permissions.gate` in place of the old `permissions.user` list. PageFinder, PageBreadcrumbs, referrals and the XML sitemap all read it.

| `gate_source` | `can()` returns | Side effect |
|---|---|---|
| `legacy` | the old expression, exactly as the inline checks computed it (plus the feature on `or_feature` gates) | — |
| `shadow` | the old expression | Each gate where the feature disagrees is logged (`gate-mismatch:<gate>`) and sent to Sentry, once per gate per request |
| `features` | whether the user has the gate's feature | — |

If the gates fetch fails, the user has no permissions and no features. Legacy expressions still honour the JWT superuser claim, the same as when the old profile fetch failed.

#### Caching

The frontend caches the `/api/users/me/gates` response for each token for `GATES_CACHE_TTL_SECONDS`, which defaults to 60 (`src/helpers/memo_cache.ts`).

- A page and the htmx partials it loads share one call, as do the pilot's clicks within the TTL.
- Failed fetches are never cached.
- A permission change can take up to the TTL to show on the site. The backend still checks permissions on every API call, so a stale entry only changes what the site shows, not what a pilot can do.
- Set `GATES_CACHE_TTL_SECONDS=0` to turn the cache off.
- Tests default to no caching. Use `set_gates_cache_ttl` and `clear_gates_cache` to test it.

### Adding a gate

1. Pick or add a feature in `backend/groups/features/registry.py`.
2. Add the gate to `feature_gates.json`. New gates don't need a legacy expression once the site runs on features. Until then, give the legacy expression the old check would have been.
3. In the page: `const gates = await get_gates(Astro)` and `can(gates, '<gate>')`.

#### Partials that fetch data: start the fetch before the gates

A partial that is polled, or that every page loads, starts its data fetch before it waits for the gates, so the two API calls run together instead of one after the other (`start_early` in `src/helpers/early_fetch.ts`):

```astro
const { auth_token, user } = get_request_user(Astro)
if (!user)
    return HTTP_403_Forbidden()

const schedule_promise = start_early(fetch_fleet_schedule(auth_token as string))
const gates = await get_gates(Astro)
if (!can(gates, 'fleets.view'))
    return HTTP_403_Forbidden()

const schedule = await schedule_promise  // throws as the fetch would: keep the partial's own error handling
```

- Start it only after the signed-in check, and only with values that are safe to put in an API path (`campaign_orders_component` requests early only when the slug is shaped like one).
- Never render or read the data before the gate passes. A denied pilot's answer is discarded and the partial returns the same 403.
- The one difference from gates-first: a signed-in pilot the gate denies costs the API calls that used to be skipped. That is two for the schedule partials (`/api/fleets/v3`, `/api/fleets/commander-metrics`; `/api/fleets/metrics` waits for the fleets), one more for campaign orders (`/week`) and one for the form-up select. The API applies its own rules to each: `/api/fleets/v3` and `/week` refuse the pilot, but the commander metrics endpoint answers any signed-in pilot, as it does when called directly. Don't start early a fetch whose endpoint is expensive and open to pilots the gate keeps out often.
- The fetch must not be made a second time after the gate: await the promise you started.

`upcoming_fleets_component`, `upcoming_fleets_initial_component`, `fleet_form_up_select_component`, `init_character_error_count_component` and `campaign_orders_component` work this way; `testing/pages/partials_fetch_before_gates.test.ts` checks the order, the 403 and that each API call is made once, `partials_fetch_before_gates_edges.test.ts` the slow, failing and hanging cases, and `testing/e2e/specs/polled_partials.e2e.mjs` the two polled ones in the browser. Pages and other partials can stay gates-first: with a warm gates cache the gates answer at once, so this only pays where a cold gates call was holding up a slow fetch.

The session itself comes from `get_request_user(Astro)` (`helpers/request_user.ts`), decoded once per request; `get_gates` builds on it. A page that needs a login returns `login_redirect(Astro)` (`helpers/http_responses.ts`), which keeps the full return URL, query string included.

Never check permission strings or `is_superuser` for access. Per-object rights come from the resource API (`can_manage`, `can_view_members`, and so on), not from a gate.

## Parity guarantees

- **Legacy mode matches the old checks.** It returns the same answer as the inline checks it replaced. `testing/helpers/gates.test.ts` checks every gate against a copy of the original inline expression, for every superuser/permission combination.
  - **Exception: `or_feature` gates** also open for holders of the feature, which only widens them.
  - **Exception: permission lookup.** The site used to look permissions up by the JWT `username` on the public `/api/users?username=` endpoint. It now looks them up by user id. Anyone whose Discord username no longer matches their Django username used to get an empty permission list. They now get their real one.
- **Holders of the old permission keep the gate in features mode.** Every gate's feature has the old permission as its `legacy_permission`, or as `staff_permission` on `staff` scope (`groups/tests/test_feature_gate_manifest.py`).
  - **Exception: `dead_ui` gates.** The old permission showed a control the API refuses:
    - `structures.timers.verify`: the verify endpoint checks `structures.timers.manage`.
    - `structures.timers.add_button`: it checked `fleets.add_evefleet`, but the page it opens needs `structures.timers.manage`.
- **New codes keep today's audience.** They ship unwired, with the replaced permission as `legacy_permission`:
  - `fleets.manage_any`, `tribes.roster.view`, `industry.industrialists.view`, `characters.readiness`, `corporations.members.view_all`, `notifications.push`, `learning.admin`, `skillsets.admin`
  - Superuser-only codes use `auth_group` scope with no wiring: `campaigns.coordination`, `esi_health.manage`, `site.debug_pages`, `characters.lookup`, `site.all_pages` (the page finder and breadcrumbs list every page as available).
  - `content.manage` is wired to `pulse.thinkspeak` with no on-leave deny, matching `is_thinkspeak_member`.
  - `surveys.results.view` uses the `surveys.manage` staff permission (`surveys.change_surveycampaign`), so survey managers read results and nobody else gains access (owner decision, 2026-12-07).
- **Superusers see no change.** Django lists every permission for an active superuser, so even the `#strict` gates (old checks with no superuser OR) already let them in.
- **Remaining differences are wider audiences.** Wiring is sometimes wider than the permission held by auth groups, for example `fleets.view` wired to Militia and Associate. Features mode then shows the frontend what the API already serves. The audit below counts these per gate.

## Rollout

| Step | Action | Exit criteria |
|---|---|---|
| 1 | Deploy. `FRONTEND_GATE_SOURCE` unset, so `legacy`. | Nothing visible changes. |
| 2 | `python manage.py audit_frontend_gate_parity --database production_readonly --output /tmp/gate_parity.json` | Exit 0: no losses outside `dead_ui`. Review every gain, especially moons, structure timers and character pages. Narrow wiring in admin for any gain you don't want, then re-run. |
| 3 | Set `FRONTEND_GATE_SOURCE=shadow` and restart the app container. | After 7 days, Sentry `gate-mismatch:*` events only appear for gates whose gains were approved in step 2. |
| 4 | Set `FRONTEND_GATE_SOURCE=features` and restart. | No new 403 reports or Sentry spike for 48 hours. |
| 5 | After two stable weeks, clean up. | See below. |

Step 5 cleanup:
- Drop the `legacy` blocks from the manifest and the legacy/shadow code in `gates.ts`.
- Stop returning `permissions` from the public profile endpoints.
- Continue with [migration.md](migration.md) steps 4–6.

**Rollback** at steps 3–4: set `FRONTEND_GATE_SOURCE=legacy` and restart the backend `app` container. The site follows on the next request, with no frontend deploy.

## Follow-ups (each needs its own sign-off)

- **Wire the new affiliation codes** to their intended audiences: `tribes.roster.view`, `industry.industrialists.view`, `characters.readiness`, `notifications.push`. Then clear their `legacy_permission`.
- **Corporation member pages:** move from `corporations.members.view_all` to the per-corporation `can_view_members` flag the API already returns.
- **Push notifications:** the subscriptions API only needs a login. Decide whether to open the block to everyone.
- **Debug pages:** optionally wire `site.debug_pages` to the Technology Team.
- **Loyalty admin link:** the JWT never carries `is_staff`, so the `user_is_staff` checks never fired. The campaigns admin cog now follows `campaigns.manage` alone (same audience); the loyalty "edit in admin" link, which nobody could see, was removed. Decide whether to bring it back behind a gate.
