# Authentication

Authentication answers "who are you?" Every login ends with the backend signing a JWT and redirecting to `<redirect_url>?token=<JWT>`. Clients then send it as `Authorization: Bearer <JWT>`. There is no password login.

Access decisions (what you may do) are authorization: see [authorization.md](authorization.md).

## Login entry points

| Entry point | Used by | Identity provider | Lands on | Token |
|-------------|---------|-------------------|----------|-------|
| `GET /api/users/login?redirect_url=` → Discord → `GET /api/users/callback` | Website, desktop app | Discord OAuth (`identify` + `guilds.join`) | `redirect_url?token=` | User token (`issue_discord_user_jwt`) |
| `GET /api/users/login/eve?redirect_url=` → EVE SSO → `GET /api/users/eve/complete/` | Mobile app | EVE SSO via django-esi (`publicData`) | `redirect_url?token=` (default `mobile://auth/callback`) | Character token (`issue_eve_character_jwt`) |
| `GET /admin/login/` or `/oauth2/login/` → Discord → `/oauth2/login/redirect` | Django admin, ESI token flows on the backend | Discord OAuth | `?next=` when it stays on the backend host, else `/admin`; Django session cookie, no JWT | None |
| `/api/agent/mcp` → `401` → `GET /api/agent/oauth/authorize` → the admin Discord login above → consent page | AI assistants (Claude) acting as a pilot | Discord OAuth, through the backend login | the client's registered callback, `?code=` | Pilot access and refresh tokens, hashed, for the agent MCP only ([agent-pilot-sign-in.md](agent-pilot-sign-in.md)) |
| Any of the above with `FAKE_LOGIN_USER_ID` set | Local development only | None | `redirect_url?token=` (or `/admin` for the admin login) | User token for that user id (`issue_fake_login_jwt`) |

Errors come back as `redirect_url?error=<CODE>&id=<error id>` instead of `?token=`.

### Discord (website and desktop)

```mermaid
sequenceDiagram
    actor Browser
    participant FrontEnd as Front-end (Astro)
    participant BackEnd as Back-end (Django)
    participant DB as Database
    participant Discord

    Browser->>FrontEnd: Click login (auth_init)
    alt First time on this browser
        FrontEnd-->>Browser: Sign-in screen
        Browser->>FrontEnd: Continue (localStorage)
    end
    FrontEnd->>BackEnd: /api/users/login?redirect_url=…
    BackEnd->>Browser: Redirect to Discord OAuth
    Browser->>Discord: oauth2/authorize (identify + guilds.join)
    Discord->>Browser: Redirect to callback with code
    Browser->>BackEnd: /api/users/callback with code
    BackEnd->>BackEnd: complete_oauth_login (exchange + Add Guild Member)
    alt Join succeeds or already a member
        Discord-->>BackEnd: 201 or 204
        BackEnd->>DB: Find account by Discord ID, or create it
        BackEnd->>Browser: Redirect to redirect_url?token=JWT
        Browser->>FrontEnd: /auth/login?token=JWT
        FrontEnd->>Browser: auth_token cookie, logged-in page
    else Join fails, or the pilot declines
        Discord-->>BackEnd: Error
        BackEnd->>Browser: redirect_url?error=…, no account created
        Browser->>FrontEnd: /auth/login?error=…
        FrontEnd-->>Browser: Sign-in screen with the error
    end
```

