import * as Sentry from '@sentry/astro'
import { IGNORE_ERRORS, apply_monitoring_user, before_send } from './src/helpers/sentry_client'
import { SENTRY_TUNNEL_PATH } from './src/helpers/sentry_tunnel'

const dsn = import.meta.env.PUBLIC_SENTRY_DSN
const enabled = Boolean(dsn)
	&& !String(dsn).includes('DUMMY')
	&& import.meta.env.PROD

// Filters and the tunnel are described in docs/architecture/monitoring.md.
Sentry.init({
	dsn,
	enabled,
	environment: enabled ? 'production' : undefined,
	// Envelopes go to our own domain, which forwards them to Sentry (src/pages/api/relay.ts),
	// so ad blockers that block sentry.io don't drop them.
	tunnel: SENTRY_TUNNEL_PATH,
	ignoreErrors: IGNORE_ERRORS,
	beforeSend: (event) => before_send(event),
	// Error reports go out for every visitor. Session replays are added below,
	// only once analytics may run (public/js/analytics_consent.js).
	integrations: [
		new Sentry.BrowserTracing(),
	],
	replaysSessionSampleRate: 0.1,
	replaysOnErrorSampleRate: 1.0,
})

// The pilot's site user id from Viewport.astro, re-read after each soft navigation.
apply_monitoring_user(Sentry, document)
document.addEventListener('astro:after-swap', () => apply_monitoring_user(Sentry, document))

// Replays record what the visitor saw, so they wait for consent: visitors in
// Europe press Allow first, and anyone can turn them off on the privacy page.
// The sample rates above apply once the integration is added.
const replay = new Sentry.Replay()
let replay_added = false

function start_replay() {
	const client = Sentry.getClient()
	// Turned off and on again on one page: replays resume on the next full page load.
	if (!enabled || !client || replay_added) return
	replay_added = true
	client.addIntegration(replay)
}

const consent = window.minmatar_consent
if (consent) {
	consent.when_allowed('sentry_replay', start_replay)
	consent.when_denied('sentry_replay', () => { replay.stop() })
}
