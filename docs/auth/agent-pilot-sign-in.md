# Pilot sign-in for the agent MCP

Pilots connect an AI assistant (Claude, ChatGPT or Gemini) to their own Minmatar Fleet account. The assistant then gets
only the tools that pilot may use, decided by the same checks the website uses, on every call. This sits beside the admin-minted agent keys
([agent-discord-access.md](agent-discord-access.md)): those keep working, unchanged, on their own endpoints.

Issue: #3591. Plan and security review: the "Pilot sign-in for the Minmatar Fleet MCP" doc linked from the issue.

Code: `backend/agent_access/oauth.py` (the authorization server), `oauth_views.py` (its endpoints and the consent
page), `pilot.py` (the MCP server and its one permission check), `industry_tools.py` (the industry planning tools),
`member_keys.py` and `router.py` (personal access keys and the member's own "AI assistants" API).
Endpoint: `POST https://api.minmatar.org/api/agent/mcp` (Streamable HTTP, JSON replies, no sessions).

## Connecting

Members see these steps, with the address to copy, in **Account › AI assistants**.

1. Add the URL `https://api.minmatar.org/api/agent/mcp` as a custom connector (Claude), a custom MCP app in developer
   mode (ChatGPT), or an `httpUrl` server in `settings.json` followed by `/mcp auth` (Gemini CLI).
2. The app opens a browser window. Sign in with Discord (the backend login the admin uses), then press **Allow** on the
   consent page. The page names the app from its registration and the host it will return to.
3. The app's tools are now the ones your roles allow. `whoami` says who it is acting as.

An app that can't sign in but can send a header uses a **personal access key** instead (below).

Superusers get admin tools from claude.ai (cloud sessions included) or Claude Code (`claude mcp add --transport http
minmatar https://api.minmatar.org/api/agent/mcp`, then `/mcp`): tick **Also give it admin tools** on the consent page.

Nothing is copied or pasted: Claude finds the sign-in from the endpoint's `401` (RFC 9728), registers itself
(RFC 7591), and signs in with the authorization-code flow and PKCE (OAuth 2.1).

## Who gets what

| Who | Gate | Tools |
| --- | --- | --- |
| Any member with `agent.mcp.use` (Alliance and Associate by default; never On Leave or Alumni, except superusers, who pass every pilot feature) | the feature | `whoami`, and the read-only industry tools (below) |
| CEOs and directors of a FL33T or BUILD corporation | `corp_tools.leads_a_corporation`: the pilot owns the corporation's CEO or a director character (the site's ownership rule) | `list_corporation_members`, `corp_trial_tasks`, `corp_leave_tasks`, `corp_application_tasks`, for their own corporations only |
| Alliance executors: the CEO of FL33T's or BUILD's executor corporation | `corp_tools.is_executor`. The executor corporation comes from ESI (`EveAlliance.executor_corporation_id`, refreshed daily by `refresh_alliance_executors`); until it is known, nobody is the executor | `list_corporations`, and `list_corporation_members` for any member corporation |
| Superusers | pass every gate above, as on the site | all of the above |
| Superusers who tick **Also give it admin tools** on the consent page (claude.ai or Claude Code) | `is_superuser`, checked in code (`oauth.is_admin_user`), and the admin kill switch. Superusers pass every pilot feature, so `agent.mcp.admin` adds nothing for them; it exists so wiring it to a group never gives a non-superuser admin tools | Every tool of the Discord, ESI and Reddit endpoints, as the production key has them: post targets (except that any target in a server opens all its channels to `send_message` and `add_reaction`), read blocks, limits, DMs, and ESI for every character with a stored token |

### Industry planning tools

`plan_industry_job`, `quote_invention`, `list_industry_facilities`, `get_system_industry`, `get_refine_rate`
(`industry_tools.py`). Each calls the same endpoint function as the website's planner
(`industry/endpoints/planner/`), with the same inputs and results, only without HTTP, and writes nothing: no ESI
writes, no site writes, no orders. A `character_id` (skills for the refine rate and plan) must be one of the signed-in
pilot's own characters; any other is refused like a tool the pilot isn't offered (audited, counted toward revoking).
Types, enums and ranges of every argument are checked server-side before the tool runs.

### Tool schemas work in every app

Names match `^[a-z0-9_]{1,64}$`, descriptions are plain text under 1,000 characters, and input schemas are flat JSON
Schema objects (simple types, enums, minimum/maximum, no `$ref`, `oneOf`/`anyOf`, `format` or nesting), so Claude,
ChatGPT and Gemini all accept them. `agent_access/tests/test_pilot_tools_schema.py` checks every non-admin tool. The admin tools
(Discord, ESI, Reddit, media) keep their own schemas; they are offered only to Claude's and loopback sign-ins.