- **Guild membership.** `DiscordClient.complete_oauth_login` exchanges the code and calls Discord **Add Guild Member** before creating or linking a site account. "Already a member" (HTTP 204) counts as success. If the join fails, login stops and no account is created. Canceling Discord consent never reaches a successful callback.
- **Sign-in screen.** All website login links go through `/redirects/auth_init`: one sentence, one Continue with Discord button, the line that the pilot confirms they are 18 or older and accepts the [Terms of Service](../../frontend/app/src/markdown/legal/terms.md) and Privacy Policy, and the line that leaving our Discord server deletes the account (the privacy policy lists what is kept). A pilot who continued once on this browser for the current version of the terms goes straight to Discord: continuing stores the terms' date in `localStorage` (`frontend/app/src/helpers/login_notice.ts`), and the screen is skipped only while that date is the current one. When the terms change, set `LOGIN_NOTICE_ACCEPTED_VALUE` to their new "Last updated" date, so every pilot sees the screen again at their next sign-in (`testing/pages/legal_document.test.ts` fails while the two differ). From a corporation's Apply button the screen names that corporation, and signing in lands back on its application page.
- **Failed sign-in.** `/auth/login` sends a declined or failed sign-in back to that screen with `?failed=CODE` (and the error ID), never straight to Discord again. The page the pilot came from stays in the `redirect_after_auth` cookie for the next try.
- **Account matching is by Discord ID** (`users.helpers.make_user_objects`). An existing `DiscordUser` row with that ID picks the account, and the Django username follows the Discord username. Usernames never pick an account, because Discord releases changed usernames for others to claim. A Discord ID we haven't seen gets a new account.
- **Lost Discord account.** See [Recovering from a lost Discord account](#recovering-from-a-lost-discord-account).
- **Website.** `frontend/app/src/pages/auth/login.astro` reads `?token=`, checks it with one API call, and stores it in the `auth_token` cookie for 180 days.
- **Desktop app.** `desktop/src/main/auth.js` uses the same endpoint with a one-shot loopback listener (`http://127.0.0.1:<port>/<nonce>`) as `redirect_url`, so the token lands in the app process. The app keeps it encrypted with Electron `safeStorage` when the OS supports it.

### Recovering from a lost Discord account

A pilot who can't get back into Discord can't get back into their site account either: nothing re-points an account at a new Discord ID, and staff don't move accounts by hand. The supported path (#3534) is:

1. Join the Discord server with the new Discord account and log in to the site with it. This makes a new, empty account.
2. Add every character again on the Account page (`/account`). The EVE login proves the pilot owns the character, so it moves to the new account at once, whatever scopes the old account had granted. The first one becomes the main.
3. Corporation and alliance roles follow the characters on the next sync. No staff action is needed.
4. Ask again for what was tied to the old account: tribes, community status (trial, active, on leave) and team roles. Corporation applications stay with the old account.

Every move is on record. A character that changes accounts, through an EVE login or an edit in the admin, writes a **Character moved to another account** audit entry naming both accounts. When it left an account, the People Team Discord channel gets a post with a link to that entry, so an unexpected move is noticed. The old account also stops having the character as its main (`backend/eveonline/helpers/characters/ownership.py`).

### EVE SSO (mobile)

`GET /api/users/login/eve` sends the app through EVE SSO (`publicData` only, via django-esi's shared `/sso/callback`). `users.eve_views.eve_mobile_sso_complete` then calls `users.eve_sso.issue_mobile_jwt`:

- The token always names the character (`character_id`, `character_name`, `sub` = character id).
- When that character is linked to a site account, it also carries `user_id`, `username` and `is_superuser`, and `sub` becomes the username.
- A character-only token has no `user_id`, so `AuthBearer` endpoints reject it with 401. The mobile app reads it through `GET /api/users/session`, which decodes the token itself and returns the session fields.

### Redirect allowlist

Every login appends the token to `redirect_url`, so `users/redirects.py` only lets it point at:

- an origin from `app.cors.allowed_origins()` (`CORS_ALLOWED_ORIGINS`, or the built-in website origins), plus the `WEB_LINK_URL` origin;
- `http://` on a loopback host (`localhost`, `127.0.0.1`, `::1`), for the desktop app and local development;
- the app schemes `mobile://` and `minmatar://`;
- the Expo Go scheme `exp://`, only on loopback or private-network hosts and only while `DEBUG` is on (mobile development).

Anything else (other hosts, other schemes, URLs with credentials) falls back to the default: `<WEB_LINK_URL>/auth/login` for Discord logins, `mobile://auth/callback` for EVE logins. **To add a client**, add its origin to `CORS_ALLOWED_ORIGINS` or its scheme to `APP_SCHEMES` and `DeepLinkRedirect.allowed_schemes`, and extend the redirect tests in `users/tests.py`.

The same allowlist guards the return URLs that carry no token, so none of them is an open redirect after a real login:

- `GET /api/eveonline/characters/add?redirect_url=`: also accepts the next `/api/eveonline/characters/add` step on the backend's own host (campaign readiness "Update all" chains them; each step checks its own `redirect_url`). Anything else falls back to `<WEB_LINK_URL>/account/`.
- `GET /api/creators/{provider}/connect?redirect_url=`: anything else answers 400 `redirect_url_not_allowed`.
- `GET /api/reddit/connect` and the external guild join keep their own site-only checks.

## Tokens

All tokens are signed and read in **`backend/users/jwt_auth.py`**, and nowhere else (`users/test_jwt_auth.py` enforces this for non-test code). They are HS256, signed with `SECRET_KEY`.

| Issuer | Claims |
|--------|--------|
| `issue_discord_user_jwt` | `user_id`, `username`, `avatar` (Discord CDN), `is_superuser`, `sub`, `iss`, `iat` |
| `issue_eve_character_jwt` | `character_id`, `character_name`, `avatar` (EVE portrait), `sub`, `iss`, `iat`; plus `user_id`, `username`, `is_superuser` when linked |
| `issue_fake_login_jwt` | `user_id`, `username`, `is_superuser`, `sub`, `iss`, `iat` |

- **No permissions or features** are in the token. They are evaluated server-side on each request. `is_superuser` is display-only: never use it for access.
- **Lifetime: tokens never expire.** There is no `exp` claim, and the backend doesn't require one. The website cookie lasts 180 days, but the token inside it stays valid after that. The desktop and mobile apps keep theirs until the user signs out.
- **Revoking.** "Sign out everywhere" on the account page (`POST /api/users/sign-out-everywhere`, behind a confirm dialog) ends every token a pilot holds: it records the time in `UserSignOut` (`backend/users/models.py`), and `AuthBearer`, voice sign-in and the mobile session check (`GET /api/users/session`) refuse any of their tokens issued (`iat`) at or before it, and any of theirs without an `iat`. The same request removes their push subscriptions, disconnects their AI apps (MCP grants) and ends their Django admin sessions. A Mumble client certificate already bound keeps working: remove it on `/voice` (or in Django admin) to keep a lost device out of voice. It works on tokens already handed out, with no client change, but clients notice differently: the desktop app clears its session on the next 401; the website's other tabs show errors until they reach `/account/`, which logs out on a 401; the mobile app gets a 401 from its session check. An admin can do the same for a pilot by adding a `UserSignOut` row in Django admin. A token also stops working when its user is deactivated or deleted. The bot's and the e2e tests' tokens carry no `iat`, so signing out their user ends them too. Rotating `SECRET_KEY` still invalidates every token at once: every website, desktop and mobile session, and the bot.
- **Adding `exp` is a client change first.** The desktop app clears its stored session on any 401, and the website's account page logs out on one. Ship refresh-on-401 in the clients before any token carries `exp`. A desktop stored-session change is a major version (see `.claude/rules/desktop-release.md`).

## Website session cookie and cross-site requests

The website keeps the token in the `auth_token` cookie (`guest_auth_token` for guests), set by `pages/auth/login.astro` with `SameSite=Lax`, `HttpOnly` and, in production, `Secure`. Lax keeps the cookie on links and the sign-in redirect, but other sites can't send it with a POST. Cookies set before this change have no `SameSite` until the pilot signs in again, so the middleware also guards every write.

**Cross-site writes are refused** (`frontend/app/src/helpers/same_origin.ts`, called first in `src/middleware.ts`). Astro's own `checkOrigin` is off, because behind the proxy the request URL is not the public origin. Instead, any request other than GET/HEAD/OPTIONS returns 403 when:
- its `Origin` is not the site's (from `site` in `astro.config.mjs`, the request URL, or `X-Forwarded-Host`/`Host`), or
- it has no `Origin` and its `Sec-Fetch-Site` is anything but `same-origin` or `none`.

Requests with neither header don't come from a browser page and pass. Partials and pages that change something need nothing extra: htmx requests and the site's own forms are same-origin. Don't add a route that another site must POST to; take a GET callback, as the sign-in flows do.

**A path from the URL stays on the site** (`frontend/app/src/helpers/local_path.ts`). `/redirect?route=`, `/auth/logout?redirect=`, `/redirects/add_character_init?redirect=`, the onboarding `?return=` and the tribe Discord join return take a site path from the URL and redirect to it. `local_path()` keeps a path on this site and returns the fallback for anything else (a scheme such as `https:` or `javascript:`, another host, a relative path). A new page that redirects to a path from the URL uses it too.

**A return URL from a link or cookie stays on the site** (`frontend/app/src/helpers/site_return.ts`). The sign-in (`/redirects/auth_init?redirect_url=` → `redirect_after_auth` → `/auth/login`), add-main-pilot (`/redirects/add_primary_character_init?redirect=` → `/redirects/add_primary_character`) and Director token (`/redirects/add_ceo_token_init?redirect=`) round trips carry a full URL of this site. `site_return_path()` reads it as its path when it is on this site (the request's origin or `APP_URL`), and gives null otherwise. The value is checked when the cookie is written and again when it is read. On the backend, `GET /api/eveonline/characters/add` keeps `redirect_url` only when `users.redirects.is_allowed_login_redirect` accepts it (else `<WEB_LINK_URL>/account`), and the admin login keeps `?next=` only when it is a page of the backend (`url_has_allowed_host_and_scheme`, else `/admin`).

## `AuthBearer`

`backend/authentication.py`. It validates the bearer token on Django Ninja endpoints and sets `request.user`. `AuthOptional` lets requests without a token through as `AnonymousUser`.

| Situation | Response |
|-----------|----------|
| Bad signature, malformed token | 401 |
| Valid token without `user_id` (character-only mobile token) | 401 |
| `user_id` with no matching user (deleted or offboarded) | 401 |
| Issued (`iat`) at or before the user's Sign out everywhere, or no `iat` once they have one | 401 |
| Database or other server error during the lookup | 500, never a 401, so clients don't sign people out during an outage |

Rejections are logged at debug level on the `authentication` logger. Browser redirects can't send a header, and a session token in a URL ends up in history, logs and Referer headers, so the connect starts (`/api/reddit/connect`, `/api/creators/{provider}/connect`, `/api/publishing/connect/{platform}`, and the Discord bot installs for corporations, tribes and campaigns) take a one-time `?code=` instead (`backend/users/connect_codes.py`). The site's server mints it for the signed-in pilot with `POST /api/users/connect-codes` (bearer token, body `{nonce}`) and sets the same random nonce in an httpOnly cookie on the parent domain (`__Secure-connect_nonce` in production, which a plain-HTTP page can't set; `connect_nonce` in local development) (`frontend/app/src/helpers/connect_code.ts`). The code is kept in the cache for two minutes, works once, and only in a browser that sends the matching nonce cookie, so a forwarded connect link starts nothing. The pages under `src/pages/redirects/*_connect_init.astro` and `src/pages/alliance/content/connect/` do this and redirect on. A cache outage fails the connect, not sign-in. During a deploy the API rolls out before the website, so for a minute or two a connect started from the old website is refused; starting it again works.

## Sign-in state

Every Discord sign-in carries a random `state` that lives in the API session (`users/oauth_state.py`): `/api/users/login` and `/oauth2/login/` store it and send it to Discord, and the callback refuses a `code` that does not return it (error `LOGIN_STATE`), so a code made in another browser is never accepted. The website adds its own: `/auth/start` and the friend flow set a `login_state` cookie and pass the value as `state` to `/api/users/login`, which hands it back unchanged as `&state=` after the token; `/auth/login` and `/friend/login` keep a token only when it matches the cookie. The desktop app does not send a state: its one-shot loopback path already carries a nonce. Add-character links must carry `account_user_id` (error `missing_account` otherwise). When the API session belongs to another account the link is refused (error `wrong_discord_account`) and that session is ended, unless an EVE login is in progress on it, so the next try asks Discord again. Inactive accounts (`is_active=False`) get a 401 from every bearer class. Profile reads for another pilot (`/api/users/{id}/profile`, `?username=`, `/profiles`) leave out permissions, Discord account, ESI scopes and the superuser flag unless the caller is that pilot or a superuser.

## Service account (the Discord bot)

The bot calls the API with a long-lived user token from its `MINMATAR_API_TOKEN` setting. Locally, `make_test_user` prints one (see `docs/developer_data_seeding.md`). Endpoints and actions only the bot may perform call `authentication.require_service_account(request)` (403 otherwise) or `is_service_account(user)`:

- Discord guild sync and activity records (`discord/router.py`)
- Help-ticket bot endpoints (`help_tickets/router.py`)
- Acting for another Discord user on buyback and LP order acks and NPSI event buttons (`buyback/endpoints/purchase/post_order_discord_ack.py`, `industry/endpoints/loyalty/post_order_discord_ack.py`, `fleets/helpers/npsi_actions.py`)
- Creating a structure timer for the member who ran `/timer` (`structures/router.py`, `discord_user_id`). This one needs the `users.service_account` permission itself: the superuser and staff fallbacks below don't let a caller act for a member.

**Who counts as the bot.** The bot is the user holding the **`users.service_account`** permission, granted to that user directly. It is deliberately not an `auth.Group`, because groups sync to Discord roles. Manage it with:

```bash
pipenv run python manage.py service_account --list
pipenv run python manage.py service_account --grant <user_id>
pipenv run python manage.py service_account --revoke <user_id>
```

**Shadow mode (current).** A superuser also still passes, as before. A staff user who is not a superuser passes while `SERVICE_ACCOUNT_ALLOW_STAFF` is on (the default). Once `service_account --list` shows the bot's user, set `SERVICE_ACCOUNT_ALLOW_STAFF=False` in production to drop the staff fallback. Each such pass logs a warning on the `authentication` logger, at most once an hour per user: `Service-account check passed by staff fallback (user_id=…)`. Once the bot's user holds the permission and the log shows no other users, the fallback can be removed.

## Code map

| Piece | Path |
|-------|------|
| Discord login + callback, `/session` | `backend/users/router.py` |
| EVE SSO completion | `backend/users/eve_views.py`, `backend/users/eve_sso.py` |
| Redirect allowlist | `backend/users/redirects.py` |
| Account matching | `backend/users/helpers.py` (`make_user_objects`) |
| Token issue and decode | `backend/users/jwt_auth.py` |
| `AuthBearer`, service account | `backend/authentication.py` |
| Service-account command | `backend/users/management/commands/service_account.py` |
| Admin Discord login | `backend/discord/views.py` |
| Website token intake | `frontend/app/src/pages/auth/login.astro` |
| Cross-site write guard | `frontend/app/src/helpers/same_origin.ts`, `frontend/app/src/middleware.ts` |
| Website redirects to a path from the URL | `frontend/app/src/helpers/local_path.ts` |
| Website return URLs from a link or cookie | `frontend/app/src/helpers/site_return.ts` |
| Desktop login | `desktop/src/main/auth.js` |
| Tests | `backend/users/test_jwt_auth.py`, `backend/users/tests.py` |

**EVE characters** are linked separately via ESI SSO once logged in. The **primary character** determines the user's affiliation (see [authorization.md](authorization.md)).
