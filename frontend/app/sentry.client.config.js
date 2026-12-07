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
	integrations: [
		new Sentry.BrowserTracing(),
		new Sentry.Replay(),
	],
	replaysSessionSampleRate: 0.1,
	replaysOnErrorSampleRate: 1.0,
})

// The pilot's site user id from Viewport.astro, re-read after each soft navigation.
apply_monitoring_user(Sentry, document)
document.addEventListener('astro:after-swap', () => apply_monitoring_user(Sentry, document))