The corporation tools are read-only. Every call checks its `corporation_id` against the corporations the pilot
may see now (`corp_tools.pick_corporation`): asking for another one is refused, looks the same as one that doesn't
exist, and counts toward revoking the sign-in. What a members row shows follows the site's Members tab
(`can_view_member_characters`, `can_view_member_economics`), so an executor sees one row per person, not their
characters or ISK, for a corporation they don't lead. Trial and leave tasks come from the hourly alliance health
review (`AllianceHealthSnapshot`), trial rows only for pilots still on trial. Nothing here changes a status or an
application: pilots do that on the site.

## How a call is decided

Deny by default, in one place (`pilot.py`):

- Every tool is a `PilotTool` with a `gate`. A tool without one can't be built.
- `authorize()` decides for both `tools/list` and `tools/call`. A call to a tool the pilot isn't offered looks
  exactly like a call to one that doesn't exist, and is audited as a refusal. Arguments the tool's schema doesn't
  have, or missing ones, are refused too, but don't count toward revoking the sign-in (models get those wrong).
- Rights come from the account as it is now. On every request `oauth.authenticate` checks that the account is
  active and still has `agent.mcp.use`. For an admin sign-in it also checks `is_superuser`, the admin kill switch
  and, for a Claude Code sign-in, the address. Any failure revokes the sign-in. Going On Leave, leaving the alliance
  or being deactivated ends every sign-in at the next call.
- Five refused calls (`refusals_to_revoke`) within 10 minutes revoke the sign-in: a client that tries what it
  wasn't offered isn't kept.
- Per-pilot limits: `calls_per_minute` and `calls_per_day` on **Agent pilot sign-in settings**.
- Admin tools run under an `AgentKey` made for that sign-in (`AgentKey.grant`), so the Discord, ESI and Reddit
  rules, limits and audit tables apply unchanged, counted per sign-in. That key's secret is thrown away, and
  `keys.authenticate` refuses a sign-in's key on the service endpoints anyway.

`agent_access/tests/test_pilot_permissions.py` holds `PERMISSIONS`, every tool against every role. CI signs each
role in and checks that it is offered exactly those tools and is refused the rest. A tool missing from the table
fails the build.

## Tokens and hacked accounts

| | Lifetime | Stored as |
| --- | --- | --- |
| Authorization code | 60 seconds, once | SHA-256 hash |
| Access token (`mfp_…`) | 15 minutes | SHA-256 hash |
| Refresh token (`mfr_…`) | until the sign-in ends; spent when used | SHA-256 hash |
| Sign-in (`AgentGrant`) | 30 days; 24 hours with admin tools | — |

- **Clients are told to ask for `pilot` only.** The 401 challenge names `scope="pilot"`, and both metadata
  documents list only `pilot`: MCP clients ask for the challenge's scope, or else every scope the metadata lists. A
  superuser chooses admin with the consent page's box. A request for `admin` from anyone who may not have it is
  signed in with pilot tools, not refused.
