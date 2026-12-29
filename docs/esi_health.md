# ESI health

Which characters we can't read from EVE, who can fix it, and how hard we ask. Backend: the `esi_health` app (`/api/esi-health`), the `reauth_character`, `update_scopes`, `corp_director_token` and `corp_unlinked` task rules (`taskboard/rules.py`). Frontend: Manage › ESI health (`/manage/esi-health/`, the `esi_health_component` partial), the re-add block on Account › Characters (`EsiReaddBlock`), the token dialog on every page (`token_fix_component`), the Members tab's Re-add chip and director token warning, and the broken-main banner on the fleet schedule.

## Needs re-adding

One definition, in `esi_health.services.needs_readd_q`, used everywhere:

- the character belongs to an account and isn't exempt, and
- its token stopped refreshing (`esi_suspended`), or its token is gone while a token level is on record (it had one). Tokens deleted outside the refresh path never set `esi_suspended`; in November 2026 that left 15 alliance characters with no task and an "ACTIVE" label on the account page.

The pilot gets two tasks at most: "Log in with EVE again as <main>" and "Log in with EVE again: N alts". Their links go straight to EVE's login for that character; the add endpoint asks for the access the character had, so there is nothing to pick. "Re-add all" walks the alts one login at a time (`/account/?readd=alts`).

## Scope changes

A scope added to a group only reaches tokens granted afterwards. The `update_scopes` suggestion task, the "Needs refresh" link on Account › Characters (`SCOPES_OUTDATED`) and the same link on Account › Campaigns (the readiness rows' `refresh_labels`, both from `outdated_scope_labels`) open by themselves for a working token that lacks (`esi_health.services.missing_scope_labels`):

- a scope its groups have today: the scope lists in `eveonline/scopes.py` are the source of truth, so adding a scope to Basic, Industry, ... asks every token that predates it, with no row to add; or
- a whole required group: every non-guest character should hold Basic plus `REQUIRED_SCOPE_GROUPS` (Faction Warfare). Adding a group there asks everyone without it. Every add and re-login requests the required groups, so the Update link closes the task.

Director scopes stay a corporation's job (below), and guest (Public) and Executor tokens are never asked. The task says what a new login adds: a required group by name ("Faction Warfare"), a new scope by its `ScopeRollout` label, or "newer Basic scopes" when it has none.

`ScopeRollout` records a change, its label, and how hard we ask (Manage › ESI health › Scope changes):

| Group | Choices | Effect |
|---|---|---|
| Character groups (Basic, ...) | Don't ask, Suggest | Don't ask leaves that scope out of the task; Suggest is the same as having no row |
| Director | Don't ask, Require | Require counts the scope in the director token check: corporations whose best token lacks it get `corp_director_token` and the Members tab warning |

Scopes added to Basic, Director or Fleet Commander that no feature reads yet are listed in `NOT_GATED_SCOPES` (`eveonline/scopes.py`). Gates (`token_satisfies_type`: tribe group token requirements, and the groups Account › Characters lists) leave them out, so growing a group never locks a pilot out; the `update_scopes` task still asks for them. Take a scope out of that set when a feature starts depending on it.

On 2026-11-24 Basic gained seven read-only scopes in one go (corporation roles, titles, medals, standings, freelance jobs, saved fittings, structure names) so one re-login covers them, and Director gained every other corporation scope ESI has (`0003_seed_director_corporation_scopes`, Don't ask: no corporation's director token state changes). The Basic ones share one label (`0004_seed_basic_scope_labels`), so the task reads "A newer login adds corporation roles, standings and saved fittings". Each new scope must also be enabled on the EVE developer application before deploy, or SSO refuses the login.

On 2026-12-18 Basic gained the pilot's own wallet, structure access lists, activities and owned structures, and took character contracts and orders from Market; loyalty points moved from Basic to Faction Warfare; Fleet Commander gained character contacts (temporary standings); Executor gained alliance contacts and its own mail (no pilot's mail is ever asked for). The new Basic scopes share one label (`0005_seed_wallet_and_contacts_labels`): "A newer login adds your wallet, contracts and structures"; the Fleet Commander ones read "contacts".

Seeded (`0002_seed_scope_rollouts`): structure search in Basic, not asked (only structure search uses it, and 664 of 824 tokens predate it). Corporation projects in Director was required until the site stopped reading them (`0006_forget_corporation_projects`, December 2026).

## The token dialog

Every page loads `/partials/token_fix_component/` for a signed-in pilot (`Viewport`). When any of their characters needs re-adding (`SUSPENDED`) or a newer login (`SCOPES_OUTDATED`), it opens "Your tokens need updating" in the persistent modal: one row per character with its own Fix link (EVE's login for that character; one login each, so there is no "fix all"), and a panel recommending 2FA on the EVE account, linking EVE's authenticator guide. A pilot who ticks "My accounts already have 2FA" doesn't see that panel again in this browser (`token_fix_has_2fa`).

- Closing it, any way, sets the `token_fix_snoozed` cookie for a day: no dialog and no fetch until it expires.
- The dialog keeps one height however many characters a pilot has (at most the screen's height less a margin): the heading and "Remind me tomorrow" stay put and the list and the 2FA panel scroll between them. The persistent modal is thin, so the dialog pads itself.
- Nothing to fix sets `token_fix_ok` for an hour, so the next pages skip the fetch.
- A Fix comes back to the page it was clicked on with `?token_fix=1`, which opens it whatever the cookies say: with what is left, or "All tokens fixed" once nothing is.
- The e2e harness sets `token_fix_snoozed` for every persona (the seeded characters have no token); `visit(..., { token_fix: true })` turns the dialog on.

## Discord messages

Pilots get no Discord message about ESI unless they turned task messages on. The exception is the message a superuser sends from Manage › ESI health, to everyone who needs to re-add or to one pilot (`tasks.esi_message`, Discord on by default so it reaches pilots who never opted in; a pilot can turn it off in Account › Notifications). It skips pilots On Leave, sends at most once a week per pilot (`EsiMessage`, `MESSAGE_COOLDOWN`), names the pilot's own characters, and is paced like every other DM.

## Access

Manage › ESI health is behind `esi_health.manage`, an unwired `auth_group` feature: only superusers pass. A corporation's director token status is for the people who see its Members tab.
