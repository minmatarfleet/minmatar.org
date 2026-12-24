# Website error monitoring (browser Sentry)

The website reports browser errors to Sentry from `frontend/app/sentry.client.config.js`. The backend, Celery and
voice services have their own Sentry setup (`backend/app/monitoring.py`, [celery-queues.md](celery-queues.md)).

Sentry is on only in production builds with a real `SENTRY_DSN` (not empty, not `DUMMY`). The DSN is baked in at
build time as `import.meta.env.PUBLIC_SENTRY_DSN` (`astro.config.mjs`).

## Replays wait for analytics consent

Error reports go out for every visitor. Session replays don't: `Replay` is left out of `Sentry.init` and added
with `client.addIntegration` only once `window.minmatar_consent` (`public/js/analytics_consent.js`) says analytics
may run. Visitors whose browser time zone is in Europe answer the "Count your visit?" bar first
(`AnalyticsConsentBar.astro`), and anyone can turn analytics off with the switch in section 8 of the privacy page,
which stops a running replay. Google Analytics and PostHog wait on the same helper (`partials/Analytics.astro`).

## The tunnel: `/api/relay`

Ad blockers block requests to `*.sentry.io`, and before #3399 they ate about a third of browser error reports
(`send_error` / `network_error` in Sentry's dropped-events stats). The SDK's `tunnel` option sends every envelope
(errors, replays, client reports) to `/api/relay` on our own domain instead, and the website forwards it to Sentry
(`src/pages/api/relay.ts`, `src/helpers/sentry_tunnel.ts`).

The route is not an open proxy:

- It forwards an envelope only when the `dsn` in the envelope header matches the configured DSN: same scheme,
  host, path, project id and public key. Anything else is `403`; an envelope without a readable DSN is `400`.
- It posts only to that DSN's `/api/<project>/envelope/` endpoint, never to a URL taken from the request.
- Bodies over 1 MiB are refused with `413` (checked against `Content-Length` and while streaming).
- It forwards the body only. The visitor's cookies, IP and other headers stay behind, so Sentry sees the website's
  server as the sender. Sentry's `Retry-After` and `X-Sentry-Rate-Limits` come back so the SDK backs off.
- Without a configured DSN (dev, CI, `DUMMY`) it answers `404`.

`src/middleware.ts` lets `/api/relay` skip the pilot lookup and status-page rewrites; the cross-site write guard
still runs (the SDK posts same-origin). Traefik and the host nginx route every path to the frontend, and the site
sends no Content-Security-Policy, so no proxy config changes for the tunnel. nginx's `client_max_body_size 10M`
(`proxy/reverse_proxy.conf`) is above the route's own limit.

## What the browser SDK drops, and why

Only noise that isn't ours is dropped (`src/helpers/sentry_client.ts`):

| Filter | Where | Why |
| --- | --- | --- |
| Error thrown from a browser extension script (`chrome-extension://`, `moz-extension://`, `safari(-web)-extension://`, `webkit-masked-url://`) | `beforeSend`, top stack frame | Not our code. An error whose top frame is ours is kept, even if an extension called it. |
| Crawler, link previewer or headless browser user agent (`bot`, `crawler`, `spider`, `HeadlessChrome`, `Lighthouse`, ...) | `beforeSend` | Runs our scripts in environments no pilot uses. |
| A headless browser's own script in the stack (`<obscura:bootstrap>`) | `beforeSend`, any stack frame | The same, for one whose user agent looks like an ordinary browser. |
| View transition skipped or aborted (`Skipped ViewTransition due to document being hidden`, `Transition was aborted ...`) | `ignoreErrors` | The browser rejects the ClientRouter's animation when the tab is hidden or a second navigation starts; the navigation still happens. |
| `Script error.`, the ResizeObserver loop warning, `Cannot redefine property: googletag` | SDK default (`InboundFilters`) | Cross-origin script errors carry no message or stack; the other two are browser and ad-script noise. |
| A repeat of the event just sent | SDK default (`Dedupe`) | The same error firing in a loop is one report. |

Errors without a stack trace and errors from our own bundles are always kept. In Sentry's dropped-events stats,
our filters show as `before_send` and the SDK's as `event_processor`.

What was searched on the Assets pages names a pilot or a place, so `before_send` here and in `backend/app/monitoring.py` takes it out of addresses and
the trail of requests ([idle-assets.md](../idle-assets.md)).

## Who is affected

Signed-in pages render `<meta name="monitoring-user-id" content="<site user id>">` (`src/layouts/Viewport.astro`).
The client config calls `Sentry.setUser({ id })` with it at load and after each soft navigation
(`astro:after-swap`), and `Sentry.setUser(null)` when it is gone. It is the same opaque site user id PostHog
identifies pilots by: no name, email or character. With the tunnel, the IP Sentry records is the website server's,
not the visitor's. Guest pages (`GuestsViewport.astro`) send no user.