- **Exact redirects.** Clients can only register callbacks on the allowlist, or plain-http loopback. The allowlist
  is `allowed_redirect_uris` on **Agent pilot sign-in settings**: one exact https URL per line, no wildcards, query
  or fragment (the admin form and `oauth.allowed_redirect_uri` both refuse anything else; saving it is in the admin
  history and logged). It starts with Claude's callbacks (`https://claude.ai/api/mcp/auth_callback`,
  `https://claude.com/api/mcp/auth_callback`) and ChatGPT's stable connector callback
  (`https://chatgpt.com/connector_platform_oauth_redirect`). Loopback (`http://localhost|127.0.0.1|[::1]:<port>/…`,
  Claude Code and Gemini CLI, which picks a random port) is allowed while `allow_loopback_redirects` is on. The
  authorize request must name one of the client's own, exactly, and it is checked against the allowlist again then,
  so removing a line ends that app's sign-ins. Until it matches, errors are shown on our page and never redirected.
  ChatGPT uses a per-connector callback (`https://chatgpt.com/connector/oauth/<id>`) when an authorization server
  doesn't meet its issuer-identification rules; ours does (`iss` on every response, RFC 9207), but if an admin sees
  that URL in a failed sign-in they add that exact line. Sources: OpenAI,
  [Authentication](https://developers.openai.com/plugins/build/auth); Google,
  [MCP servers with the Gemini CLI](https://geminicli.com/docs/tools/mcp-server/).
- **Admin tools stay with Claude and loopback.** The admin scope is offered, and accepted, only for a client whose
  every callback is Claude's or on the pilot's own machine. Other apps' callbacks (ChatGPT's) are shared and can't be
  pinned to an address, so those sign-ins get pilot tools only, whatever they ask.
- **Bound tokens.** Every code is bound to its client, redirect URI, PKCE S256 challenge and resource
  (`/api/agent/mcp`, RFC 8707). `state` is required.
- **Reuse is theft.** A code or refresh token used twice revokes the sign-in it made.
- **Fresh login for admin.** The admin scope needs this browser session to have logged in with Discord in the last
  5 minutes (stored in the session at login, `oauth.note_login`; the account's `last_login` moves when it logs in
  anywhere, so it isn't used). With an older session the consent page sends the pilot through Discord again. It
  never logs anyone out on a GET.
- **A new connector for admin.** The admin scope is refused for a client registered more than 10 minutes before
  the consent: an older client is someone else's connector, whose link may have been sent to a superuser.
- **Admin from claude.ai or Claude Code.** #3610 (#3623) limited admin to loopback callbacks so a consent link
  forwarded to a superuser couldn't put an admin sign-in in the sender's claude.ai. That left cloud sessions without
  admin tools, so claude.ai's callback is allowed again: the fresh Discord login, the 10-minute connector age and the
  consent page naming the requesting host are what stand against a forwarded link. A Claude Code sign-in stays pinned
  to its address; a claude.ai one can't be, because claude.ai's servers make the calls from changing addresses.
- **Claude Code admin sign-ins are pinned** to the address the client first exchanged its code from (the pilot's
  machine). A call or refresh from any other address revokes the sign-in and its key.
- **Every sign-in is announced.** The pilot gets a Discord DM (`agent.sign_in`), and an admin sign-in reaches Sentry
  as an error. Revocations of admin sign-ins reach Sentry too.
- **The consent page** names the app (the name it registered, which we can't verify), the redirect host and how long
  ago the connector was added, can't be framed, sends a same-origin Referer (Django's CSRF check needs it over HTTPS), and
  has a "not you? sign out" link.
- **Rate limits**: registration per address; the token endpoint per address and per client.

## Personal access keys

For clients that send a header instead of signing in with OAuth. A member makes, names and revokes their own keys in
**Account › AI assistants** (`/api/assistants/keys`, max 5 active, optional expiry of 30, 90, 180 or 365 days).

- `mfk_…`, 32 random bytes, stored only as a SHA-256 hash, shown once at creation, never logged or audited (the audit
  rows hold the tool and its arguments, not the header).
- Sent as `Authorization: Bearer mfk_…` to `/api/agent/mcp`. It is a pilot principal (`pilot.Principal(member_key=…)`):
  the same pilot tools and gates as the member's OAuth sign-in, limited to that member's characters, never an
  admin `AgentKey`, never an admin tool (`admin_only` needs a grant with the admin scope), and refused on the Discord,
  ESI, Reddit and media endpoints (their `mfa_` keys are a different table and prefix).
- Rights come from the account as it is now: an inactive account, or one without `agent.mcp.use`, gets a 401 (the key
  is kept). The kill switch refuses keys too. Wrong, revoked or expired keys are rate-limited per address.
- The per-pilot limits (`calls_per_minute`, `calls_per_day`) count all of a member's sign-ins and keys together, and
  each key against the same limits on its own. Five refused calls in 10 minutes revoke the key, as for a sign-in.
- **Agent member keys** in the admin lists them (revoke only).

## The member's own view

**Account › AI assistants** (gate `agent.mcp.use`; htmx partial `assistants_component`) shows the MCP address with setup
steps for Claude, ChatGPT and Gemini, the member's connected apps (Disconnect revokes the sign-in), their keys
(Revoke) and their recent calls (tool, result, which app or key; no arguments or addresses).
`GET /api/assistants`, `POST /api/assistants/keys`, `DELETE /api/assistants/keys/{id}`,
`DELETE /api/assistants/apps/{id}` and `GET /api/assistants/calls` touch only the signed-in member's rows: another
member's id is a 404. Creating a key needs `agent.mcp.use`; listing and revoking never do.

## Kill switches and revoking

**Agent pilot sign-in settings** in the admin:

- `enabled`: off by default until launch. Off refuses every sign-in and every pilot token.
- `admin_enabled`: off by default. Saving it off revokes every admin sign-in.
- `allowed_redirect_uris`, `allow_loopback_redirects`: where apps may return to (see Exact redirects).

**Agent sign-ins** lists every sign-in, with actions to revoke the selected ones or every sign-in of those pilots.
**Agent pilot calls** is the audit log of the pilot endpoint, with refusals marked.

A daily task (`agent_access.tasks.clean_up_agent_sign_ins`) deletes expired codes and tokens, and clients that
registered but never signed anyone in.

## Launch

1. Deploy, then `manage.py sync_pilot_features` (part of deploy) adds `agent.mcp.use` and `agent.mcp.admin`.
2. Check the wiring of `agent.mcp.use` under **Groups › Pilot features**. Leave `agent.mcp.admin` with no wiring.
3. Run `eveonline.tasks.corporations.refresh_alliance_executors` once (it runs daily at 05:17 UTC), so the
   executors are known.
4. Turn on `enabled`, and `admin_enabled` when superusers should sign in.
5. Set `AGENT_MCP_BASE_URL` if the API isn't served at `https://api.minmatar.org`: it is the issuer and the resource
   every token is bound to.
